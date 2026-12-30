# -*- coding: utf-8 -*-
"""售前待询价 → ppf_rfqs 桥接：创建、回填、有效期与多租户隔离。"""

from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.security import get_password_hash
from app.models.procurement_price_fairness import PpfQuote, PpfRfq
from app.models.user import User
from app.modules.presale.models.core import PresaleSupportTicket
from app.modules.presale.services import presale_rfq_bridge as bridge


def _user(db: Session, tenant_id: int, name: str, *, superuser: bool = True) -> User:
    marker = uuid4().hex[:8]
    user = User(
        tenant_id=tenant_id,
        username=f"rfq_{name}_{marker}",
        password_hash=get_password_hash("t123"),
        real_name=name,
        is_active=True,
        is_superuser=superuser,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _ticket(db: Session, user: User) -> PresaleSupportTicket:
    ticket = PresaleSupportTicket(
        tenant_id=user.tenant_id,
        ticket_no=f"PST-{uuid4().hex[:10]}",
        title="询价桥接测试工单",
        ticket_type="QUOTATION",
        applicant_id=user.id,
        status="IN_PROGRESS",
    )
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    return ticket


@pytest.mark.unit
def test_pending_inquiry_detection():
    assert bridge.is_pending_inquiry(
        {"name": "新传感器", "source": "estimate", "unit_cost": None, "kind": "material"}
    )
    assert bridge.is_pending_inquiry({"name": "X", "price_status": "待询价", "kind": "CONCEPT"})
    # BOM source_type 默认 PURCHASE：无单价时应进入待询价
    assert bridge.is_pending_inquiry(
        {
            "name": "外购阀岛",
            "source": "estimate",
            "unit_cost": None,
            "kind": "PURCHASE",
            "price_status": "待询价",
        }
    )
    assert not bridge.is_pending_inquiry(
        {
            "name": "有价",
            "source": "purchase",
            "unit_cost": "12",
            "purchase": {"id": 1, "price": "12"},
            "kind": "material",
        }
    )
    assert not bridge.is_pending_inquiry(
        {"name": "工时", "source": "estimate", "unit_cost": None, "kind": "labor"}
    )
    # 已有明确单价的外购件不误伤
    assert not bridge.is_pending_inquiry(
        {
            "name": "有价外购",
            "source": "purchase",
            "unit_cost": "88",
            "purchase": {"id": 2, "price": "88"},
            "kind": "PURCHASE",
        }
    )


@pytest.mark.unit
def test_cost_line_key_stable():
    a = bridge.cost_line_key(name="针床", unit="套", specification="V2", material_code="M1")
    b = bridge.cost_line_key(name="针床", unit="套", specification="V2", material_code="M1")
    c = bridge.cost_line_key(name="针床", unit="套", specification="V3", material_code="M1")
    assert a == b
    assert a != c


@pytest.mark.unit
def test_collect_pending_from_plan():
    plan = {
        "materials": [
            {
                "name": "新阀岛",
                "unit": "套",
                "quantity": "1",
                "source": "estimate",
                "unit_cost": None,
                "kind": "CONCEPT",
                "group": "气动单元",
                "specification": "",
                "code": "",
            },
            {
                "name": "外购传感器",
                "unit": "件",
                "quantity": "1",
                "source": "estimate",
                "unit_cost": None,
                "kind": "PURCHASE",
                "price_status": "待询价",
                "group": "检测站",
                "specification": "PNP",
                "code": "SNS-1",
            },
            {
                "name": "标准气缸",
                "unit": "件",
                "quantity": "2",
                "source": "standard",
                "unit_cost": "88",
                "standard": {"id": 9, "price": "88"},
                "kind": "material",
                "code": "CYL-1",
            },
        ]
    }
    pending = bridge.collect_pending_from_plan(plan)
    assert len(pending) == 2
    names = {p["name"] for p in pending}
    assert names == {"新阀岛", "外购传感器"}
    valve = next(p for p in pending if p["name"] == "新阀岛")
    assert valve["station_group"] == "气动单元"
    assert valve["price_status"] == "待询价"


@pytest.mark.unit
def test_pending_line_accepts_price_status():
    """发起 RFQ 时前端回传 price_status 不应 422。"""
    key = bridge.cost_line_key(name="相机", unit="台", material_code="CAM")
    line = bridge.PendingLine(
        line_index=0,
        name="相机",
        unit="台",
        quantity=Decimal("1"),
        material_code="CAM",
        cost_line_key=key,
        price_status="待询价",
    )
    body = bridge.CreatePresaleRfqsRequest(lines=[line])
    assert body.lines[0].price_status == "待询价"


@pytest.mark.unit
def test_create_rfq_and_reuse(db_session: Session):
    user = _user(db_session, 1, "sales")
    ticket = _ticket(db_session, user)
    key = bridge.cost_line_key(name="视觉相机", unit="台", material_code="CAM-1")
    body = bridge.CreatePresaleRfqsRequest(
        lines=[
            bridge.PendingLine(
                line_index=0,
                name="视觉相机",
                unit="台",
                quantity=Decimal("1"),
                material_code="CAM-1",
                cost_line_key=key,
            )
        ]
    )
    first = bridge.create_rfqs_for_ticket(db_session, user, ticket.id, body)
    assert len(first) == 1
    assert first[0]["source_type"] == "PRESALE"
    assert first[0]["presale_ticket_id"] == ticket.id
    assert first[0]["reused"] is False

    second = bridge.create_rfqs_for_ticket(db_session, user, ticket.id, body)
    assert second[0]["id"] == first[0]["id"]
    assert second[0]["reused"] is True


@pytest.mark.unit
def test_tenant_isolation_list_and_apply(db_session: Session):
    u1 = _user(db_session, 1, "t1")
    u2 = _user(db_session, 2, "t2")
    t1 = _ticket(db_session, u1)
    key = bridge.cost_line_key(name="隔离物料", unit="件", material_code="ISO-1")
    created = bridge.create_rfqs_for_ticket(
        db_session,
        u1,
        t1.id,
        bridge.CreatePresaleRfqsRequest(
            lines=[
                bridge.PendingLine(
                    line_index=0,
                    name="隔离物料",
                    quantity=Decimal("1"),
                    material_code="ISO-1",
                    cost_line_key=key,
                )
            ]
        ),
    )
    rfq_id = created[0]["id"]

    listed = bridge.list_ticket_rfqs(db_session, u1, t1.id)
    assert any(r["id"] == rfq_id for r in listed)

    # 跨租户用户不能通过本工单访问（工单本身 404）
    with pytest.raises(HTTPException) as exc:
        bridge.list_ticket_rfqs(db_session, u2, t1.id)
    assert exc.value.status_code == 404


@pytest.mark.unit
def test_apply_awarded_and_expiry(db_session: Session):
    user = _user(db_session, 1, "apply")
    ticket = _ticket(db_session, user)
    key = bridge.cost_line_key(name="伺服", unit="套", material_code="SV-1")
    created = bridge.create_rfqs_for_ticket(
        db_session,
        user,
        ticket.id,
        bridge.CreatePresaleRfqsRequest(
            lines=[
                bridge.PendingLine(
                    line_index=0,
                    name="伺服",
                    quantity=Decimal("1"),
                    material_code="SV-1",
                    cost_line_key=key,
                )
            ]
        ),
    )
    rfq = db_session.query(PpfRfq).filter(PpfRfq.id == created[0]["id"]).one()

    with pytest.raises(ValueError, match="尚未定标"):
        bridge.apply_awarded_quote(db_session, user, ticket.id, rfq.id)

    quote = PpfQuote(
        tenant_id=user.tenant_id,
        rfq_id=rfq.id,
        supplier_name="供应商甲",
        unit_price_untaxed=Decimal("1234.5000"),
        unit_price_taxed=Decimal("1395.0000"),
        tax_rate=Decimal("13"),
        quoted_at=date.today() - timedelta(days=10),
        valid_until=date.today() + timedelta(days=30),
        is_valid=True,
    )
    db_session.add(quote)
    db_session.flush()
    rfq.status = "AWARDED"
    rfq.awarded_quote_id = quote.id
    rfq.award_unit_price = quote.unit_price_untaxed
    rfq.quote_valid_until = quote.valid_until
    db_session.commit()

    result = bridge.apply_awarded_quote(db_session, user, ticket.id, rfq.id)
    assert result["cost_line"]["source"] == "rfq"
    assert result["cost_line"]["source_id"] == rfq.id
    assert result["evidence"]["supplier_name"] == "供应商甲"

    rfq.quote_valid_until = date.today() - timedelta(days=1)
    db_session.commit()
    with pytest.raises(ValueError, match="过期"):
        bridge.apply_awarded_quote(db_session, user, ticket.id, rfq.id)


@pytest.mark.unit
def test_permission_denied_for_normal_user(db_session: Session):
    user = _user(db_session, 1, "noperm", superuser=False)
    ticket = _ticket(db_session, user)
    with pytest.raises(HTTPException) as exc:
        bridge.list_ticket_rfqs(db_session, user, ticket.id)
    assert exc.value.status_code == 403


@pytest.mark.unit
def test_create_rfq_with_price_status_passes(db_session: Session):
    user = _user(db_session, 1, "priced")
    ticket = _ticket(db_session, user)
    key = bridge.cost_line_key(name="光源", unit="套", material_code="LED-1")
    created = bridge.create_rfqs_for_ticket(
        db_session,
        user,
        ticket.id,
        bridge.CreatePresaleRfqsRequest(
            lines=[
                bridge.PendingLine(
                    line_index=0,
                    name="光源",
                    quantity=Decimal("1"),
                    material_code="LED-1",
                    cost_line_key=key,
                    price_status="待询价",
                )
            ]
        ),
    )
    assert len(created) == 1
    assert created[0]["material_name"] == "光源"


@pytest.mark.unit
def test_next_rfq_no_no_collision_same_second(db_session: Session, monkeypatch):
    """同秒连续生成 ≥5 张 RFQ 编号互不碰撞。"""
    from datetime import datetime as real_datetime
    from datetime import timezone as tz

    fixed = real_datetime(2026, 12, 29, 12, 0, 0, tzinfo=tz.utc)

    class _FrozenDatetime(real_datetime):
        @classmethod
        def now(cls, tz=None):  # noqa: A002 — 对齐 datetime.now 签名
            return fixed

    monkeypatch.setattr(bridge, "datetime", _FrozenDatetime)

    user = _user(db_session, 1, "burst")
    ticket = _ticket(db_session, user)
    lines = []
    for i in range(5):
        key = bridge.cost_line_key(
            name=f"物料{i}", unit="件", material_code=f"M-{i}", line_index=i
        )
        lines.append(
            bridge.PendingLine(
                line_index=i,
                name=f"物料{i}",
                quantity=Decimal("1"),
                material_code=f"M-{i}",
                cost_line_key=key,
            )
        )
    created = bridge.create_rfqs_for_ticket(
        db_session,
        user,
        ticket.id,
        bridge.CreatePresaleRfqsRequest(lines=lines),
    )
    nos = [item["rfq_no"] for item in created]
    assert len(nos) == 5
    assert len(set(nos)) == 5
    assert all(no.startswith("RFQ20261229120000") for no in nos)
