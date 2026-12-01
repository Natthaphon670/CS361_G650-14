"""
Evidence API — ออก Pre-signed URL อายุสั้นสำหรับไฟล์หลักฐานใน S3 (bucket private)
  POST /evidence/upload-url    body {faculty_id, term_id, file_name, content_type, size}
                               -> {upload_url, key}     (หน้าเว็บ PUT ไฟล์ขึ้น S3 เองด้วย upload_url)
  GET  /evidence/download-url  ?key=evidence/...       -> {download_url}

สิทธิ์ (BOLA):
  - อัปโหลด: อาจารย์อัปโหลดได้เฉพาะ faculty_id ของตัวเอง (Staff/Admin ทำแทนได้)
  - ดาวน์โหลด: อาจารย์ดูได้เฉพาะไฟล์ใต้ evidence/<faculty_id ตัวเอง>/ ส่วน Staff/Admin ดูได้ทุกไฟล์
รูปแบบ request/response ตรงกับ api.js (uploadEvidence / getEvidenceUrl)
"""
import json
import os
import re
import uuid

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from auth_utils import AuthorizationError, get_user_claims, verify_bola

BUCKET_NAME = os.environ.get('EVIDENCE_BUCKET_NAME', '')
MAX_BYTES = 10 * 1024 * 1024
ALLOWED_TYPES = {'application/pdf': '.pdf', 'image/png': '.png', 'image/jpeg': '.jpg'}
UPLOAD_TTL = 900     # 15 นาที
DOWNLOAD_TTL = 300   # 5 นาที

CORS_HEADERS = {
    'Content-Type': 'application/json',
    'Access-Control-Allow-Origin': '*',
    'Access-Control-Allow-Headers': 'Content-Type,X-Amz-Date,Authorization,X-Api-Key,X-Amz-Security-Token',
    'Access-Control-Allow-Methods': 'GET,POST,OPTIONS',
    'Cache-Control': 'no-store',
}

_s3 = None


def s3():
    global _s3
    if _s3 is None:
        _s3 = boto3.client('s3', region_name=os.environ.get('AWS_REGION', 'us-east-1'),
                           config=Config(signature_version='s3v4'))
    return _s3


def respond(status, body):
    return {'statusCode': status, 'headers': CORS_HEADERS, 'body': json.dumps(body, ensure_ascii=False)}


def safe_segment(value):
    """ตัดอักขระที่ไม่ปลอดภัยใน path ออก (เช่น term_id '2567#1' -> '2567-1', กัน ../)"""
    return re.sub(r'[^A-Za-z0-9_.-]', '-', str(value or '')).strip('.-')[:100]


def upload_url(event, user):
    try:
        body = json.loads(event.get('body') or '{}')
    except json.JSONDecodeError:
        return respond(400, {'message': 'รูปแบบ JSON ไม่ถูกต้อง'})
    if not isinstance(body, dict):
        return respond(400, {'message': 'รูปแบบข้อมูลไม่ถูกต้อง'})

    faculty_id = safe_segment(body.get('faculty_id'))
    term_id = safe_segment(body.get('term_id'))
    content_type = body.get('content_type')
    size = body.get('size')
    if not faculty_id or not term_id:
        return respond(400, {'message': 'กรุณาระบุ faculty_id และ term_id'})
    if content_type not in ALLOWED_TYPES:
        return respond(400, {'message': 'รองรับเฉพาะไฟล์ PDF, PNG, JPG'})
    if not isinstance(size, int) or size <= 0 or size > MAX_BYTES:
        return respond(400, {'message': 'ขนาดไฟล์ต้องไม่เกิน 10 MB'})

    verify_bola(user, body.get('faculty_id'))

    name = os.path.splitext(safe_segment(body.get('file_name')) or 'file')[0][:60] or 'file'
    key = f"evidence/{faculty_id}/{term_id}/{uuid.uuid4().hex}-{name}{ALLOWED_TYPES[content_type]}"
    url = s3().generate_presigned_url(
        'put_object',
        Params={'Bucket': BUCKET_NAME, 'Key': key, 'ContentType': content_type},
        ExpiresIn=UPLOAD_TTL,
    )
    return respond(200, {'upload_url': url, 'key': key})


def download_url(event, user):
    key = (event.get('queryStringParameters') or {}).get('key') or ''
    if not key.startswith('evidence/') or '..' in key:
        return respond(400, {'message': 'key ไม่ถูกต้อง'})
    if not user.get('is_staff_or_admin'):
        own = safe_segment(user.get('faculty_id'))
        if not own or not key.startswith(f'evidence/{own}/'):
            raise AuthorizationError('คุณไม่มีสิทธิ์เข้าถึงไฟล์นี้')
    try:
        s3().head_object(Bucket=BUCKET_NAME, Key=key)
    except ClientError:
        return respond(404, {'message': 'ไม่พบไฟล์หลักฐาน'})
    url = s3().generate_presigned_url(
        'get_object', Params={'Bucket': BUCKET_NAME, 'Key': key}, ExpiresIn=DOWNLOAD_TTL)
    return respond(200, {'download_url': url})


def lambda_handler(event, context):
    method = event.get('httpMethod')
    if method == 'OPTIONS':
        return respond(200, 'CORS preflight successful')
    if not BUCKET_NAME:
        return respond(500, {'message': 'ยังไม่ได้ตั้งค่า EVIDENCE_BUCKET_NAME'})

    path = event.get('resource') or event.get('path') or ''
    user = get_user_claims(event)
    try:
        if method == 'POST' and path.endswith('/upload-url'):
            return upload_url(event, user)
        if method == 'GET' and path.endswith('/download-url'):
            return download_url(event, user)
        return respond(404, {'message': 'ไม่พบเส้นทางนี้'})
    except AuthorizationError as e:
        return respond(e.status_code, {'error': 'Forbidden', 'message': e.message})
    except Exception as e:  # noqa: BLE001
        print(json.dumps({'log_type': 'ERROR', 'where': 'evidence_handler', 'error': type(e).__name__}))
        return respond(500, {'message': 'เกิดข้อผิดพลาดของระบบ กรุณาลองใหม่อีกครั้ง'})
