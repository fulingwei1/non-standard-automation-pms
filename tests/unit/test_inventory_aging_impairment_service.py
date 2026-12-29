"""底稿锁定、多租户隔离、权限相关服务层测试（不改动全局 conftest）。"""

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Optional
from uuid import uuid4

import pytest

from app.models.inventory_aging_impairment import (
    InvAgingAuditLog,
    InvAgingLine,
    InvAgingWorksheet,
    InvStaleItem,
)
from app.models.inventory_tracking import MaterialStock
from app.models.material import Material
from app.models.tenant import Tenant
from app.models.user import User
from app.services.inventory_aging_impairment import policy, worksheet
from app.services.inventory_aging_impairment.aging import aging_summary, build_stock_lines


def _tenant(db, suffix: str) -> Tenant:
    row = Tenant(
        tenant_code=f"inv-age-{suffix}",
        tenant_name=f"存货跌价租户{suffix}",
        status="ACTIVE",
    )
    db.add(row)
    db.flush()
    return row


def _user(db, tenant_id: int, suffix: str) -> User:
    row = User(
        tenant_id=tenant_id,
        username=f"inv_age_{suffix}",
        password_hash="x",
        is_active=True,
        real_name="测算员",
    )
    db.add(row)
    db.flush()
    return row


def _material(db, tenant_id: int, code: str, name: str, mtype: str = "原材料") -> Material:
    row = Material(
        tenant_id=tenant_id,
        material_code=code,
        material_name=name,
        material_type=mtype,
        standard_price=Decimal("10.00"),
        current_stock=Decimal("100"),
        is_active=True,
    )
    db.add(row)
    db.flush()
    return row


def _stock(
    db,
    tenant_id: int,
    material: Material,
    *,
    qty: str,
    unit: str,
    total: str,
    inbound: date,
    last_out: Optional[date] = None,
    batch: str = "B1",
    location: str = "WH-A",
    status: str = "NORMAL",
) -> MaterialStock:
    row = MaterialStock(
        tenant_id=tenant_id,
        material_id=material.id,
        material_code=material.material_code,
        material_name=material.material_name,
        location=location,
        batch_number=batch,
        quantity=Decimal(qty),
        available_quantity=Decimal(qty),
        reserved_quantity=Decimal("0"),
        unit_price=Decimal(unit),
        total_value=Decimal(total),
        status=status,
        last_in_date=datetime.combine(inbound, datetime.min.time()),
        last_out_date=(
            datetime.combine(last_out, datetime.min.time()) if last_out else None
        ),
    )
    db.add(row)
    db.flush()
    return row


@pytest.fixture
def twin_tenants(db_session):
    suffix = uuid4().hex[:8]
    t1 = _tenant(db_session, "a" + suffix)
    t2 = _tenant(db_session, "b" + suffix)
    u1 = _user(db_session, t1.id, "a" + suffix)
    u2 = _user(db_session, t2.id, "b" + suffix)
    as_of = date(2026, 12, 28)
    m1 = _material(db_session, t1.id, f"M1-{suffix}", "轴承A")
    m2 = _material(db_session, t2.id, f"M2-{suffix}", "轴承B")
    _stock(
        db_session,
        t1.id,
        m1,
        qty="10",
        unit="100.00",
        total="1000.00",
        inbound=as_of - timedelta(days=800),
        last_out=as_of - timedelta(days=400),
        batch="OLD",
    )
    _stock(
        db_session,
        t1.id,
        m1,
        qty="5",
        unit="50.00",
        total="250.00",
        inbound=as_of - timedelta(days=30),
        last_out=as_of - timedelta(days=5),
        batch="NEW",
        location="WH-B",
    )
    _stock(
        db_session,
        t2.id,
        m2,
        qty="20",
        unit="200.00",
        total="4000.00",
        inbound=as_of - timedelta(days=900),
        batch="T2",
    )
    db_session.commit()
    return {
        "db": db_session,
        "t1": t1,
        "t2": t2,
        "u1": u1,
        "u2": u2,
        "as_of": as_of,
        "suffix": suffix,
    }


class TestAgingAndStale:
    def test_build_lines_buckets_and_stale(self, twin_tenants):
        db = twin_tenants["db"]
        t1 = twin_tenants["t1"]
        as_of = twin_tenants["as_of"]
        lines = build_stock_lines(db, t1.id, as_of)
        assert len(lines) == 2
        by_batch = {ln["batch_number"]: ln for ln in lines}
        assert by_batch["OLD"]["aging_bucket"] == "OVER_2Y"
        assert by_batch["OLD"]["is_stale"] is True
        assert by_batch["OLD"]["provision"] == Decimal("1000.00")
        assert by_batch["NEW"]["aging_bucket"] == "0_90"
        assert by_batch["NEW"]["is_stale"] is False
        assert by_batch["NEW"]["provision"] == Decimal("0.00")

    def test_nrv_overrides_when_higher_impairment(self, twin_tenants):
        db = twin_tenants["db"]
        t1 = twin_tenants["t1"]
        as_of = twin_tenants["as_of"]
        code = f"M1-{twin_tenants['suffix']}"
        lines = build_stock_lines(
            db,
            t1.id,
            as_of,
            nrv_by_code={code: Decimal("50.00")},
        )
        # NEW batch book 250, NRV shared by code applies to both lines with that code
        new_line = next(ln for ln in lines if ln["batch_number"] == "NEW")
        # MAX(rate=0, nrv_gap=200) = 200
        assert new_line["provision"] == Decimal("200.00")
        assert new_line["net_amount"] == Decimal("50.00")


class TestWorksheetLockAndTenant:
    def test_confirm_locks_worksheet(self, twin_tenants):
        db = twin_tenants["db"]
        t1 = twin_tenants["t1"]
        u1 = twin_tenants["u1"]
        as_of = twin_tenants["as_of"]
        ws = worksheet.create_worksheet(
            db,
            tenant_id=t1.id,
            actor_id=u1.id,
            period="2026-12",
            as_of_date=as_of,
            note="unit",
        )
        db.commit()
        assert ws.status == "DRAFT"
        assert ws.line_count == 2
        assert ws.stale_count >= 1
        assert db.query(InvAgingLine).filter_by(worksheet_id=ws.id).count() == 2
        assert db.query(InvStaleItem).filter_by(tenant_id=t1.id).count() >= 1
        assert (
            db.query(InvAgingAuditLog)
            .filter_by(tenant_id=t1.id, action="CREATE_WORKSHEET")
            .count()
            == 1
        )

        confirmed = worksheet.confirm_worksheet(
            db, tenant_id=t1.id, actor_id=u1.id, worksheet_id=ws.id
        )
        db.commit()
        assert confirmed.status == "CONFIRMED"
        assert confirmed.reviewer_id == u1.id

        with pytest.raises(ValueError, match="锁定|确认"):
            worksheet.confirm_worksheet(
                db, tenant_id=t1.id, actor_id=u1.id, worksheet_id=ws.id
            )

    def test_tenant_isolation(self, twin_tenants):
        db = twin_tenants["db"]
        t1 = twin_tenants["t1"]
        t2 = twin_tenants["t2"]
        u1 = twin_tenants["u1"]
        u2 = twin_tenants["u2"]
        as_of = twin_tenants["as_of"]

        ws1 = worksheet.create_worksheet(
            db,
            tenant_id=t1.id,
            actor_id=u1.id,
            period="2026-12",
            as_of_date=as_of,
        )
        ws2 = worksheet.create_worksheet(
            db,
            tenant_id=t2.id,
            actor_id=u2.id,
            period="2026-12",
            as_of_date=as_of,
        )
        db.commit()

        list1 = worksheet.list_worksheets(db, t1.id, period="2026-12")
        list2 = worksheet.list_worksheets(db, t2.id, period="2026-12")
        assert {w.id for w in list1} == {ws1.id}
        assert {w.id for w in list2} == {ws2.id}

        with pytest.raises(ValueError, match="不存在"):
            worksheet.get_worksheet(db, t1.id, ws2.id)

        summary1 = aging_summary(db, t1.id, as_of)
        summary2 = aging_summary(db, t2.id, as_of)
        assert summary1["line_count"] == 2
        assert summary2["line_count"] == 1
        assert Decimal(summary2["total_book_cost"]) == Decimal("4000.00")

    def test_csv_export_contains_ipo_columns(self, twin_tenants):
        db = twin_tenants["db"]
        t1 = twin_tenants["t1"]
        u1 = twin_tenants["u1"]
        as_of = twin_tenants["as_of"]
        ws = worksheet.create_worksheet(
            db,
            tenant_id=t1.id,
            actor_id=u1.id,
            period="2026-12",
            as_of_date=as_of,
        )
        db.commit()
        csv_text = worksheet.export_csv(db, t1.id, ws.id)
        header = csv_text.splitlines()[0]
        for col in (
            "book_cost",
            "aging_bucket",
            "rate",
            "provision",
            "net_amount",
        ):
            assert col in header

    def test_policy_defaults_seeded(self, twin_tenants):
        db = twin_tenants["db"]
        t1 = twin_tenants["t1"]
        rows = policy.list_policies(db, t1.id)
        assert len(rows) == 25  # 5 classes × 5 buckets
        over = [
            r
            for r in rows
            if r["aging_bucket"] == "OVER_2Y" and r["inventory_class"] == "RAW_MATERIAL"
        ][0]
        assert Decimal(over["rate"]) == Decimal("1.0000")
        y12 = [
            r
            for r in rows
            if r["aging_bucket"] == "1_2Y" and r["inventory_class"] == "RAW_MATERIAL"
        ][0]
        assert Decimal(y12["rate"]) == Decimal("0.3000")
