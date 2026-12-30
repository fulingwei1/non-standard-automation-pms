# -*- coding: utf-8 -*-
"""ERP 连接器 API：权限拦截、脱敏与跨租户隔离。"""

import base64
import uuid

import pytest

from app.core.middleware.tenant_middleware import set_current_tenant_id, set_current_user_is_superuser
from app.core.security import create_access_token
from app.models.tenant import Tenant, TenantPlan, TenantStatus
from app.models.user import ApiPermission, Role, RoleApiPermission, User, UserRole

BASE = "/api/v1/finance/erp-connector"
READ, WRITE, SYNC = (f"finance:erp_connector:{a}" for a in ("read", "write", "sync"))


def _tenant(db):
    suffix = uuid.uuid4().hex[:8]
    tenant = Tenant(tenant_code=f"erpapi_{suffix}", tenant_name=suffix,
                    status=TenantStatus.ACTIVE.value, plan_type=TenantPlan.FREE.value)
    db.add(tenant)
    db.commit()
    return tenant.id


def _headers(db, tenant_id, *codes):
    name = f"erpapi_{uuid.uuid4().hex[:8]}"
    user = User(username=name, password_hash="x", auth_type="password", real_name=name,
                is_active=True, is_superuser=False, tenant_id=tenant_id)
    role = Role(role_code=name.upper(), role_name=name, is_active=True, tenant_id=tenant_id)
    db.add_all([user, role])
    db.flush()
    db.add(UserRole(user_id=user.id, role_id=role.id))
    for code in codes:
        perm = db.query(ApiPermission).filter_by(perm_code=code).first()
        if not perm:
            perm = ApiPermission(perm_code=code, perm_name=code, module="FINANCE", action="VIEW", is_active=True)
            db.add(perm)
            db.flush()
        db.add(RoleApiPermission(role_id=role.id, permission_id=perm.id))
    db.commit()
    return {"Authorization": f"Bearer {create_access_token(data={'sub': str(user.id)})}"}


@pytest.fixture(autouse=True)
def _reset_tenant_context():
    yield
    set_current_tenant_id(None)
    set_current_user_is_superuser(None)


def _data(response):
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_permission_guards(client, db_session):
    tid = _tenant(db_session)
    nobody, reader, writer = _headers(db_session, tid), _headers(db_session, tid, READ), _headers(db_session, tid, WRITE)
    assert client.get(f"{BASE}/dashboard").status_code in (401, 403)
    assert client.get(f"{BASE}/dashboard", headers=nobody).status_code == 403
    assert _data(client.get(f"{BASE}/dashboard", headers=reader))["connector_count"] == 0
    mapping = {"mapping_type": "PROJECT", "erp_code": "E1", "pms_code": "P1"}
    assert client.post(f"{BASE}/mappings", json=mapping, headers=reader).status_code == 403
    assert _data(client.post(f"{BASE}/mappings", json=mapping, headers=writer))["pms_code"] == "P1"
    body = {"document_type": "VOUCHER", "use_builtin_template": True}
    for headers in (reader, writer):
        assert client.post(f"{BASE}/sync/import", json=body, headers=headers).status_code == 403
        assert client.post(f"{BASE}/batches/1/rerun", headers=headers).status_code == 403
    syncer = _headers(db_session, tid, SYNC)
    assert client.post(f"{BASE}/batches/1/publish-evidence", headers=syncer).status_code == 403


def test_secret_never_echoed(client, db_session):
    headers = _headers(db_session, _tenant(db_session), READ, WRITE)
    secret = "S3cr3t-Value-For-Test"
    created = client.post(f"{BASE}/connectors", headers=headers, json={
        "connector_code": "KD", "connector_name": "金蝶", "connector_type": "KINGDEE_CLOUD",
        "app_secret": secret, "access_token": secret})
    cfg = _data(created)
    responses = [created, client.get(f"{BASE}/connectors", headers=headers),
                 client.post(f"{BASE}/connectors/{cfg['id']}/test", headers=headers),
                 client.put(f"{BASE}/connectors/{cfg['id']}", headers=headers, json={"app_secret": secret * 40})]
    assert responses[-1].status_code == 422
    assert all(secret not in r.text for r in responses)


def test_full_flow_and_cross_tenant(client, db_session):
    a = _headers(db_session, _tenant(db_session), READ, WRITE, SYNC)
    b = _headers(db_session, _tenant(db_session), READ, WRITE, SYNC)
    csv_text = "document_no,document_date,entity_code,account_code,amount\nV1,2026-01-05,ORG,6601,20\n"
    batch = _data(client.post(f"{BASE}/sync/import", headers=a, json={
        "document_type": "VOUCHER", "file_base64": base64.b64encode(csv_text.encode()).decode()}))
    url = f"{BASE}/batches/{batch['id']}"
    assert batch["error_count"] == 1
    assert _data(client.get(f"{BASE}/mappings", params={"unmapped_only": True}, headers=a))["items"][0]["erp_code"] == "6601"
    assert "UNMAPPED_SUBJECT" in client.get(f"{url}/errors/export", headers=a).text

    assert _data(client.get(f"{BASE}/batches", headers=b))["total"] == 0
    for path in ("", "/errors", "/records", "/errors/export"):
        assert client.get(url + path, headers=b).status_code == 404
    assert client.post(f"{url}/rerun", headers=b).status_code == 404

    mapping = _data(client.post(f"{BASE}/mappings", headers=a, json={
        "mapping_type": "ACCOUNT_SUBJECT", "erp_code": "6601", "pms_code": "selling"}))
    assert client.delete(f"{BASE}/mappings/{mapping['id']}", headers=b).status_code == 404
    _data(client.put(f"{BASE}/mappings/{mapping['id']}", headers=a, json={"remark": "ok"}))
    rerun = _data(client.post(f"{url}/rerun", headers=a))
    records = _data(client.get(f"{BASE}/batches/{rerun['id']}/records", headers=a))
    assert records["items"][0]["pms_account_code"] == "selling"
    page = _data(client.get(f"{BASE}/batches", params={"page": 2, "page_size": 1}, headers=a))
    assert (page["total"], page["pages"], page["items"][0]["id"]) == (2, 2, batch["id"])


def test_feishu_rdm_endpoints(client, db_session):
    a = _headers(db_session, _tenant(db_session), READ, SYNC)
    b = _headers(db_session, _tenant(db_session), READ)
    body = {"event_id": "evt-1", "entity": "rd_expense_vouchers", "records": [
        {"period": "2026-03", "project_code": "RD1", "account_code": "6604", "amount": 10, "voucher_no": "V1"}]}
    assert client.post(f"{BASE}/rdm/webhook", json=body, headers=b).status_code == 403
    assert client.post(f"{BASE}/rdm/simulate", headers=b).status_code == 403
    assert client.post(f"{BASE}/rdm/webhook", json={"records": [{}]}, headers=a).status_code == 422
    pushed = _data(client.post(f"{BASE}/rdm/webhook", json=body, headers=a))
    assert pushed["event_id"] == "evt-1" and pushed["batches"][0]["source_mode"] == "WEBHOOK"
    assert len(_data(client.post(f"{BASE}/rdm/simulate", headers=a))["batches"]) == 4
    alerts = _data(client.get(f"{BASE}/rdm/alerts", params={"sample": False}, headers=a))
    assert alerts["total"] == 1 and alerts["items"][0]["alert_code"] == "RD_EXPENSE_WITHOUT_PROJECT"
    assert _data(client.get(f"{BASE}/rdm/alerts", headers=b))["total"] == 0
    overview = _data(client.get(f"{BASE}/rdm/overview", headers=a))
    assert overview["live"]["records"]["RD_EXPENSE_VOUCHER"] == 1
    batches = _data(client.get(f"{BASE}/batches", params={"connector_type": "FEISHU_RDM"}, headers=a))
    assert batches["total"] == 5
    assert "RD_PROJECT" in _data(client.get(f"{BASE}/meta", headers=a))["rd_document_types"]
