"""呆滞料优先领用：精确/规格匹配、预留防超扣、跳过必填、多租户隔离。"""

from datetime import date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from app.models.inventory_aging_impairment import (
    InvStaleReuseReservation,
    InvStaleSkipJustification,
)
from app.models.inventory_tracking import MaterialStock
from app.models.material import Material
from app.models.tenant import Tenant
from app.models.user import User
from app.services.inventory_aging_impairment import reuse
from app.services.inventory_aging_impairment.reuse import (
    check_slow_moving_reuse_candidates,
)


def _tenant(db, suffix: str) -> Tenant:
    row = Tenant(
        tenant_code=f"sru-{suffix}",
        tenant_name=f"复用租户{suffix}",
        status="ACTIVE",
    )
    db.add(row)
    db.flush()
    return row


def _user(db, tenant_id: int, suffix: str) -> User:
    row = User(
        tenant_id=tenant_id,
        username=f"sru_{suffix}",
        password_hash="x",
        is_active=True,
        real_name="复用员",
    )
    db.add(row)
    db.flush()
    return row


def _material(db, tenant_id: int, code: str, name: str, **kw) -> Material:
    row = Material(
        tenant_id=tenant_id,
        material_code=code,
        material_name=name,
        material_type="原材料",
        specification=kw.get("specification", "SKF-6204"),
        category_id=kw.get("category_id"),
        standard_price=Decimal("10.00"),
        current_stock=Decimal("100"),
        is_active=True,
    )
    db.add(row)
    db.flush()
    return row


def _stock(db, tenant_id, material, *, qty, unit, total, inbound, batch="B1"):
    row = MaterialStock(
        tenant_id=tenant_id,
        material_id=material.id,
        material_code=material.material_code,
        material_name=material.material_name,
        location="WH-A",
        batch_number=batch,
        quantity=Decimal(qty),
        available_quantity=Decimal(qty),
        reserved_quantity=Decimal("0"),
        unit_price=Decimal(unit),
        total_value=Decimal(total),
        status="NORMAL",
        last_in_date=datetime.combine(inbound, datetime.min.time()),
        last_out_date=None,
    )
    db.add(row)
    db.flush()
    return row


@pytest.fixture
def reuse_case(db_session):
    suffix = uuid4().hex[:8]
    t1 = _tenant(db_session, "a" + suffix)
    t2 = _tenant(db_session, "b" + suffix)
    u1 = _user(db_session, t1.id, "a" + suffix)
    u2 = _user(db_session, t2.id, "b" + suffix)
    as_of = date(2026, 12, 28)
    old = as_of - timedelta(days=800)

    m_exact = _material(db_session, t1.id, f"EX-{suffix}", "精确轴承")
    m_alt = _material(
        db_session,
        t1.id,
        f"ALT-{suffix}",
        "替代轴承",
        specification="SKF-6204 ZZ",
    )
    m_other = _material(
        db_session,
        t1.id,
        f"OT-{suffix}",
        "无关物料",
        specification="OTHER-SPEC",
    )
    s_exact = _stock(
        db_session, t1.id, m_exact, qty="10", unit="50.00", total="500.00", inbound=old
    )
    s_alt = _stock(
        db_session,
        t1.id,
        m_alt,
        qty="8",
        unit="40.00",
        total="320.00",
        inbound=old,
        batch="ALT",
    )
    _stock(
        db_session,
        t1.id,
        m_other,
        qty="5",
        unit="10.00",
        total="50.00",
        inbound=old,
        batch="OT",
    )
    m2 = _material(db_session, t2.id, f"T2-{suffix}", "租户二呆滞")
    s2 = _stock(
        db_session, t2.id, m2, qty="20", unit="100.00", total="2000.00", inbound=old
    )
    db_session.commit()
    return {
        "db": db_session,
        "t1": t1,
        "t2": t2,
        "u1": u1,
        "u2": u2,
        "as_of": as_of,
        "m_exact": m_exact,
        "m_alt": m_alt,
        "s_exact": s_exact,
        "s_alt": s_alt,
        "s2": s2,
        "suffix": suffix,
    }


class TestMatchCandidates:
    def test_exact_and_spec_alt(self, reuse_case):
        db = reuse_case["db"]
        t1 = reuse_case["t1"]
        result = check_slow_moving_reuse_candidates(
            db,
            t1.id,
            [
                {
                    "material_id": reuse_case["m_exact"].id,
                    "material_code": reuse_case["m_exact"].material_code,
                    "quantity": "3",
                    "specification": "SKF-6204",
                }
            ],
            as_of=reuse_case["as_of"],
        )
        hit = result["items"][0]
        assert hit["has_candidates"] is True
        assert any(
            c["stock_id"] == reuse_case["s_exact"].id for c in hit["exact"]
        )
        assert any(c["match_type"] == "SPEC_ALT" for c in hit["alternatives"])
        assert all(
            c["material_code"] != reuse_case["m_exact"].material_code
            for c in hit["alternatives"]
        )

    def test_keyword_category_filter(self, reuse_case):
        db = reuse_case["db"]
        t1 = reuse_case["t1"]
        result = check_slow_moving_reuse_candidates(
            db,
            t1.id,
            [{"keyword": "轴承", "quantity": "1"}],
            as_of=reuse_case["as_of"],
        )
        codes = {
            c["material_code"]
            for hit in result["items"]
            for c in hit["exact"] + hit["alternatives"]
        }
        assert f"OT-{reuse_case['suffix']}" not in codes


class TestReserveAndSkip:
    def test_reserve_locks_and_savings(self, reuse_case):
        db = reuse_case["db"]
        t1 = reuse_case["t1"]
        u1 = reuse_case["u1"]
        stock = reuse_case["s_exact"]
        before = Decimal(str(stock.available_quantity))
        row = reuse.reserve_reuse(
            db,
            tenant_id=t1.id,
            actor_id=u1.id,
            stock_id=stock.id,
            quantity="4",
            source_type="purchase_request",
            source_ref="PR-DEMO",
            request_id=str(uuid4()),
            as_of=reuse_case["as_of"],
        )
        db.commit()
        db.refresh(stock)
        assert row.saved_amount == Decimal("200.00")
        assert Decimal(str(stock.available_quantity)) == before - Decimal("4")
        assert (
            db.query(InvStaleReuseReservation)
            .filter_by(tenant_id=t1.id, id=row.id)
            .count()
            == 1
        )

    def test_reserve_prevents_over_allocate(self, reuse_case):
        db = reuse_case["db"]
        t1 = reuse_case["t1"]
        u1 = reuse_case["u1"]
        with pytest.raises(ValueError, match="可用库存不足"):
            reuse.reserve_reuse(
                db,
                tenant_id=t1.id,
                actor_id=u1.id,
                stock_id=reuse_case["s_exact"].id,
                quantity="999",
                source_type="bom",
                request_id=str(uuid4()),
                as_of=reuse_case["as_of"],
            )

    def test_skip_requires_note(self, reuse_case):
        db = reuse_case["db"]
        t1 = reuse_case["t1"]
        u1 = reuse_case["u1"]
        with pytest.raises(ValueError, match="理由"):
            reuse.skip_justification(
                db,
                tenant_id=t1.id,
                actor_id=u1.id,
                material_code=reuse_case["m_exact"].material_code,
                reason_code="CUSTOMER_BRAND",
                reason_note=" ",
                source_type="purchase_order",
            )

    def test_skip_persists_audit_row(self, reuse_case):
        db = reuse_case["db"]
        t1 = reuse_case["t1"]
        u1 = reuse_case["u1"]
        row = reuse.skip_justification(
            db,
            tenant_id=t1.id,
            actor_id=u1.id,
            material_code=reuse_case["m_exact"].material_code,
            reason_code="CUSTOMER_BRAND",
            reason_note="客户指定品牌 SKF",
            source_type="purchase_request",
            candidate_stock_id=reuse_case["s_exact"].id,
            candidate_saved_amount="200.00",
            request_id=str(uuid4()),
        )
        db.commit()
        assert row.id
        assert (
            db.query(InvStaleSkipJustification)
            .filter_by(tenant_id=t1.id, id=row.id)
            .one()
            .reason_code
            == "CUSTOMER_BRAND"
        )

    def test_tenant_isolation(self, reuse_case):
        db = reuse_case["db"]
        t1 = reuse_case["t1"]
        t2 = reuse_case["t2"]
        u1 = reuse_case["u1"]
        # t1 不能预留 t2 库存
        with pytest.raises(ValueError, match="不存在"):
            reuse.reserve_reuse(
                db,
                tenant_id=t1.id,
                actor_id=u1.id,
                stock_id=reuse_case["s2"].id,
                quantity="1",
                source_type="bom",
                request_id=str(uuid4()),
                as_of=reuse_case["as_of"],
            )
        hit1 = check_slow_moving_reuse_candidates(
            db,
            t1.id,
            [{"material_code": reuse_case["m_exact"].material_code}],
            as_of=reuse_case["as_of"],
        )
        codes = {
            c["material_code"]
            for h in hit1["items"]
            for c in h["exact"] + h["alternatives"]
        }
        assert f"T2-{reuse_case['suffix']}" not in codes

        dash = reuse.reuse_dashboard(db, t2.id)
        assert dash["reuse_count"] == 0
        assert dash["total_saved_amount"] == "0.00"
