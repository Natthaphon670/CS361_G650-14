"""
Unit test: GET /workloads/{faculty_id}/{term_id} ต้องถอดรหัส term_id ที่ถูก URL-encode ('#' -> '%23')
เหมือน PUT/DELETE — พบจาก smoke test ที่ GET ได้ 404 ทั้งที่ PUT สร้างข้อมูลสำเร็จ
"""
import json

import workloads_handler as wh
from test_audit_logging import Ctx, FakeTable, make_event


def test_get_single_item_with_encoded_term(monkeypatch):
    monkeypatch.setattr(wh, 'table', FakeTable([
        {'faculty_id': 'FAC001', 'term_id': '2599#9', 'workflow_status': 'Draft'},
    ]))
    ev = make_event('GET', 'FAC001', '2599%239')
    res = wh.lambda_handler(ev, Ctx())
    assert res['statusCode'] == 200
    assert json.loads(res['body'])['term_id'] == '2599#9'
