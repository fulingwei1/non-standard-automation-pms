# -*- coding: utf-8 -*-
"""IPO 审计证据包服务 / 导出 / 脱敏 / 扫描 单元测试。"""

import json
import zipfile
from datetime import date
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException

from app.services.ipo_audit_pack.constants import (
    EVIDENCE_NODES,
    MASK_PLACEHOLDER,
    STATUS_COMPLETE,
    STATUS_MISSING,
)
from app.services.ipo_audit_pack.exporter import IpoAuditPackExporter
from app.services.ipo_audit_pack.masking import mask_record, mask_records
from app.services.ipo_audit_pack.scoring import compute_readiness
from app.services.ipo_audit_pack.service import IpoAuditPackService, parse_period


def _project(**kwargs):
    defaults = dict(
        id=1,
        project_code="PJ260101001",
        project_name="Demo Line",
        customer_name="Acme",
        stage="S6",
        status="ST01",
        is_active=True,
        approval_status="APPROVED",
        approval_record_id=None,
        initiation_id=None,
        warranty_start_date=date(2026, 1, 1),
        warranty_end_date=date(2027, 1, 1),
        warranty_period_months=12,
        actual_end_date=None,
    )
    defaults.update(kwargs)
    return SimpleNamespace(**defaults)


class _Query:
    """极简 Query 替身：filter/order_by 链式，all/first 返回预设。"""

    def __init__(self, rows=None, first=None):
        self._rows = list(rows or [])
        self._first = first if first is not None else (self._rows[0] if self._rows else None)

    def filter(self, *args, **kwargs):
        return self

    def order_by(self, *args, **kwargs):
        return self

    def all(self):
        return list(self._rows)

    def first(self):
        return self._first


def _db_for_models(mapping):
    """mapping: model -> list|object|_Query"""

    db = MagicMock()

    def query(model):
        value = mapping.get(model, [])
        if isinstance(value, _Query):
            return value
        if isinstance(value, list):
            return _Query(value)
        return _Query([value] if value is not None else [], first=value)

    db.query.side_effect = query
    return db


class TestParsePeriod:
    def test_yyyy_mm(self):
        start, end = parse_period(period="2026-02")
        assert start == date(2026, 2, 1)
        assert end == date(2026, 2, 28)

    def test_invalid(self):
        with pytest.raises(HTTPException):
            parse_period(period="2026/02")

    def test_none(self):
        assert parse_period() == (None, None)


class TestMasking:
    def test_masks_without_permission(self):
        rec = mask_record(
            {"buyer_tax_no": "91310000", "ref_no": "INV-1"},
            can_view_sensitive=False,
        )
        assert rec["buyer_tax_no"] == MASK_PLACEHOLDER
        assert rec["ref_no"] == "INV-1"

    def test_keeps_with_permission(self):
        rec = mask_record(
            {"buyer_tax_no": "91310000"},
            can_view_sensitive=True,
        )
        assert rec["buyer_tax_no"] == "91310000"


class TestEmptyProjectHealthcheck:
    def test_empty_project_all_nodes_missing_or_gap(self):
        project = _project(
            approval_status="NONE",
            warranty_start_date=None,
            warranty_end_date=None,
            warranty_period_months=None,
        )
        from app.models.acceptance import AcceptanceOrder
        from app.models.after_sales import AfterSalesWarranty
        from app.models.approval.instance import ApprovalInstance
        from app.models.business_support.delivery import DeliveryOrder
        from app.models.material import BomHeader
        from app.models.pmo.initiation_phase import PmoProjectInitiation
        from app.models.production.material import MaterialRequisition
        from app.models.project.core import Project
        from app.models.project.financial import ProjectPaymentPlan
        from app.models.purchase import GoodsReceipt, PurchaseOrder
        from app.models.sales.contracts import Contract
        from app.models.sales.invoices import Invoice
        from app.models.service.ticket import ServiceTicket
        from app.models.timesheet import Timesheet

        db = _db_for_models(
            {
                Project: project,
                PmoProjectInitiation: [],
                ApprovalInstance: [],
                Contract: [],
                BomHeader: [],
                PurchaseOrder: [],
                GoodsReceipt: [],
                MaterialRequisition: [],
                Timesheet: [],
                DeliveryOrder: [],
                AcceptanceOrder: [],
                Invoice: [],
                ProjectPaymentPlan: [],
                AfterSalesWarranty: [],
                ServiceTicket: [],
            }
        )
        svc = IpoAuditPackService(db, can_view_sensitive=False)
        result = svc.healthcheck_project(1, include_evidence=True)

        assert result["project_code"] == "PJ260101001"
        assert result["readiness_score"] == 0.0
        assert result["risk_level"] == "critical"
        assert result["node_counts"]["missing"] == 8
        assert result["gap_count"] >= 8
        assert len(result["nodes"]) == 8
        for node in result["nodes"]:
            assert node["status"] == STATUS_MISSING
            assert len(node["gaps"]) >= 1


class TestCompleteChainHealthcheck:
    def test_ready_project_scores_high(self):
        project = _project(approval_status="APPROVED", approval_record_id=11)

        initiation = SimpleNamespace(
            id=1,
            application_no="INIT-1",
            status="APPROVED",
            approved_at=date(2026, 1, 2),
            apply_time=date(2026, 1, 1),
            created_at=None,
        )
        approval = SimpleNamespace(
            id=11,
            instance_no="AP-11",
            status="APPROVED",
            completed_at=date(2026, 1, 2),
            submitted_at=date(2026, 1, 1),
            created_at=None,
        )
        contract = SimpleNamespace(
            id=2,
            contract_code="CT-1",
            status="SIGNED",
            signing_date=date(2026, 1, 5),
            total_amount=100000,
            effective_date=date(2026, 1, 5),
            created_at=None,
        )
        bom = SimpleNamespace(
            id=3, bom_no="BOM-1", status="APPROVED", approved_at=date(2026, 1, 6), created_at=None
        )
        po = SimpleNamespace(
            id=4, order_no="PO-1", status="APPROVED", order_date=date(2026, 1, 7), created_at=None
        )
        gr = SimpleNamespace(
            id=5,
            receipt_no="GR-1",
            status="COMPLETED",
            receipt_date=date(2026, 1, 8),
            warehoused_at=None,
            created_at=None,
            order_id=4,
        )
        req = SimpleNamespace(
            id=6,
            requisition_no="MR-1",
            status="ISSUED",
            apply_time=date(2026, 1, 9),
            issued_at=date(2026, 1, 9),
            created_at=None,
        )
        ts = SimpleNamespace(
            id=7,
            status="APPROVED",
            hours=8,
            work_date=date(2026, 1, 10),
            created_at=None,
        )
        delivery = SimpleNamespace(
            id=8,
            delivery_no="DO-1",
            delivery_status="received",
            delivery_date=date(2026, 1, 12),
            receive_date=date(2026, 1, 13),
            tracking_no="SF001",
            receiver_phone="13800000000",
            ship_date=None,
            created_at=None,
        )
        acceptance = SimpleNamespace(
            id=9,
            order_no="AC-1",
            acceptance_type="FINAL",
            status="PASSED",
            overall_result="PASSED",
            actual_end_date=date(2026, 1, 15),
            customer_signed_at=date(2026, 1, 16),
            customer_signature="sig",
            report_file_path="/r.pdf",
            customer_signed_file_path="/s.pdf",
            is_officially_completed=True,
            created_at=None,
        )
        invoice = SimpleNamespace(
            id=10,
            invoice_code="INV-1",
            status="ISSUED",
            payment_status="PAID",
            total_amount=100000,
            paid_amount=100000,
            paid_date=date(2026, 1, 20),
            issue_date=date(2026, 1, 18),
            buyer_tax_no="91310000123456789X",
            created_at=None,
        )
        plan = SimpleNamespace(
            id=12,
            status="COMPLETED",
            payment_type="ACCEPTANCE",
            planned_amount=100000,
            actual_amount=100000,
            actual_date=date(2026, 1, 20),
            planned_date=date(2026, 1, 18),
            created_at=None,
        )
        warranty = SimpleNamespace(
            id=13,
            warranty_no="W-1",
            status="ACTIVE",
            warranty_start=date(2026, 1, 16),
            warranty_end=date(2027, 1, 16),
            created_at=None,
        )

        from app.models.acceptance import AcceptanceOrder
        from app.models.after_sales import AfterSalesWarranty
        from app.models.approval.instance import ApprovalInstance
        from app.models.business_support.delivery import DeliveryOrder
        from app.models.material import BomHeader
        from app.models.pmo.initiation_phase import PmoProjectInitiation
        from app.models.production.material import MaterialRequisition
        from app.models.project.core import Project
        from app.models.project.financial import ProjectPaymentPlan
        from app.models.purchase import GoodsReceipt, PurchaseOrder
        from app.models.sales.contracts import Contract
        from app.models.sales.invoices import Invoice
        from app.models.service.ticket import ServiceTicket
        from app.models.timesheet import Timesheet

        db = _db_for_models(
            {
                Project: project,
                PmoProjectInitiation: [initiation],
                ApprovalInstance: approval,
                Contract: [contract],
                BomHeader: [bom],
                PurchaseOrder: [po],
                GoodsReceipt: [gr],
                MaterialRequisition: [req],
                Timesheet: [ts],
                DeliveryOrder: [delivery],
                AcceptanceOrder: [acceptance],
                Invoice: [invoice],
                ProjectPaymentPlan: [plan],
                AfterSalesWarranty: [warranty],
                ServiceTicket: [],
            }
        )
        svc = IpoAuditPackService(db, can_view_sensitive=False)
        result = svc.healthcheck_project(1, include_evidence=True)

        assert result["readiness_score"] == 100.0
        assert result["risk_level"] == "low"
        assert result["node_counts"]["complete"] == 8

        inv_node = next(n for n in result["nodes"] if n["key"] == "invoice_payment")
        assert inv_node["evidence_items"][0]["buyer_tax_no"] == MASK_PLACEHOLDER

        timeline = svc.timeline(1)
        assert timeline["event_count"] >= 8
        assert timeline["events"][0]["event_at"] is not None


class TestZipExport:
    def test_zip_structure_contains_manifest_and_index(self):
        nodes = []
        for n in EVIDENCE_NODES:
            nodes.append(
                {
                    "key": n["key"],
                    "name": n["name"],
                    "status": STATUS_COMPLETE if n["key"] == "contract_signing" else STATUS_MISSING,
                    "evidence_count": 1 if n["key"] == "contract_signing" else 0,
                    "score": 12.5 if n["key"] == "contract_signing" else 0,
                    "gaps": [] if n["key"] == "contract_signing" else ["gap"],
                    "evidence_items": (
                        [
                            {
                                "id": 1,
                                "ref_no": "CT-1",
                                "kind": "contract",
                                "status": "SIGNED",
                                "event_at": "2026-01-05",
                                "summary": "合同 CT-1",
                            }
                        ]
                        if n["key"] == "contract_signing"
                        else []
                    ),
                }
            )
        readiness = compute_readiness(nodes)
        check = {
            "project_id": 1,
            "project_code": "PJ260101001",
            "project_name": "Demo",
            "readiness_score": readiness["readiness_score"],
            "risk_level": readiness["risk_level"],
            "gap_count": readiness["gap_count"],
            "nodes": [
                {**scored, "evidence_items": next(x for x in nodes if x["key"] == scored["key"])["evidence_items"]}
                for scored in readiness["nodes"]
            ],
        }
        raw = IpoAuditPackExporter().build_zip_bytes(
            [check], period_start="2026-01-01", period_end="2026-01-31"
        )
        names = IpoAuditPackExporter.list_zip_members(raw)
        assert "manifest.json" in names
        assert "audit_index.csv" in names
        assert any(n.endswith("healthcheck.json") for n in names)
        assert any("02_contract_signing/evidence.csv" in n for n in names)

        with zipfile.ZipFile(BytesIO(raw), "r") as zf:
            manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
            assert manifest["pack_type"] == "bjse_ipo_audit_evidence"
            assert manifest["project_count"] == 1
            index = zf.read("audit_index.csv").decode("utf-8-sig")
            assert "contract_signing" in index
            assert "PJ260101001" in index

    def test_empty_batch_still_valid_zip(self):
        raw = IpoAuditPackExporter().build_zip_bytes([])
        names = IpoAuditPackExporter.list_zip_members(raw)
        assert "manifest.json" in names
        assert "audit_index.csv" in names
        assert "README.txt" in names


class TestTenantIsolationBoundary:
    def test_missing_project_raises_404(self):
        from app.models.project.core import Project

        db = _db_for_models({Project: []})
        svc = IpoAuditPackService(db)
        with pytest.raises(HTTPException) as exc:
            svc.healthcheck_project(999)
        assert exc.value.status_code == 404

    def test_overview_only_uses_active_projects_query(self):
        from app.models.project.core import Project

        p1 = _project(id=1)
        db = MagicMock()
        q = _Query([p1])
        db.query.side_effect = lambda model: q if model is Project else _Query([])

        with patch.object(
            IpoAuditPackService,
            "healthcheck_project",
            return_value={
                "project_id": 1,
                "project_code": "PJ260101001",
                "project_name": "Demo",
                "customer_name": "Acme",
                "stage": "S1",
                "readiness_score": 12.5,
                "risk_level": "critical",
                "gap_count": 7,
                "node_counts": {"total": 8, "complete": 1, "missing": 7, "abnormal": 0},
            },
        ):
            svc = IpoAuditPackService(db)
            data = svc.overview()
            assert data["total"] == 1
            assert data["items"][0]["project_id"] == 1


class TestSensitivePermission:
    def test_mask_records_batch(self):
        rows = mask_records(
            [{"receiver_phone": "13800000000", "ref_no": "D1"}],
            can_view_sensitive=False,
        )
        assert rows[0]["receiver_phone"] == MASK_PLACEHOLDER
