"""
Unit tests: profiles_handler.lambda_handler (entry point ที่ template.yaml เรียก)
รัน: python -m pytest tests/ -q
"""
import json

import profiles_handler as ph
from test_audit_logging import Ctx, make_event


class FakeProfiles:
    def __init__(self, items):
        self.items = {i['faculty_id']: dict(i) for i in items}

    def scan(self):
        return {'Items': list(self.items.values())}

    def get_item(self, Key):
        item = self.items.get(Key['faculty_id'])
        return {'Item': dict(item)} if item else {}


def test_get_list_and_single(monkeypatch):
    monkeypatch.setattr(ph, 'table', FakeProfiles([{'faculty_id': 'prof_001', 'name_th': 'ก'}]))
    res = ph.lambda_handler({'httpMethod': 'GET'}, Ctx())
    assert res['statusCode'] == 200 and json.loads(res['body'])[0]['faculty_id'] == 'prof_001'

    one = ph.lambda_handler({'httpMethod': 'GET', 'pathParameters': {'faculty_id': 'prof_001'}}, Ctx())
    assert one['statusCode'] == 200
    missing = ph.lambda_handler({'httpMethod': 'GET', 'pathParameters': {'faculty_id': 'nope'}}, Ctx())
    assert missing['statusCode'] == 404


def test_options_and_unsupported_method():
    assert ph.lambda_handler({'httpMethod': 'OPTIONS'}, Ctx())['statusCode'] == 200
    assert ph.lambda_handler({'httpMethod': 'DELETE'}, Ctx())['statusCode'] == 405


def test_put_routes_to_update_with_bola(monkeypatch):
    monkeypatch.setattr(ph, 'table', FakeProfiles([]))
    ev = make_event('PUT', 'FAC002', None, {'name_th': 'x'})   # FAC001 แก้ของ FAC002
    ev['pathParameters'] = {'faculty_id': 'FAC002'}
    assert ph.lambda_handler(ev, Ctx())['statusCode'] == 403
