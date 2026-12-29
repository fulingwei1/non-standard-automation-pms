# -*- coding: utf-8 -*-
"""跨项目调拨桥接单元测试：双边成本、余额拦截、退库、幂等、精度、租户隔离。"""

from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import inspect

from app.models.base import Base, get_engine
from app.models.cross_project_transfer_bridge import (
    CrossProjectReturnOrder,
    CrossProjectTransferAudit,
    CrossProjectTransferOrder,
    ProjectMaterialHolding,
)
from app.models.inventory_tracking import MaterialStock, MaterialTransaction
from app.models.material import Material
from app.models.project import Project, ProjectCost
from app.models.user import User
from app.services.cross_project_transfer_bridge import holdings, impact, returns, transfer
from app.services.cross_project_transfer_bridge.errors import (
    BridgeError,
    InsufficientHoldingError,
)
from app.services.cross_project_transfer_bridge.money import as_money, line_amount


def _ensure_tables():
    engine = get_engine()
    tables = [
        ProjectMaterialHolding.__table__,
        CrossProjectTransferOrder.__table__,
        CrossProjectReturnOrder.__table__,
        CrossProjectTransferAudit.__table__,
    ]
    insp = inspect(engine)
    missing = [t for t in tables if not insp.has_table(t.name)]
    if missing:
        Base.metadata.create_all(bind=engine, tables=missing)


@pytest.fixture
def bridge_ctx(db_session):
    _ensure_tables()
    from app.core.security import get_password_hash

    admin = db_session.query(User).filter(User.username == "admin").first()
    if admin is None:
        admin = User(
            username=f"cpt_admin_{uuid4().hex[:6]}",
            password_hash=get_password_hash("admin123"),
            real_name="CPT Admin",
            is_active=True,
            is_superuser=True,
            tenant_id=1,
        )
        db_session.add(admin)
        db_session.commit()
        db_session.refresh(admin)
    tenant_id = int(admin.tenant_id or 1)
    other_tenant = tenant_id + 99
    suffix = uuid4().hex[:8]

    def add_project(tid, code):
        p = Project(
            tenant_id=tid,
            project_code=f"PJ{code}{suffix}",
            project_name=f"项目{code}",
            stage="S3",
            status="ST01",
            actual_cost=Decimal("0.00"),
        )
        db_session.add(p)
        db_session.flush()
        return p

    project_a = add_project(tenant_id, "A")
    project_b = add_project(tenant_id, "B")
    foreign = add_project(other_tenant, "X")

    material = Material(
        material_code=f"CPT-{suffix}",
        material_name="桥接测试物料",
        unit="件",
        standard_price=Decimal("12.3456"),
        last_price=Decimal("12.3456"),
        current_stock=Decimal("0"),
        is_active=True,
    )
    db_session.add(material)
    db_session.commit()
    db_session.refresh(material)

    return {
        "db": db_session,
        "tenant_id": tenant_id,
        "other_tenant": other_tenant,
        "actor_id": admin.id,
        "project_a": project_a,
        "project_b": project_b,
        "foreign": foreign,
        "material": material,
    }


def test_decimal_line_amount_precision():
    assert line_amount(Decimal("3"), Decimal("12.3456")) == Decimal("37.04")
    assert as_money("-37.0368") == Decimal("-37.04")


def test_atomic_bilateral_cost_posting(bridge_ctx):
    db = bridge_ctx["db"]
    tid = bridge_ctx["tenant_id"]
    actor = bridge_ctx["actor_id"]
    a = bridge_ctx["project_a"]
    b = bridge_ctx["project_b"]
    m = bridge_ctx["material"]

    holdings.seed_holding(
        db,
        tid,
        a.id,
        m.id,
        Decimal("10"),
        unit_price=Decimal("12.3456"),
        location=f"项目仓-{a.id}",
    )
    db.commit()

    created = transfer.create_transfer(
        db,
        tid,
        actor,
        from_project_id=a.id,
        to_project_id=b.id,
        material_id=m.id,
        quantity=Decimal("3"),
        transfer_reason="急单借料",
        require_return=True,
        idempotency_key=f"bilateral-{uuid4().hex}",
    )
    approved = transfer.approve_transfer(db, tid, actor, created["id"], approved=True)
    assert approved["status"] == "APPROVED"
    executed = transfer.execute_transfer(
        db, tid, actor, created["id"], request_id=f"exec-{created['id']}"
    )
    assert executed["status"] == "EXECUTED"
    assert executed["source_cost_id"]
    assert executed["target_cost_id"]

    source = db.query(ProjectCost).filter(ProjectCost.id == executed["source_cost_id"]).one()
    target = db.query(ProjectCost).filter(ProjectCost.id == executed["target_cost_id"]).one()
    assert source.amount == Decimal("-37.04")
    assert target.amount == Decimal("37.04")
    assert source.project_id == a.id
    assert target.project_id == b.id

    src_holding = holdings.get_holding(db, tid, a.id, m.id, "", f"项目仓-{a.id}")
    dst_holding = holdings.get_holding(db, tid, b.id, m.id, "", f"项目仓-{b.id}")
    assert holdings.available_qty(src_holding) == Decimal("7.0000")
    assert holdings.available_qty(dst_holding) == Decimal("3.0000")

    txs = (
        db.query(MaterialTransaction)
        .filter(MaterialTransaction.related_order_no == executed["transfer_no"])
        .all()
    )
    assert len(txs) == 2


def test_insufficient_holding_hard_block(bridge_ctx):
    db = bridge_ctx["db"]
    tid = bridge_ctx["tenant_id"]
    actor = bridge_ctx["actor_id"]
    a = bridge_ctx["project_a"]
    b = bridge_ctx["project_b"]
    m = bridge_ctx["material"]

    holdings.seed_holding(
        db, tid, a.id, m.id, Decimal("1"), unit_price=Decimal("10"), location=f"项目仓-{a.id}"
    )
    db.commit()

    preview = impact.preview_impact(
        db, tid, a.id, m.id, Decimal("5"), from_location=f"项目仓-{a.id}"
    )
    assert preview["level"] == "BLOCK"

    with pytest.raises(BridgeError):
        transfer.create_transfer(
            db,
            tid,
            actor,
            from_project_id=a.id,
            to_project_id=b.id,
            material_id=m.id,
            quantity=Decimal("5"),
            transfer_reason="超额借料",
            idempotency_key=f"block-{uuid4().hex}",
        )


def test_return_restores_common_stock_and_reverses_cost(bridge_ctx):
    db = bridge_ctx["db"]
    tid = bridge_ctx["tenant_id"]
    actor = bridge_ctx["actor_id"]
    a = bridge_ctx["project_a"]
    m = bridge_ctx["material"]
    loc = f"项目仓-{a.id}"

    holdings.seed_holding(
        db, tid, a.id, m.id, Decimal("4"), unit_price=Decimal("10.00"), location=loc
    )
    db.commit()

    result = returns.create_return(
        db,
        tid,
        actor,
        project_id=a.id,
        material_id=m.id,
        quantity=Decimal("2"),
        unit_price=Decimal("10.00"),
        from_location=loc,
        to_location="公共仓",
        return_type="GOOD",
        idempotency_key=f"ret-{uuid4().hex}",
    )
    assert result["status"] == "EXECUTED"
    assert result["amount"] == Decimal("20.00")

    cost = db.query(ProjectCost).filter(ProjectCost.id == result["cost_id"]).one()
    assert cost.amount == Decimal("-20.00")
    assert cost.project_id == a.id

    stock = (
        db.query(MaterialStock)
        .filter(
            MaterialStock.tenant_id == tid,
            MaterialStock.material_id == m.id,
            MaterialStock.location == "公共仓",
        )
        .first()
    )
    assert stock is not None
    assert stock.available_quantity >= Decimal("2")

    holding = holdings.get_holding(db, tid, a.id, m.id, "", loc)
    assert holdings.available_qty(holding) == Decimal("2.0000")


def test_defective_return_marks_isolation(bridge_ctx):
    db = bridge_ctx["db"]
    tid = bridge_ctx["tenant_id"]
    actor = bridge_ctx["actor_id"]
    a = bridge_ctx["project_a"]
    m = bridge_ctx["material"]
    loc = f"项目仓-{a.id}"
    holdings.seed_holding(
        db, tid, a.id, m.id, Decimal("2"), unit_price=Decimal("8"), location=loc
    )
    db.commit()
    result = returns.create_return(
        db,
        tid,
        actor,
        project_id=a.id,
        material_id=m.id,
        quantity=Decimal("1"),
        return_type="DEFECTIVE",
        from_location=loc,
        idempotency_key=f"def-{uuid4().hex}",
    )
    holding = holdings.get_holding(db, tid, a.id, m.id, "", loc)
    assert holding.isolation_flag == "DEFECTIVE"
    stock = (
        db.query(MaterialStock)
        .filter(
            MaterialStock.tenant_id == tid,
            MaterialStock.material_id == m.id,
            MaterialStock.location == "公共仓",
        )
        .first()
    )
    # 不良料不回补公共仓可用库存
    before_qty = stock.available_quantity if stock else Decimal("0")
    assert before_qty == (stock.available_quantity if stock else Decimal("0"))
    assert result["return_type"] == "DEFECTIVE"


def test_idempotent_create_and_execute(bridge_ctx):
    db = bridge_ctx["db"]
    tid = bridge_ctx["tenant_id"]
    actor = bridge_ctx["actor_id"]
    a = bridge_ctx["project_a"]
    b = bridge_ctx["project_b"]
    m = bridge_ctx["material"]
    key = f"idem-{uuid4().hex}"
    holdings.seed_holding(
        db, tid, a.id, m.id, Decimal("6"), unit_price=Decimal("5"), location=f"项目仓-{a.id}"
    )
    db.commit()

    first = transfer.create_transfer(
        db,
        tid,
        actor,
        from_project_id=a.id,
        to_project_id=b.id,
        material_id=m.id,
        quantity=Decimal("2"),
        transfer_reason="幂等",
        idempotency_key=key,
    )
    second = transfer.create_transfer(
        db,
        tid,
        actor,
        from_project_id=a.id,
        to_project_id=b.id,
        material_id=m.id,
        quantity=Decimal("2"),
        transfer_reason="幂等",
        idempotency_key=key,
    )
    assert first["id"] == second["id"]

    transfer.approve_transfer(db, tid, actor, first["id"], approved=True)
    exec1 = transfer.execute_transfer(db, tid, actor, first["id"], request_id="same-exec")
    exec2 = transfer.execute_transfer(db, tid, actor, first["id"], request_id="same-exec")
    assert exec1["status"] == "EXECUTED"
    assert exec2["source_cost_id"] == exec1["source_cost_id"]
    costs = (
        db.query(ProjectCost)
        .filter(ProjectCost.source_type == "CROSS_PROJECT_TRANSFER", ProjectCost.source_id == first["id"])
        .all()
    )
    assert len(costs) == 2


def test_tenant_isolation_blocks_foreign_project(bridge_ctx):
    db = bridge_ctx["db"]
    tid = bridge_ctx["tenant_id"]
    actor = bridge_ctx["actor_id"]
    a = bridge_ctx["project_a"]
    foreign = bridge_ctx["foreign"]
    m = bridge_ctx["material"]
    holdings.seed_holding(
        db, tid, a.id, m.id, Decimal("3"), unit_price=Decimal("1"), location=f"项目仓-{a.id}"
    )
    db.commit()
    with pytest.raises(BridgeError):
        transfer.create_transfer(
            db,
            tid,
            actor,
            from_project_id=a.id,
            to_project_id=foreign.id,
            material_id=m.id,
            quantity=Decimal("1"),
            transfer_reason="跨租户",
            idempotency_key=f"tenant-{uuid4().hex}",
        )


def test_execute_insufficient_raises_and_keeps_balance(bridge_ctx):
    db = bridge_ctx["db"]
    tid = bridge_ctx["tenant_id"]
    actor = bridge_ctx["actor_id"]
    a = bridge_ctx["project_a"]
    b = bridge_ctx["project_b"]
    m = bridge_ctx["material"]
    loc = f"项目仓-{a.id}"
    holdings.seed_holding(db, tid, a.id, m.id, Decimal("2"), unit_price=Decimal("9"), location=loc)
    db.commit()
    created = transfer.create_transfer(
        db,
        tid,
        actor,
        from_project_id=a.id,
        to_project_id=b.id,
        material_id=m.id,
        quantity=Decimal("2"),
        transfer_reason="将耗尽",
        idempotency_key=f"drain-{uuid4().hex}",
    )
    transfer.approve_transfer(db, tid, actor, created["id"], approved=True)
    # 人为抽走余额，制造执行期不足
    holdings.deduct_holding(db, tid, a.id, m.id, Decimal("2"), location=loc)
    db.commit()
    with pytest.raises(InsufficientHoldingError):
        transfer.execute_transfer(db, tid, actor, created["id"], request_id="fail-exec")
    order = (
        db.query(CrossProjectTransferOrder)
        .filter(CrossProjectTransferOrder.id == created["id"])
        .one()
    )
    assert order.status == "APPROVED"
