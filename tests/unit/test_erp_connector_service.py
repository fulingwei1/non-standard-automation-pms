# -*- coding: utf-8 -*-
"""ERP 配置、映射与同步批次服务测试。"""

import base64
import os
import uuid

import httpx
import pytest

from app.core.middleware.tenant_middleware import set_current_tenant_id, set_current_user_is_superuser
from app.models.erp_connector import ErpCleanedRecord, ErpCleaningError
from app.models.project import Project
from app.models.tenant import Tenant, TenantPlan, TenantStatus
from app.models.user import User
from app.models.voucher_evidence import VoucherExternalEvidence
from app.services.erp_connector import (
    ErpConnectorConfigService,
    ErpConnectorDashboardService,
    ErpLedgerService,
    ErpMasterMappingService,
    ErpSyncService,
)
from app.services.erp_connector import constants as c
from app.services.erp_connector.connectors import transport
from app.services.erp_connector.credentials import MASK, CredentialError, decrypt_secret, encrypt_secret
from app.services.erp_connector.errors import NotFoundError
from app.services.erp_connector.evidence_bridge import publish_evidence


@pytest.fixture(autouse=True)
def _reset_tenant_context():
    set_current_tenant_id(None)
    set_current_user_is_superuser(None)
    yield
    set_current_tenant_id(None)
    set_current_user_is_superuser(None)


def _tenant(db):
    suffix = uuid.uuid4().hex[:8]
    tenant = Tenant(tenant_code=f"erp_{suffix}", tenant_name=f"erp {suffix}",
                    status=TenantStatus.ACTIVE.value, plan_type=TenantPlan.FREE.value)
    db.add(tenant)
    db.commit()
    return tenant.id


def _map(db, tenant_id, kind, erp, pms, **kw):
    return ErpMasterMappingService(db).upsert(
        tenant_id, {"mapping_type": kind, "erp_code": erp, "pms_code": pms, **kw})


@pytest.fixture
def tid(db_session):
    tenant_id = _tenant(db_session)
    _map(db_session, tenant_id, c.MAP_ACCOUNT_SUBJECT, "1002", "bank")
    return tenant_id


def _voucher(no="V1", **kw):
    return {"document_no": no, "document_date": "2026-01-10", "entity_code": "ORG",
            "account_code": "1002", "debit_amount": "100", **kw}


def _run(db, tid, rows, doc=c.DOC_VOUCHER, **kw):
    return ErpSyncService(db).run_import(tid, document_type=doc, payload=rows, **kw)


def _config(db, tid, code="C1", **kw):
    return ErpConnectorConfigService(db).create(tid, {
        "connector_code": code, "connector_name": code, "connector_type": c.CONNECTOR_GENERIC_CSV, **kw})


def test_credentials_encrypted_and_masked(db_session, tid):
    svc = ErpConnectorConfigService(db_session)
    cfg = _config(db_session, tid, app_secret="plain-secret-value", access_token="plain-token-value")
    assert "plain-secret-value" not in cfg.app_secret and "plain-token-value" not in cfg.access_token
    assert decrypt_secret(cfg.app_secret) == "plain-secret-value"
    data = svc.serialize(cfg)
    assert data["app_secret"] == data["access_token"] == MASK
    assert "plain" not in str(data)
    svc.update(tid, cfg.id, {"app_secret": MASK, "access_token": "", "connector_name": "新名称"})
    assert decrypt_secret(cfg.app_secret) == "plain-secret-value"
    with pytest.raises(ValueError, match="重新填写"):
        svc.update(tid, cfg.id, {"base_url": "https://other.example.com"})


def test_credentials_use_platform_key(monkeypatch):
    fallback = encrypt_secret("abc")
    monkeypatch.setenv("DATA_ENCRYPTION_KEY", base64.urlsafe_b64encode(os.urandom(32)).decode())
    sealed = encrypt_secret("abc")
    assert sealed.startswith("aes:") and decrypt_secret(sealed) == "abc"
    assert decrypt_secret(fallback) == "abc"
    with pytest.raises(CredentialError):
        decrypt_secret("fernet:broken")


def test_idempotent_import_and_source_isolation(db_session, tid):
    rows = [_voucher(line_no="1"), _voucher(line_no="2", debit_amount="", credit_amount="100")]
    first = _run(db_session, tid, rows)
    assert (first["status"], first["cleaned_count"]) == ("SUCCESS", 2)
    second = _run(db_session, tid, rows)
    assert (second["cleaned_count"], second["duplicate_count"], second["error_count"]) == (0, 2, 0)
    records = db_session.query(ErpCleanedRecord).filter_by(tenant_id=tid).all()
    assert len(records) == 2 and records[0].pms_account_code == "bank"
    a, b = _config(db_session, tid, "A", acct_id="BOOK-A"), _config(db_session, tid, "B", acct_id="BOOK-B")
    assert _run(db_session, tid, rows, connector_id=a.id)["cleaned_count"] == 2
    assert _run(db_session, tid, rows, connector_id=b.id)["cleaned_count"] == 2
    assert ErpConnectorDashboardService(db_session).summary(tid)["pending_error_count"] == 0
    # 删除已使用的连接器后批次仍保留
    ErpConnectorConfigService(db_session).delete(tid, a.id)
    assert ErpLedgerService(db_session).list_batches(tid)[1] == 4


def test_all_rules_recorded_in_one_batch(db_session, tid):
    rows = [_voucher("OK"), _voucher("OK"), _voucher("D", document_date="20260230"),
            _voucher("N", debit_amount="NaN"), _voucher("U", account_code="7777"),
            _voucher("X", document_date="2026-02-01")]
    batch = _run(db_session, tid, rows, accounting_period="2026-01")
    assert (batch["status"], batch["cleaned_count"], batch["error_count"], batch["duplicate_count"]) == ("PARTIAL", 1, 4, 1)
    errors, _ = ErpLedgerService(db_session).list_errors(tid, batch["id"])
    assert {e["error_code"] for e in errors} == set(c.ERROR_CODES)
    summary = ErpConnectorDashboardService(db_session).summary(tid)
    assert (summary["batch_count_30d"], summary["pending_error_count"], summary["pass_rate_pct"]) == (1, 4, 20.0)


def test_empty_import_and_bad_inputs(db_session, tid):
    with pytest.raises(ValueError):
        _run(db_session, tid, None)
    with pytest.raises(ValueError):
        _run(db_session, tid, [_voucher()], accounting_period="2026-99")
    with pytest.raises(NotFoundError):
        _run(db_session, tid, [_voucher()], connector_id=999999)
    sample = _run(db_session, tid, None, use_builtin_template=True)
    assert sample["source_mode"] == c.SOURCE_TEMPLATE_SAMPLE


def test_online_pull_failure_recorded(db_session, tid, monkeypatch):
    cfg = _config(db_session, tid, connection_mode="ONLINE", base_url="https://erp.example.com", access_token="tok")
    monkeypatch.setattr(transport, "TRANSPORT_OVERRIDE", httpx.MockTransport(lambda r: httpx.Response(503)))
    failed = _run(db_session, tid, None, connector_id=cfg.id, source_mode="ONLINE_PULL")
    assert failed["status"] == "FAILED" and "503" in failed["error_summary"] and failed["total_count"] == 0
    monkeypatch.setattr(transport, "TRANSPORT_OVERRIDE",
                        httpx.MockTransport(lambda r: httpx.Response(200, json={"items": [_voucher()]})))
    assert _run(db_session, tid, None, connector_id=cfg.id, source_mode="ONLINE_PULL")["cleaned_count"] == 1


def test_export_correct_and_rerun(db_session, tid):
    batch = _run(db_session, tid, [_voucher("A", debit_amount="-5", summary="=cmd()"), _voucher("B", debit_amount="x")])
    ledger = ErpLedgerService(db_session)
    text = ledger.export_errors_csv(tid, batch["id"])
    assert "'=cmd()" in text and ",-5" in text
    header, first, _ = text.strip().splitlines()
    sync = ErpSyncService(db_session)
    fixed = sync.rerun_batch(tid, batch["id"], payload=f"{header}\n{first.replace(',-5,', ',5,')}")
    assert (fixed["cleaned_count"], fixed["parent_batch_id"], fixed["source_mode"]) == (1, batch["id"], "RERUN")
    record = db_session.query(ErpCleanedRecord).filter_by(tenant_id=tid).one()
    assert record.summary == "=cmd()"
    assert ledger.batch_detail(tid, batch["id"])["pending_error_count"] == 1
    again = sync.rerun_batch(tid, batch["id"])
    assert again["error_count"] == 1
    with pytest.raises(ValueError):
        sync.rerun_batch(tid, batch["id"])


def test_unmapped_summary_and_mapping_crud(db_session, tid):
    svc = ErpMasterMappingService(db_session)
    db_session.add(Project(tenant_id=tid, project_code="PJ260101009", project_name="测试项目"))
    db_session.commit()
    batch = _run(db_session, tid, [_voucher(account_code="2202", project_code="PJ260101009")])
    _run(db_session, tid, [{"document_no": "I1", "document_date": "2026-01-02", "customer_code": "K1", "amount": 9}],
         doc=c.DOC_SALES_INVOICE)
    summary = svc.unmapped_summary(tid)
    assert (summary["total_unmapped"], summary["blocking_count"]) == (3, 2)
    project = next(i for i in summary["items"] if i["mapping_type"] == c.MAP_PROJECT)
    assert project["suggested_pms_code"] == "PJ260101009"
    row = _map(db_session, tid, c.MAP_PROJECT, "PJ260101009", "PJ260101009", remark="备注")
    assert row.pms_name == "测试项目"
    acct = _map(db_session, tid, c.MAP_ACCOUNT_SUBJECT, "2202", "ap")
    svc.update(tid, acct.id, {"is_active": False})
    assert svc.list_mappings(tid, is_active=False)[1] == 1
    assert len(svc.unmapped_items(tid, mapping_type=c.MAP_ACCOUNT_SUBJECT)) == 1
    svc.update(tid, acct.id, {"is_active": True})
    assert ErpSyncService(db_session).rerun_batch(tid, batch["id"])["cleaned_count"] == 1
    svc.delete(tid, acct.id)
    with pytest.raises(NotFoundError):
        svc.get(tid, acct.id)


def test_import_existing_mappings(db_session, tid):
    svc = ErpMasterMappingService(db_session)
    first = svc.import_existing(tid)
    assert first["created"] > 0 and first["skipped"] == 1
    assert svc.active_maps(tid)[c.MAP_ACCOUNT_SUBJECT]["1403"] == "material"
    assert svc.active_maps(tid)[c.MAP_ACCOUNT_SUBJECT]["1002"] == "bank"
    assert svc.import_existing(tid)["created"] == 0


def test_tenant_isolation(db_session, tid):
    other = _tenant(db_session)
    cfg = _config(db_session, tid)
    batch = _run(db_session, tid, [_voucher(), _voucher("B", account_code="x")])
    ledger, maps = ErpLedgerService(db_session), ErpMasterMappingService(db_session)
    assert ledger.list_batches(other)[1] == 0 and maps.list_mappings(other)[1] == 0
    assert maps.unmapped_summary(other)["total_unmapped"] == 0
    mapping_id = maps.list_mappings(tid)[0][0]["id"]
    for call in (
        lambda: ledger.list_errors(other, batch["id"]),
        lambda: ledger.export_errors_csv(other, batch["id"]),
        lambda: ErpSyncService(db_session).rerun_batch(other, batch["id"]),
        lambda: _run(db_session, other, [_voucher()], connector_id=cfg.id),
        lambda: maps.delete(other, mapping_id),
        lambda: ErpConnectorConfigService(db_session).delete(other, cfg.id),
    ):
        with pytest.raises(NotFoundError):
            call()
    # 另一租户不共享映射，也不与本租户的幂等键冲突
    assert _run(db_session, other, [_voucher()])["error_count"] == 1
    _map(db_session, other, c.MAP_ACCOUNT_SUBJECT, "1002", "cash")
    assert _run(db_session, other, [_voucher()])["cleaned_count"] == 1
    assert db_session.query(ErpCleaningError).filter_by(tenant_id=other).count() == 1


def test_publish_evidence(db_session, tid):
    user = User(username=f"erp_{uuid.uuid4().hex[:8]}", password_hash="x", tenant_id=tid, is_active=True)
    db_session.add(user)
    db_session.commit()
    batch = _run(db_session, tid, [{"document_no": "BR1", "document_date": "2026-01-02",
                                    "counterparty_code": "K1", "counterparty_name": "甲", "amount": "50"}],
                 doc=c.DOC_BANK_RECEIPT)
    assert publish_evidence(db_session, user, batch["id"]) == {"created": 1, "skipped": 0}
    assert publish_evidence(db_session, user, batch["id"]) == {"created": 0, "skipped": 1}
    evidence = db_session.query(VoucherExternalEvidence).filter_by(tenant_id=tid).one()
    assert evidence.source_ref_table == "erp_cleaned_records" and evidence.counterparty_name == "甲"
