# -*- coding: utf-8 -*-
"""采购比价公允性服务：三方比价门禁、单一来源特批、历史偏离、多租户隔离。"""

from decimal import Decimal
from types import SimpleNamespace
from typing import Optional
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.security import get_password_hash
from app.models.procurement_price_fairness import (
    PpfAuditLog,
    PpfHistoryPrice,
)
from app.models.user import User
from app.services.procurement_price_fairness.service import ProcurementPriceFairnessService


def _user(db: Session, tenant_id: int, name: str) -> User:
    marker = uuid4().hex[:8]
    user = User(
        tenant_id=tenant_id,
        username=f"ppf_{name}_{marker}",
        password_hash=get_password_hash("t123"),
        real_name=name,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _seed_history(
    db: Session,
    *,
    tenant_id: int,
    material_code: str,
    avg: Decimal,
    min_price: Optional[Decimal] = None,
) -> PpfHistoryPrice:
    row = PpfHistoryPrice(
        tenant_id=tenant_id,
        material_code=material_code,
        specification="",
        material_name="测试物料",
        min_unit_price=min_price or avg,
        weighted_avg_price=avg,
        latest_unit_price=avg,
        deal_count=3,
        total_quantity=Decimal("30"),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@pytest.mark.unit
def test_three_way_gate_blocks_award_without_three_quotes(db_session: Session):
    user = _user(db_session, 1, "buyer")
    svc = ProcurementPriceFairnessService(db_session, tenant_id=1)
    rfq = svc.create_rfq(
        material_code="MAT-PPF-001",
        material_name="伺服电机",
        quantity=Decimal("10"),
        estimated_amount=Decimal("15000.00"),
        user=user,
        tenant_id=1,
    )
    q1 = svc.add_quote(
        rfq.id,
        supplier_name="供应商A",
        unit_price_untaxed=Decimal("100.0000"),
        user=user,
        tenant_id=1,
    )
    svc.add_quote(
        rfq.id,
        supplier_name="供应商B",
        unit_price_untaxed=Decimal("105.0000"),
        user=user,
        tenant_id=1,
    )
    with pytest.raises(HTTPException) as exc:
        svc.award(rfq.id, quote_id=q1.id, user=user, tenant_id=1)
    assert exc.value.status_code == 400
    detail = exc.value.detail
    assert isinstance(detail, dict)
    assert detail["gate"]["reason"] == "single_source_reason_required"


@pytest.mark.unit
def test_single_source_special_approval_allows_award(db_session: Session):
    user = _user(db_session, 1, "ss")
    svc = ProcurementPriceFairnessService(db_session, tenant_id=1)
    # 无历史价，避免触发溢价门禁
    rfq = svc.create_rfq(
        material_code="MAT-PPF-SS",
        material_name="指定品牌气阀",
        quantity=Decimal("1"),
        estimated_amount=Decimal("20000.00"),
        user=user,
        tenant_id=1,
    )
    quote = svc.add_quote(
        rfq.id,
        supplier_name="唯一代理商",
        unit_price_untaxed=Decimal("20000.0000"),
        brand_model="SMC-指定",
        user=user,
        tenant_id=1,
    )
    approval = svc.submit_single_source(
        rfq.id, reason="客户指定品牌无替代来源", user=user, tenant_id=1
    )
    assert approval.status == "PENDING"
    svc.decide_approval(approval.id, approve=True, user=user, tenant_id=1)
    result = svc.award(rfq.id, quote_id=quote.id, user=user, tenant_id=1)
    assert result["awarded"] is True
    db_session.refresh(rfq)
    assert rfq.status == "AWARDED"
    assert rfq.single_source_approval_status == "APPROVED"
    logs = (
        db_session.query(PpfAuditLog)
        .filter(PpfAuditLog.rfq_id == rfq.id, PpfAuditLog.action == "RFQ_AWARDED")
        .all()
    )
    assert len(logs) >= 1


@pytest.mark.unit
def test_history_deviation_requires_premium_reason_and_approval(db_session: Session):
    user = _user(db_session, 1, "prem")
    svc = ProcurementPriceFairnessService(db_session, tenant_id=1)
    _seed_history(
        db_session,
        tenant_id=1,
        material_code="MAT-PPF-DEV",
        avg=Decimal("100.0000"),
        min_price=Decimal("95.0000"),
    )
    rfq = svc.create_rfq(
        material_code="MAT-PPF-DEV",
        material_name="导轨",
        quantity=Decimal("10"),
        estimated_amount=Decimal("12000.00"),
        user=user,
        tenant_id=1,
    )
    for name, price in [
        ("A", Decimal("120.0000")),
        ("B", Decimal("125.0000")),
        ("C", Decimal("130.0000")),
    ]:
        q = svc.add_quote(
            rfq.id,
            supplier_name=name,
            unit_price_untaxed=price,
            user=user,
            tenant_id=1,
        )
        if name == "A":
            selected_id = q.id

    # 无溢价说明 → 拒绝
    with pytest.raises(HTTPException) as exc:
        svc.award(rfq.id, quote_id=selected_id, user=user, tenant_id=1)
    assert "溢价" in str(exc.value.detail) or "premium" in str(exc.value.detail).lower()

    # 有溢价说明 → 进入升级审批，未获批不定标
    pending = svc.award(
        rfq.id,
        quote_id=selected_id,
        premium_reason="市场涨价且交期紧迫",
        user=user,
        tenant_id=1,
    )
    assert pending["awarded"] is False
    assert pending["pending_premium_approval"] is True
    approval_id = pending["approval_id"]
    svc.decide_approval(approval_id, approve=True, user=user, tenant_id=1)
    done = svc.award(
        rfq.id,
        quote_id=selected_id,
        premium_reason="市场涨价且交期紧迫",
        user=user,
        tenant_id=1,
    )
    assert done["awarded"] is True
    db_session.refresh(rfq)
    assert rfq.deviation_ratio >= Decimal("0.1000")
    assert rfq.premium_approval_status == "APPROVED"


@pytest.mark.unit
def test_decimal_amount_precision_on_award(db_session: Session):
    user = _user(db_session, 1, "dec")
    svc = ProcurementPriceFairnessService(db_session, tenant_id=1)
    rfq = svc.create_rfq(
        material_code="MAT-PPF-DEC",
        material_name="精密件",
        quantity=Decimal("3"),
        estimated_amount=Decimal("5000.00"),  # 低于门槛，无需三方
        user=user,
        tenant_id=1,
    )
    quote = svc.add_quote(
        rfq.id,
        supplier_name="精密厂",
        unit_price_untaxed=Decimal("12.3456"),
        user=user,
        tenant_id=1,
    )
    result = svc.award(rfq.id, quote_id=quote.id, user=user, tenant_id=1)
    assert result["awarded"] is True
    db_session.refresh(rfq)
    assert rfq.award_unit_price == Decimal("12.3456")
    assert rfq.award_amount == Decimal("37.04")  # 12.3456 * 3 = 37.0368 → 金额两位


@pytest.mark.unit
def test_tenant_isolation_for_rfqs_and_history(db_session: Session):
    u1 = _user(db_session, 1, "t1")
    u2 = _user(db_session, 2, "t2")
    svc1 = ProcurementPriceFairnessService(db_session, tenant_id=1)
    svc2 = ProcurementPriceFairnessService(db_session, tenant_id=2)

    rfq1 = svc1.create_rfq(
        material_code="MAT-T1",
        material_name="租户1物料",
        estimated_amount=Decimal("1000"),
        user=u1,
        tenant_id=1,
    )
    rfq2 = svc2.create_rfq(
        material_code="MAT-T2",
        material_name="租户2物料",
        estimated_amount=Decimal("1000"),
        user=u2,
        tenant_id=2,
    )
    _seed_history(db_session, tenant_id=1, material_code="MAT-T1", avg=Decimal("10"))
    _seed_history(db_session, tenant_id=2, material_code="MAT-T2", avg=Decimal("20"))

    list1 = svc1.list_rfqs(tenant_id=1)
    list2 = svc2.list_rfqs(tenant_id=2)
    assert all(r.tenant_id == 1 for r in list1)
    assert all(r.tenant_id == 2 for r in list2)
    assert rfq1.id in {r.id for r in list1}
    assert rfq2.id not in {r.id for r in list1}

    hist1 = svc1.list_history(tenant_id=1)
    hist2 = svc2.list_history(tenant_id=2)
    assert all(h.tenant_id == 1 for h in hist1)
    assert all(h.tenant_id == 2 for h in hist2)
    assert {h.material_code for h in hist1} == {"MAT-T1"}
    assert {h.material_code for h in hist2} == {"MAT-T2"}

    # 跨租户直接按 ID 读取应 404
    with pytest.raises(HTTPException) as exc:
        svc1.get_rfq(rfq2.id, tenant_id=1)
    assert exc.value.status_code == 404


@pytest.mark.unit
def test_ipo_csv_export_contains_fairness_columns(db_session: Session):
    user = _user(db_session, 1, "csv")
    svc = ProcurementPriceFairnessService(db_session, tenant_id=1)
    svc.create_rfq(
        material_code="MAT-CSV",
        material_name="导出物料",
        estimated_amount=Decimal("8000"),
        user=user,
        tenant_id=1,
    )
    headers, rows = svc.export_ipo_csv_rows(tenant_id=1)
    assert "deviation_ratio" in headers
    assert "single_source_reason" in headers
    assert "premium_reason" in headers
    assert any(r[1] == "MAT-CSV" for r in rows)


@pytest.mark.unit
def test_require_tenant_id_helper():
    from app.services.procurement_price_fairness.helpers import require_tenant_id

    with pytest.raises(HTTPException):
        require_tenant_id(SimpleNamespace(tenant_id=None))
    assert require_tenant_id(SimpleNamespace(tenant_id=9)) == 9
