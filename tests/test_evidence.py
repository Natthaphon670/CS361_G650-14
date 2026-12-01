"""
Unit tests: Evidence API (evidence_handler.py) — ไม่ต่อ AWS จริง ใช้ FakeS3 แทน
รัน: python -m pytest tests/ -q
"""
import json

import pytest
from botocore.exceptions import ClientError

import evidence_handler as eh


class FakeS3:
    def __init__(self, existing=()):
        self.existing = set(existing)
        self.signed = []

    def generate_presigned_url(self, op, Params, ExpiresIn):
        self.signed.append((op, Params, ExpiresIn))
        return f"https://s3.example/{op}/{Params['Key']}"

    def head_object(self, Bucket, Key):
        if Key not in self.existing:
            raise ClientError({'Error': {'Code': '404'}}, 'HeadObject')


@pytest.fixture
def s3(monkeypatch):
    fake = FakeS3(existing={'evidence/FAC001/2567-1/abc-report.pdf'})
    monkeypatch.setattr(eh, '_s3', fake)
    monkeypatch.setattr(eh, 'BUCKET_NAME', 'test-bucket')
    return fake


def ev(method, resource, body=None, query=None, fid='FAC001', groups=('Faculty',)):
    return {
        'httpMethod': method,
        'resource': resource,
        'body': json.dumps(body) if body is not None else None,
        'queryStringParameters': query,
        'requestContext': {'authorizer': {'claims': {
            'cognito:username': f'user_{fid}', 'custom:faculty_id': fid,
            'cognito:groups': ','.join(groups)}}},
    }


UP = '/evidence/upload-url'
DOWN = '/evidence/download-url'
FILE = {'faculty_id': 'FAC001', 'term_id': '2567#1', 'file_name': 'รายงาน final.pdf',
        'content_type': 'application/pdf', 'size': 12345}


def call(event):
    res = eh.lambda_handler(event, None)
    return res['statusCode'], json.loads(res['body'])


def test_owner_gets_upload_url(s3):
    status, body = call(ev('POST', UP, FILE))
    assert status == 200
    assert body['key'].startswith('evidence/FAC001/2567-1/') and body['key'].endswith('.pdf')
    op, params, ttl = s3.signed[0]
    assert op == 'put_object' and params['ContentType'] == 'application/pdf' and ttl == 900


def test_faculty_cannot_upload_for_others(s3):
    assert call(ev('POST', UP, {**FILE, 'faculty_id': 'FAC002'}))[0] == 403
    assert s3.signed == []


def test_staff_can_upload_for_faculty(s3):
    assert call(ev('POST', UP, {**FILE, 'faculty_id': 'FAC002'}, fid='STAFF01', groups=['Staff']))[0] == 200


@pytest.mark.parametrize('patch', [
    {'content_type': 'application/x-msdownload'},
    {'size': 11 * 1024 * 1024},
    {'size': 0},
    {'faculty_id': ''},
])
def test_upload_validation(s3, patch):
    assert call(ev('POST', UP, {**FILE, **patch}))[0] == 400


def test_path_traversal_is_neutralised(s3):
    status, body = call(ev('POST', UP, {**FILE, 'term_id': '../../x', 'file_name': '../../etc/passwd.pdf'}))
    assert status == 200 and '..' not in body['key'] and body['key'].startswith('evidence/FAC001/')


def test_owner_downloads_own_file(s3):
    status, body = call(ev('GET', DOWN, query={'key': 'evidence/FAC001/2567-1/abc-report.pdf'}))
    assert status == 200 and body['download_url'].startswith('https://s3.example/get_object/')


def test_faculty_cannot_download_others(s3):
    assert call(ev('GET', DOWN, query={'key': 'evidence/FAC001/2567-1/abc-report.pdf'}, fid='FAC002'))[0] == 403


def test_staff_downloads_any_and_missing_is_404(s3):
    assert call(ev('GET', DOWN, query={'key': 'evidence/FAC001/2567-1/abc-report.pdf'},
                   fid='STAFF01', groups=['Admin']))[0] == 200
    assert call(ev('GET', DOWN, query={'key': 'evidence/FAC001/nope.pdf'}))[0] == 404


@pytest.mark.parametrize('key', ['', 'other/FAC001/x.pdf', 'evidence/FAC001/../FAC002/x.pdf'])
def test_bad_download_key(s3, key):
    assert call(ev('GET', DOWN, query={'key': key}))[0] in (400, 403)
