# -*- coding: utf-8 -*-
"""AI 证据识别：五类单据、哈希防重、人工留痕、匹配打分、红灯、租户隔离。"""

import uuid
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.common.pagination import PaginationParams
from app.core.middleware.tenant_middleware import (
    set_current_tenant_id,
    set_current_user_is_superuser,
)
from app.models.ai_evidence import (
    AiEvidenceAuditLog,
    AiEvidenceDocument,
    AiEvidenceLink,
)
from app.models.project.core import Project
from app.models.tenant import Tenant, TenantPlan, TenantStatus
from app.services.ai_evidence.conflicts import detect_conflicts
from app.services.ai_evidence.constants import (
    CONFLICT_AMOUNT,
    CONFLICT_COUNTERPARTY,
    CONFLICT_DATE,
    CONFLICT_DUP_OR_LOW,
    CONFLICT_MISSING_SEAL,
    DOC_TYPE_ACCEPTANCE,
    DOC_TYPE_BANK,
    DOC_TYPE_CONTRACT,
    DOC_TYPE_INVOICE,
    DOC_TYPE_LOGISTICS,
    LINK_CONFIRMED,
)
from app.services.ai_evidence.extractors.rule_fallback import RuleFallbackExtractor
from app.services.ai_evidence.matching import find_match_candidates
from app.services.ai_evidence.service import AiEvidenceService
from app.services.ai_evidence.storage import compute_sha256


@pytest.fixture(autouse=True)
def _reset_tenant_context():
    set_current_tenant_id(None)
    set_current_user_is_superuser(None)
    yield
    set_current_tenant_id(None)
    set_current_user_is_superuser(None)


def _make_tenant(db, suffix=None):
    suffix = suffix or uuid.uuid4().hex[:8]
    tenant = Tenant(
        tenant_code=f"aie_{suffix}",
        tenant_name=f"ai evidence {suffix}",
        status=TenantStatus.ACTIVE.value,
        plan_type=TenantPlan.FREE.value,
    )
    db.add(tenant)
    db.commit()
    db.refresh(tenant)
    return tenant


def _user(tenant_id, user_id=1):
    return SimpleNamespace(id=user_id, tenant_id=tenant_id, is_superuser=False)


def _pagination():
    return PaginationParams(page=1, page_size=20, offset=0, limit=20)


SAMPLE_TEXTS = {
    DOC_TYPE_CONTRACT: """
销售合同
合同编号：HT202603001
甲方：华东智造有限公司
合同金额：¥1280000.00
签订日期：2026-03-01
已盖章签字
""",
    DOC_TYPE_ACCEPTANCE: """
终验收单
验收单号：YS20260315001
客户：华东智造有限公司
金额：¥1280000.00
验收日期：2026-06-20
客户已签字盖章
""",
    DOC_TYPE_LOGISTICS: """
物流签收单
运单号：SF123456789012
收货人：华东智造有限公司
签收日期：2026-05-10
已签收盖章
""",
    DOC_TYPE_BANK: """
银行电子回单
回单号：BR20260628001
收款人：我司账户
付款人：华东智造有限公司
收款金额：¥500000.00
交易日期：2026-06-28
""",
    DOC_TYPE_INVOICE: """
增值税专用发票
发票号码：12345678
购买方名称：华东智造有限公司
价税合计：¥1280000.00
开票日期：2026-06-25
""",
}


class TestRuleExtractorFiveDocTypes:
    def test_extract_all_five_types(self):
        extractor = RuleFallbackExtractor()
        for dtype, text in SAMPLE_TEXTS.items():
            result = extractor.extract(text=text, hinted_doc_type=dtype)
            assert result.doc_type == dtype
            assert result.doc_no
            assert result.counterparty_name or dtype == DOC_TYPE_BANK
            assert result.confidence > Decimal("0")
            if dtype != DOC_TYPE_LOGISTICS:
                assert result.amount is not None
            assert result.doc_date is not None

    def test_auto_classify_invoice(self):
        extractor = RuleFallbackExtractor()
        result = extractor.extract(text=SAMPLE_TEXTS[DOC_TYPE_INVOICE])
        assert result.doc_type == DOC_TYPE_INVOICE
        assert result.doc_no == "12345678"


class TestAiEvidenceServiceCore:
    def test_upload_hash_dedupe_and_tenant_isolation(self, db_session, tmp_path, monkeypatch):
        monkeypatch.setattr(
            "app.services.ai_evidence.storage.settings.UPLOAD_DIR", str(tmp_path)
        )
        t1 = _make_tenant(db_session, "t1")
        t2 = _make_tenant(db_session, "t2")
        svc = AiEvidenceService(db_session, extractor=RuleFallbackExtractor())
        u1 = _user(t1.id)
        text = SAMPLE_TEXTS[DOC_TYPE_CONTRACT]
        doc1 = svc.extract_from_text(
            u1, text=text, filename="contract.txt", hinted_doc_type=DOC_TYPE_CONTRACT
        )
        assert doc1.file_sha256 == compute_sha256(text.encode("utf-8"))
        assert doc1.doc_type == DOC_TYPE_CONTRACT
        assert doc1.doc_no == "HT202603001"

        # 同租户重复上传返回同一记录
        doc_dup = svc.extract_from_text(
            u1, text=text, filename="contract2.txt", hinted_doc_type=DOC_TYPE_CONTRACT
        )
        assert doc_dup.id == doc1.id

        # 另一租户可各自入库（同哈希不同租户）
        doc2 = svc.extract_from_text(
            _user(t2.id, 2),
            text=text,
            filename="contract.txt",
            hinted_doc_type=DOC_TYPE_CONTRACT,
        )
        assert doc2.id != doc1.id
        assert doc2.tenant_id == t2.id

        # 租户隔离：不可读他租户
        with pytest.raises(HTTPException) as exc:
            svc.get_document(u1, doc2.id)
        assert exc.value.status_code == 404

    def test_manual_correction_audit_trail(self, db_session, tmp_path, monkeypatch):
        monkeypatch.setattr(
            "app.services.ai_evidence.storage.settings.UPLOAD_DIR", str(tmp_path)
        )
        tenant = _make_tenant(db_session, "fix")
        svc = AiEvidenceService(db_session, extractor=RuleFallbackExtractor())
        user = _user(tenant.id)
        doc = svc.extract_from_text(
            user,
            text=SAMPLE_TEXTS[DOC_TYPE_INVOICE],
            filename="inv.txt",
            hinted_doc_type=DOC_TYPE_INVOICE,
        )
        svc.review_fields(
            user,
            doc.id,
            {"doc_no": "99999999", "counterparty_name": "修正后客户"},
        )
        logs = (
            db_session.query(AiEvidenceAuditLog)
            .filter(
                AiEvidenceAuditLog.tenant_id == tenant.id,
                AiEvidenceAuditLog.document_id == doc.id,
                AiEvidenceAuditLog.event_type == "FIELD_CORRECTION",
            )
            .all()
        )
        assert len(logs) >= 2
        fields = {x.field_name for x in logs}
        assert "doc_no" in fields
        assert "counterparty_name" in fields
        db_session.refresh(doc)
        assert doc.doc_no == "99999999"
        assert doc.ai_snapshot_json  # 原始快照仍保留

    def test_match_scoring_and_confirm_link(self, db_session, tmp_path, monkeypatch):
        monkeypatch.setattr(
            "app.services.ai_evidence.storage.settings.UPLOAD_DIR", str(tmp_path)
        )
        tenant = _make_tenant(db_session, "match")
        project = Project(
            tenant_id=tenant.id,
            project_code="PJ260301001",
            project_name="华东智造项目",
            customer_name="华东智造有限公司",
            contract_amount=Decimal("1280000.00"),
        )
        db_session.add(project)
        db_session.commit()
        db_session.refresh(project)

        svc = AiEvidenceService(db_session, extractor=RuleFallbackExtractor())
        user = _user(tenant.id)
        doc = svc.extract_from_text(
            user,
            text=SAMPLE_TEXTS[DOC_TYPE_CONTRACT],
            filename="c.txt",
            hinted_doc_type=DOC_TYPE_CONTRACT,
        )
        candidates = find_match_candidates(
            db_session, tenant_id=tenant.id, document=doc
        )
        assert candidates
        assert candidates[0]["target_type"] == "PROJECT"
        assert candidates[0]["match_score"] >= Decimal("0.40")
        assert "counterparty_name" in candidates[0]["match_reasons"]

        link = svc.confirm_link(
            user,
            doc.id,
            target_type="PROJECT",
            target_id=project.id,
            target_ref=project.project_code,
            project_id=project.id,
            match_score=candidates[0]["match_score"],
            match_reasons=candidates[0]["match_reasons"],
        )
        assert link.link_status == LINK_CONFIRMED
        db_session.refresh(doc)
        assert doc.project_id == project.id
        assert doc.status == "LINKED"

    def test_require_tenant(self, db_session):
        svc = AiEvidenceService(db_session)
        with pytest.raises(HTTPException) as exc:
            svc.dashboard_summary(SimpleNamespace(id=1, tenant_id=None))
        assert exc.value.status_code == 403


class TestConflictRedLights:
    def test_missing_seal(self, db_session):
        tenant = _make_tenant(db_session, "seal")
        doc = AiEvidenceDocument(
            tenant_id=tenant.id,
            doc_type=DOC_TYPE_CONTRACT,
            status="EXTRACTED",
            original_filename="a.pdf",
            file_size_bytes=10,
            file_sha256="a" * 64,
            storage_path="x",
            uploaded_at=date.today(),
            has_seal_or_signature="NO",
            confidence=Decimal("0.9"),
            has_conflict=False,
        )
        # uploaded_at needs datetime
        from datetime import datetime

        doc.uploaded_at = datetime.utcnow()
        db_session.add(doc)
        db_session.commit()
        conflicts = detect_conflicts(db_session, tenant_id=tenant.id, document=doc)
        assert any(c["code"] == CONFLICT_MISSING_SEAL for c in conflicts)

    def test_counterparty_and_amount_mismatch(self, db_session):
        tenant = _make_tenant(db_session, "cp")
        from datetime import datetime

        project = Project(
            tenant_id=tenant.id,
            project_code="PJ1",
            project_name="P",
            customer_name="正确客户",
            contract_amount=Decimal("1000.00"),
        )
        db_session.add(project)
        db_session.commit()
        doc = AiEvidenceDocument(
            tenant_id=tenant.id,
            doc_type=DOC_TYPE_CONTRACT,
            status="EXTRACTED",
            original_filename="a.pdf",
            file_size_bytes=10,
            file_sha256="b" * 64,
            storage_path="x",
            uploaded_at=datetime.utcnow(),
            counterparty_name="错误客户",
            amount=Decimal("5000.00"),
            has_seal_or_signature="YES",
            confidence=Decimal("0.9"),
            has_conflict=False,
            project_id=project.id,
        )
        db_session.add(doc)
        db_session.commit()
        conflicts = detect_conflicts(
            db_session,
            tenant_id=tenant.id,
            document=doc,
            linked_project=project,
        )
        codes = {c["code"] for c in conflicts}
        assert CONFLICT_COUNTERPARTY in codes
        assert CONFLICT_AMOUNT in codes

    def test_date_anomaly(self, db_session):
        tenant = _make_tenant(db_session, "date")
        from datetime import datetime

        doc = AiEvidenceDocument(
            tenant_id=tenant.id,
            doc_type=DOC_TYPE_ACCEPTANCE,
            status="EXTRACTED",
            original_filename="a.pdf",
            file_size_bytes=10,
            file_sha256="c" * 64,
            storage_path="x",
            uploaded_at=datetime.utcnow(),
            doc_date=date(2026, 1, 1),
            has_seal_or_signature="YES",
            confidence=Decimal("0.9"),
            has_conflict=False,
        )
        db_session.add(doc)
        db_session.commit()
        conflicts = detect_conflicts(
            db_session,
            tenant_id=tenant.id,
            document=doc,
            reference_dates={"ship_date": date(2026, 2, 1)},
        )
        assert any(c["code"] == CONFLICT_DATE for c in conflicts)

    def test_low_confidence(self, db_session):
        tenant = _make_tenant(db_session, "low")
        from datetime import datetime

        doc = AiEvidenceDocument(
            tenant_id=tenant.id,
            doc_type=DOC_TYPE_BANK,
            status="EXTRACTED",
            original_filename="a.pdf",
            file_size_bytes=10,
            file_sha256="d" * 64,
            storage_path="x",
            uploaded_at=datetime.utcnow(),
            has_seal_or_signature="UNKNOWN",
            confidence=Decimal("0.20"),
            has_conflict=False,
        )
        db_session.add(doc)
        db_session.commit()
        conflicts = detect_conflicts(db_session, tenant_id=tenant.id, document=doc)
        assert any(c["code"] == CONFLICT_DUP_OR_LOW for c in conflicts)


class TestListAndDashboard:
    def test_dashboard_counts(self, db_session, tmp_path, monkeypatch):
        monkeypatch.setattr(
            "app.services.ai_evidence.storage.settings.UPLOAD_DIR", str(tmp_path)
        )
        tenant = _make_tenant(db_session, "dash")
        svc = AiEvidenceService(db_session, extractor=RuleFallbackExtractor())
        user = _user(tenant.id)
        for dtype, text in SAMPLE_TEXTS.items():
            # 改变文本避免哈希冲突
            svc.extract_from_text(
                user,
                text=text + f"\nUID:{dtype}",
                filename=f"{dtype}.txt",
                hinted_doc_type=dtype,
            )
        summary = svc.dashboard_summary(user)
        assert summary["total_documents"] == 5
        listed = svc.list_documents(user, _pagination(), doc_type=DOC_TYPE_INVOICE)
        assert listed["total"] >= 1


class TestLinkGuards:
    def test_reextract_keeps_confirmed_link(self, db_session, tmp_path, monkeypatch):
        monkeypatch.setattr(
            "app.services.ai_evidence.storage.settings.UPLOAD_DIR", str(tmp_path)
        )
        tenant = _make_tenant(db_session, "relink")
        project = Project(
            tenant_id=tenant.id,
            project_code="PJ260399001",
            project_name="重识别项目",
            customer_name="华东智造有限公司",
            contract_amount=Decimal("1280000.00"),
        )
        db_session.add(project)
        db_session.commit()
        db_session.refresh(project)

        svc = AiEvidenceService(db_session, extractor=RuleFallbackExtractor())
        user = _user(tenant.id)
        doc = svc.extract_from_text(
            user,
            text=SAMPLE_TEXTS[DOC_TYPE_CONTRACT] + "\nUID:relink",
            filename="c.txt",
            hinted_doc_type=DOC_TYPE_CONTRACT,
        )
        svc.confirm_link(
            user,
            doc.id,
            target_type="PROJECT",
            target_id=project.id,
            project_id=project.id,
        )
        # 重新识别不应因唯一约束失败
        updated = svc.re_extract(user, doc.id, hinted_doc_type=DOC_TYPE_CONTRACT)
        assert updated.id == doc.id
        confirmed = (
            db_session.query(AiEvidenceLink)
            .filter(
                AiEvidenceLink.tenant_id == tenant.id,
                AiEvidenceLink.document_id == doc.id,
                AiEvidenceLink.link_status == LINK_CONFIRMED,
            )
            .count()
        )
        assert confirmed >= 1

    def test_confirm_rejects_foreign_project(self, db_session, tmp_path, monkeypatch):
        monkeypatch.setattr(
            "app.services.ai_evidence.storage.settings.UPLOAD_DIR", str(tmp_path)
        )
        t1 = _make_tenant(db_session, "own")
        t2 = _make_tenant(db_session, "other")
        foreign = Project(
            tenant_id=t2.id,
            project_code="PJFOREIGN001",
            project_name="他租户项目",
            customer_name="别人",
            contract_amount=Decimal("1.00"),
        )
        db_session.add(foreign)
        db_session.commit()
        db_session.refresh(foreign)

        svc = AiEvidenceService(db_session, extractor=RuleFallbackExtractor())
        user = _user(t1.id)
        doc = svc.extract_from_text(
            user,
            text=SAMPLE_TEXTS[DOC_TYPE_CONTRACT] + "\nUID:foreign",
            filename="c.txt",
            hinted_doc_type=DOC_TYPE_CONTRACT,
        )
        with pytest.raises(HTTPException) as exc:
            svc.confirm_link(
                user,
                doc.id,
                target_type="PROJECT",
                target_id=foreign.id,
            )
        assert exc.value.status_code == 404

    def test_get_document_includes_project_conflicts(
        self, db_session, tmp_path, monkeypatch
    ):
        monkeypatch.setattr(
            "app.services.ai_evidence.storage.settings.UPLOAD_DIR", str(tmp_path)
        )
        tenant = _make_tenant(db_session, "detail")
        project = Project(
            tenant_id=tenant.id,
            project_code="PJDETAIL001",
            project_name="详情项目",
            customer_name="正确客户",
            contract_amount=Decimal("100.00"),
        )
        db_session.add(project)
        db_session.commit()
        db_session.refresh(project)

        svc = AiEvidenceService(db_session, extractor=RuleFallbackExtractor())
        user = _user(tenant.id)
        text = (
            "销售合同\n合同编号：HTDETAIL001\n甲方：错误客户\n"
            "合同金额：¥999999.00\n签订日期：2026-03-01\n已盖章签字\n"
        )
        doc = svc.extract_from_text(
            user, text=text, filename="d.txt", hinted_doc_type=DOC_TYPE_CONTRACT
        )
        svc.confirm_link(
            user,
            doc.id,
            target_type="PROJECT",
            target_id=project.id,
            project_id=project.id,
        )
        detail = svc.get_document(user, doc.id)
        codes = {c["code"] for c in detail["conflicts"]}
        assert CONFLICT_COUNTERPARTY in codes
        assert CONFLICT_AMOUNT in codes
