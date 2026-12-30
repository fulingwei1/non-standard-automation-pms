# -*- coding: utf-8 -*-
"""供应商绩效服务：评分、集中度、多租户隔离与权限门槛。"""

from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.security import get_password_hash
from app.models.purchase import GoodsReceipt, GoodsReceiptItem, PurchaseOrder, PurchaseOrderItem
from app.models.supplier_performance import SupplierPerfPeriodScore, SupplierPerfProfile
from app.models.user import User
from app.models.vendor import Vendor
from app.services.supplier_performance.service import SupplierPerformanceService


def _user(db: Session, tenant_id: int, name: str) -> User:
    marker = uuid4().hex[:8]
    user = User(
        tenant_id=tenant_id,
        username=f"sp_{name}_{marker}",
        password_hash=get_password_hash("t123"),
        real_name=name,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _vendor(db: Session, tenant_id: int, code: str) -> Vendor:
    marker = uuid4().hex[:6]
    vendor = Vendor(
        tenant_id=tenant_id,
        supplier_code=f"{code}-{marker}",
        supplier_name=f"{code}供应商",
        vendor_type="MATERIAL",
        status="ACTIVE",
        supplier_level="B",
    )
    db.add(vendor)
    db.commit()
    db.refresh(vendor)
    return vendor


def _seed_order_with_receipt(
    db: Session,
    *,
    tenant_id: int,
    vendor: Vendor,
    order_no: str,
    order_date: date,
    promised: date,
    receipt_date: date,
    amount: Decimal,
    unit_price: Decimal,
    qualified: Decimal,
    rejected: Decimal,
) -> PurchaseOrder:
    marker = uuid4().hex[:6]
    order = PurchaseOrder(
        tenant_id=tenant_id,
        order_no=f"{order_no}-{marker}",
        supplier_id=vendor.id,
        order_date=order_date,
        promised_date=promised,
        required_date=promised,
        status="RECEIVED",
        total_amount=amount,
        amount_with_tax=amount,
    )
    db.add(order)
    db.flush()
    item = PurchaseOrderItem(
        tenant_id=tenant_id,
        order_id=order.id,
        item_no=1,
        material_code="MAT-001",
        material_name="测试物料",
        quantity=Decimal("10"),
        unit_price=unit_price,
        amount=amount,
        amount_with_tax=amount,
        qualified_qty=qualified,
        rejected_qty=rejected,
        status="RECEIVED",
    )
    db.add(item)
    db.flush()
    receipt = GoodsReceipt(
        tenant_id=tenant_id,
        receipt_no=f"GR-{order_no}-{marker}",
        order_id=order.id,
        supplier_id=vendor.id,
        receipt_date=receipt_date,
        status="COMPLETED",
        inspect_status="DONE",
        created_by=None,
    )
    db.add(receipt)
    db.flush()
    db.add(
        GoodsReceiptItem(
            tenant_id=tenant_id,
            receipt_id=receipt.id,
            order_item_id=item.id,
            material_code="MAT-001",
            material_name="测试物料",
            delivery_qty=qualified + rejected,
            received_qty=qualified + rejected,
            inspect_qty=qualified + rejected,
            qualified_qty=qualified,
            rejected_qty=rejected,
            inspect_result="QUALIFIED" if rejected == 0 else "PARTIAL",
        )
    )
    db.commit()
    db.refresh(order)
    return order


@pytest.mark.unit
def test_evaluate_otd_iqc_and_grades(db_session: Session):
    user = _user(db_session, 1, "eval")
    good = _vendor(db_session, 1, "GOOD")
    bad = _vendor(db_session, 1, "BAD")
    period_day = date(2026, 3, 10)

    _seed_order_with_receipt(
        db_session,
        tenant_id=1,
        vendor=good,
        order_no="PO-G",
        order_date=period_day,
        promised=period_day + timedelta(days=5),
        receipt_date=period_day + timedelta(days=3),
        amount=Decimal("10000"),
        unit_price=Decimal("100"),
        qualified=Decimal("100"),
        rejected=Decimal("0"),
    )
    _seed_order_with_receipt(
        db_session,
        tenant_id=1,
        vendor=bad,
        order_no="PO-B",
        order_date=period_day,
        promised=period_day + timedelta(days=2),
        receipt_date=period_day + timedelta(days=10),
        amount=Decimal("10000"),
        unit_price=Decimal("100"),
        qualified=Decimal("50"),
        rejected=Decimal("50"),
    )

    service = SupplierPerformanceService(db_session, user)
    result = service.evaluate_period(period_type="MONTH", period_key="2026-03")
    assert result["count"] >= 2
    board = service.leaderboard(period_type="MONTH", period_key="2026-03")
    by_vendor = {row["vendor_id"]: row for row in board["all"]}
    assert by_vendor[good.id]["otd_rate"] == 100.0
    assert by_vendor[good.id]["iqc_pass_rate"] == 100.0
    assert by_vendor[good.id]["grade"] in ("A", "B")
    assert by_vendor[bad.id]["otd_rate"] == 0.0
    assert by_vendor[bad.id]["iqc_pass_rate"] == 50.0
    assert by_vendor[bad.id]["grade"] in ("C", "D")
    assert by_vendor[good.id]["overall_score"] > by_vendor[bad.id]["overall_score"]


@pytest.mark.unit
def test_ipo_concentration_and_related_party(db_session: Session):
    user = _user(db_session, 1, "ipo")
    big = _vendor(db_session, 1, "BIG")
    small = _vendor(db_session, 1, "SMALL")
    day = date(2025, 6, 15)

    _seed_order_with_receipt(
        db_session,
        tenant_id=1,
        vendor=big,
        order_no="PO-BIG",
        order_date=day,
        promised=day,
        receipt_date=day,
        amount=Decimal("800000"),
        unit_price=Decimal("80"),
        qualified=Decimal("10"),
        rejected=Decimal("0"),
    )
    _seed_order_with_receipt(
        db_session,
        tenant_id=1,
        vendor=small,
        order_no="PO-SMALL",
        order_date=day,
        promised=day,
        receipt_date=day,
        amount=Decimal("200000"),
        unit_price=Decimal("20"),
        qualified=Decimal("10"),
        rejected=Decimal("0"),
    )

    service = SupplierPerformanceService(db_session, user)
    service.upsert_profile(
        big.id,
        {
            "is_related_party": True,
            "related_party_type": "AFFILIATE",
            "related_party_note": "实控人亲属持股",
            "admission_status": "APPROVED",
        },
    )
    conc = service.ipo_concentration(period_type="YEAR", period_key="2025", top_n=5)
    assert conc["total_amount"] == 1000000.0
    assert conc["top_vendors"][0]["vendor_id"] == big.id
    assert conc["top_vendors"][0]["share_pct"] == 80.0
    assert conc["top_vendors"][0]["single_over_redline"] is True
    assert conc["top5_over_redline"] is True

    related = service.ipo_related_parties(period_type="YEAR", period_key="2025")
    assert related["related_party_count"] == 1
    assert related["related_party_amount"] == 800000.0
    assert related["share_pct"] == 80.0

    rows = service.export_ipo_csv(period_type="YEAR", period_key="2025")
    assert rows[0][0] == "section"
    assert any(r and r[0] == "CONCENTRATION" for r in rows)
    assert any(r and r[0] == "RELATED_PARTY" for r in rows)


@pytest.mark.unit
def test_tenant_isolation_for_scores_and_profiles(db_session: Session):
    user1 = _user(db_session, 1, "t1")
    user2 = _user(db_session, 2, "t2")
    v1 = _vendor(db_session, 1, "T1V")
    v2 = _vendor(db_session, 2, "T2V")
    day = date(2026, 1, 20)

    _seed_order_with_receipt(
        db_session,
        tenant_id=1,
        vendor=v1,
        order_no="PO-T1",
        order_date=day,
        promised=day,
        receipt_date=day,
        amount=Decimal("1000"),
        unit_price=Decimal("10"),
        qualified=Decimal("10"),
        rejected=Decimal("0"),
    )
    _seed_order_with_receipt(
        db_session,
        tenant_id=2,
        vendor=v2,
        order_no="PO-T2",
        order_date=day,
        promised=day,
        receipt_date=day,
        amount=Decimal("9000"),
        unit_price=Decimal("90"),
        qualified=Decimal("10"),
        rejected=Decimal("0"),
    )

    svc1 = SupplierPerformanceService(db_session, user1)
    svc2 = SupplierPerformanceService(db_session, user2)
    svc1.evaluate_period(period_type="MONTH", period_key="2026-01")
    svc2.evaluate_period(period_type="MONTH", period_key="2026-01")

    board1 = svc1.leaderboard(period_type="MONTH", period_key="2026-01")
    board2 = svc2.leaderboard(period_type="MONTH", period_key="2026-01")
    ids1 = {row["vendor_id"] for row in board1["all"]}
    ids2 = {row["vendor_id"] for row in board2["all"]}
    assert v1.id in ids1
    assert v2.id not in ids1
    assert v2.id in ids2
    assert v1.id not in ids2

    svc1.upsert_profile(v1.id, {"is_related_party": True, "related_party_type": "OTHER"})
    profiles2 = svc2.list_profiles(related_only=True)
    assert all(p["vendor_id"] != v1.id for p in profiles2)

    score_count_t1 = (
        db_session.query(SupplierPerfPeriodScore)
        .filter(
            SupplierPerfPeriodScore.tenant_id == 1,
            SupplierPerfPeriodScore.period_key == "2026-01",
        )
        .count()
    )
    score_count_t2 = (
        db_session.query(SupplierPerfPeriodScore)
        .filter(
            SupplierPerfPeriodScore.tenant_id == 2,
            SupplierPerfPeriodScore.period_key == "2026-01",
        )
        .count()
    )
    assert score_count_t1 >= 1
    assert score_count_t2 >= 1


@pytest.mark.unit
def test_require_tenant_and_qualification_alert(db_session: Session):
    bare = User(
        username=f"sp_bare_{uuid4().hex[:6]}",
        password_hash=get_password_hash("t123"),
        real_name="bare",
        is_active=True,
        tenant_id=None,
    )
    db_session.add(bare)
    db_session.commit()
    with pytest.raises(HTTPException) as exc:
        SupplierPerformanceService(db_session, bare)
    assert exc.value.status_code == 403

    user = _user(db_session, 1, "alert")
    vendor = _vendor(db_session, 1, "ALERT")
    service = SupplierPerformanceService(db_session, user)
    service.upsert_profile(
        vendor.id,
        {
            "iso_cert_expiry": date.today() - timedelta(days=1),
            "admission_status": "APPROVED",
        },
    )
    alerts = service.qualification_alerts()
    assert alerts["count"] >= 1
    assert any(a["status"] == "EXPIRED" for a in alerts["items"])

    profile = (
        db_session.query(SupplierPerfProfile)
        .filter(
            SupplierPerfProfile.tenant_id == 1,
            SupplierPerfProfile.vendor_id == vendor.id,
        )
        .first()
    )
    assert profile is not None
    assert profile.iso_cert_expiry is not None
