# -*- coding: utf-8 -*-
"""ERP 连接器与清洗流水线单元/集成测试。"""

from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.models.erp_connector import ErpCleanedRecord, ErpCleaningError
from app.models.user import User
from app.services.erp_connector.cleaning_pipeline import (
    compute_source_hash,
    validate_row,
)
from app.services.erp_connector.connectors import create_connector
from app.services.erp_connector.constants import (
    CONNECTOR_GENERIC_CSV,
    CONNECTOR_KINGDEE_CLOUD,
    CONNECTOR_TYPES,
    CONNECTOR_YONYOU_NC,
    CONNECTOR_YONYOU_U9,
    DOC_BANK_RECEIPT,
    DOC_INVENTORY_MOVEMENT,
    DOC_SALES_INVOICE,
    DOC_VOUCHER,
    DOCUMENT_TYPES,
    ERR_CROSS_PERIOD_ANOMALY,
    ERR_DUPLICATE_RECORD,
    ERR_INVALID_AMOUNT,
    ERR_MISSING_REQUIRED_FIELD,
    ERR_UNMAPPED_SUBJECT,
    MAP_ACCOUNT_SUBJECT,
    MAP_PROJECT,
)
from app.services.erp_connector.config_service import ErpConnectorConfigService
from app.services.erp_connector.mapping_service import ErpMasterMappingService
from app.services.erp_connector.sync_service import ErpSyncService
from app.services.feishu_integration.masking import mask_secret


@pytest.fixture
def tenant_user(db_session):
    user = (
        db_session.query(User)
        .filter(User.username.in_(["admin", "finance", "testadmin"]))
        .first()
    )
    if user is None:
        user = User(
            username="erp_test_user",
            email="erp_test@example.com",
            hashed_password="x",
            is_active=True,
            is_superuser=True,
            tenant_id=1,
        )
        db_session.add(user)
        db_session.commit()
        db_session.refresh(user)
    if not user.tenant_id:
        user.tenant_id = 1
        db_session.commit()
    return user


def _seed_mappings(db_session, tenant_id: int, accounts=None, projects=None):
    svc = ErpMasterMappingService(db_session)
    for code in accounts or ["1002", "1122"]:
        svc.upsert(
            tenant_id,
            {
                "mapping_type": MAP_ACCOUNT_SUBJECT,
                "erp_code": code,
                "pms_code": f"PMS-{code}",
                "pms_name": code,
            },
        )
    for code in projects or ["PJ260101001"]:
        svc.upsert(
            tenant_id,
            {
                "mapping_type": MAP_PROJECT,
                "erp_code": code,
                "pms_code": code,
                "pms_name": code,
            },
        )


class TestConnectorTemplates:
    @pytest.mark.parametrize("connector_type", CONNECTOR_TYPES)
    @pytest.mark.parametrize("document_type", DOCUMENT_TYPES)
    def test_builtin_template_parse(self, connector_type, document_type):
        connector = create_connector(connector_type, connection_mode="OFFLINE")
        rows = connector.fetch_documents(
            document_type, use_builtin_template=True
        )
        assert len(rows) >= 1
        row = rows[0]
        assert row["document_no"]
        assert row["document_date"] is not None
        assert row["amount"] is not None

    def test_kingdee_voucher_field_mapping(self):
        c = create_connector(CONNECTOR_KINGDEE_CLOUD)
        row = c.map_row(
            DOC_VOUCHER,
            {
                "FBillNo": "KD1",
                "FDate": "2026-01-15",
                "FAccountBookID": "100",
                "FAccountID": "1002",
                "FDebit": "10",
                "FCredit": "0",
                "FYearPeriod": "2026-01",
            },
        )
        assert row["document_no"] == "KD1"
        assert row["account_code"] == "1002"
        assert row["debit_amount"] == Decimal("10")

    def test_yonyou_u9_and_nc_and_generic(self):
        u9 = create_connector(CONNECTOR_YONYOU_U9).fetch_documents(
            DOC_SALES_INVOICE, use_builtin_template=True
        )[0]
        nc = create_connector(CONNECTOR_YONYOU_NC).fetch_documents(
            DOC_BANK_RECEIPT, use_builtin_template=True
        )[0]
        gen = create_connector(CONNECTOR_GENERIC_CSV).fetch_documents(
            DOC_INVENTORY_MOVEMENT, use_builtin_template=True
        )[0]
        assert u9["document_no"].startswith("U9")
        assert nc["document_no"].startswith("NC")
        assert gen["document_no"].startswith("GEN")


class TestCleaningRules:
    def _base_row(self, **overrides):
        row = {
            "document_no": "V001",
            "document_date": date(2026, 1, 15),
            "entity_code": "ORG1",
            "account_code": "1002",
            "project_code": "PJ260101001",
            "amount": Decimal("100.00"),
            "accounting_period": "2026-01",
            "raw": {},
        }
        row.update(overrides)
        return row

    def test_missing_required_field(self):
        cleaned, err = validate_row(
            tenant_id=1,
            connector_type=CONNECTOR_GENERIC_CSV,
            document_type=DOC_VOUCHER,
            row=self._base_row(document_no=""),
            declared_period="2026-01",
            mapped_accounts={"1002"},
            mapped_projects={"PJ260101001"},
            existing_hashes=set(),
        )
        assert cleaned is None
        assert err["error_code"] == ERR_MISSING_REQUIRED_FIELD

    def test_invalid_amount_zero_and_negative(self):
        _, err0 = validate_row(
            tenant_id=1,
            connector_type=CONNECTOR_GENERIC_CSV,
            document_type=DOC_VOUCHER,
            row=self._base_row(amount=Decimal("0")),
            declared_period=None,
            mapped_accounts={"1002"},
            mapped_projects={"PJ260101001"},
            existing_hashes=set(),
        )
        assert err0["error_code"] == ERR_INVALID_AMOUNT
        _, err_neg = validate_row(
            tenant_id=1,
            connector_type=CONNECTOR_GENERIC_CSV,
            document_type=DOC_SALES_INVOICE,
            row=self._base_row(amount=Decimal("-1"), account_code=None),
            declared_period=None,
            mapped_accounts=set(),
            mapped_projects={"PJ260101001"},
            existing_hashes=set(),
            require_account=False,
        )
        assert err_neg["error_code"] == ERR_INVALID_AMOUNT

    def test_duplicate_record(self):
        h = compute_source_hash(1, CONNECTOR_GENERIC_CSV, DOC_VOUCHER, "V001")
        _, err = validate_row(
            tenant_id=1,
            connector_type=CONNECTOR_GENERIC_CSV,
            document_type=DOC_VOUCHER,
            row=self._base_row(),
            declared_period="2026-01",
            mapped_accounts={"1002"},
            mapped_projects={"PJ260101001"},
            existing_hashes={h},
        )
        assert err["error_code"] == ERR_DUPLICATE_RECORD

    def test_unmapped_subject(self):
        _, err = validate_row(
            tenant_id=1,
            connector_type=CONNECTOR_GENERIC_CSV,
            document_type=DOC_VOUCHER,
            row=self._base_row(account_code="9999"),
            declared_period="2026-01",
            mapped_accounts={"1002"},
            mapped_projects={"PJ260101001"},
            existing_hashes=set(),
        )
        assert err["error_code"] == ERR_UNMAPPED_SUBJECT

    def test_cross_period_anomaly(self):
        _, err = validate_row(
            tenant_id=1,
            connector_type=CONNECTOR_GENERIC_CSV,
            document_type=DOC_VOUCHER,
            row=self._base_row(accounting_period="2026-02"),
            declared_period="2026-01",
            mapped_accounts={"1002"},
            mapped_projects={"PJ260101001"},
            existing_hashes=set(),
        )
        assert err["error_code"] == ERR_CROSS_PERIOD_ANOMALY


class TestSyncPipeline:
    def test_idempotent_and_mapping(self, db_session, tenant_user):
        tenant_id = int(tenant_user.tenant_id)
        _seed_mappings(db_session, tenant_id)
        sync = ErpSyncService(db_session)
        first = sync.run_import(
            tenant_id,
            connector_type=CONNECTOR_GENERIC_CSV,
            document_type=DOC_VOUCHER,
            use_builtin_template=True,
            accounting_period="2026-01",
            operator_id=tenant_user.id,
        )
        assert first["cleaned_count"] >= 1
        assert first["error_count"] == 0
        cleaned = (
            db_session.query(ErpCleanedRecord)
            .filter(ErpCleanedRecord.tenant_id == tenant_id)
            .all()
        )
        assert cleaned
        assert cleaned[0].pms_account_code.startswith("PMS-")

        second = sync.run_import(
            tenant_id,
            connector_type=CONNECTOR_GENERIC_CSV,
            document_type=DOC_VOUCHER,
            use_builtin_template=True,
            accounting_period="2026-01",
            operator_id=tenant_user.id,
        )
        assert second["duplicate_count"] >= 1
        assert second["cleaned_count"] == 0
        errs = (
            db_session.query(ErpCleaningError)
            .filter(
                ErpCleaningError.tenant_id == tenant_id,
                ErpCleaningError.batch_id == second["id"],
            )
            .all()
        )
        assert any(e.error_code == ERR_DUPLICATE_RECORD for e in errs)

    def test_secret_masking_never_echo_plaintext(self, db_session, tenant_user):
        tenant_id = int(tenant_user.tenant_id)
        svc = ErpConnectorConfigService(db_session)
        row = svc.create(
            tenant_id,
            {
                "connector_code": "KD-SEC",
                "connector_name": "金蝶保密",
                "connector_type": CONNECTOR_KINGDEE_CLOUD,
                "app_key": "ak-demo",
                "app_secret": "super-secret-token-value",
                "access_token": "access-token-plain-value",
                "connection_mode": "OFFLINE",
            },
            operator_id=tenant_user.id,
        )
        data = svc.serialize(row)
        assert data["app_secret"] == mask_secret("super-secret-token-value")
        assert "super-secret-token-value" not in data["app_secret"]
        assert data["access_token"] == mask_secret("access-token-plain-value")
        assert "access-token-plain-value" not in data["access_token"]
        assert data["app_secret_configured"] is True

    def test_cross_tenant_isolation(self, db_session, tenant_user):
        t1 = int(tenant_user.tenant_id)
        t2 = t1 + 99
        _seed_mappings(db_session, t1)
        sync = ErpSyncService(db_session)
        sync.run_import(
            t1,
            connector_type=CONNECTOR_GENERIC_CSV,
            document_type=DOC_VOUCHER,
            use_builtin_template=True,
            operator_id=tenant_user.id,
        )
        batches_t2 = sync.list_batches(t2)
        assert batches_t2["total"] == 0
        cleaned_t2 = (
            db_session.query(ErpCleanedRecord)
            .filter(ErpCleanedRecord.tenant_id == t2)
            .count()
        )
        assert cleaned_t2 == 0

    def test_unmapped_summary(self, db_session, tenant_user):
        tenant_id = int(tenant_user.tenant_id)
        svc = ErpMasterMappingService(db_session)
        svc.upsert(
            tenant_id,
            {
                "mapping_type": MAP_ACCOUNT_SUBJECT,
                "erp_code": "X999",
                "pms_code": "-",
                "erp_name": "未映射科目",
            },
        )
        summary = svc.unmapped_summary(tenant_id)
        assert summary["total_unmapped"] >= 1


class TestErpConnectorApiPermissions:
    def test_endpoints_require_permission(self, client: TestClient):
        # 无 token 应被拒绝（401/403），确保不是 NONE 裸奔
        r = client.get("/api/v1/finance/erp-connector/dashboard")
        assert r.status_code in (401, 403)
        r2 = client.post(
            "/api/v1/finance/erp-connector/sync/import",
            json={
                "connector_type": "GENERIC_CSV",
                "document_type": "VOUCHER",
                "use_builtin_template": True,
            },
        )
        assert r2.status_code in (401, 403)
