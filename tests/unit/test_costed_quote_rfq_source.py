# -*- coding: utf-8 -*-
"""核价 source=rfq：定标价校验与过期拦截。"""

from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.core.security import get_password_hash
from app.models.procurement_price_fairness import PpfQuote, PpfRfq
from app.models.user import User
from app.modules.presale.models.core import PresaleSupportTicket
from app.modules.presale.services import costed_quote


def _user(db: Session) -> User:
    user = User(
        tenant_id=1,
        username=f"cq_rfq_{uuid4().hex[:8]}",
        password_hash=get_password_hash("t123"),
        real_name="核价询价",
        is_active=True,
        is_superuser=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _ticket(db: Session, user: User) -> PresaleSupportTicket:
    ticket = PresaleSupportTicket(
        tenant_id=user.tenant_id,
        ticket_no=f"PST-{uuid4().hex[:10]}",
        title="RFQ核价工单",
        ticket_type="QUOTATION",
        applicant_id=user.id,
        status="IN_PROGRESS",
    )
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    return ticket


def _awarded_rfq(db: Session, user: User, *, valid_until: date, price: str = "100.0000"):
    rfq = PpfRfq(
        tenant_id=user.tenant_id,
        rfq_no=f"RFQ{uuid4().hex[:10]}",
        material_code="MAT-RFQ",
        material_name="待询价传感器",
        specification="A1",
        quantity=Decimal("1"),
        estimated_amount=Decimal("100"),
        status="AWARDED",
        award_unit_price=Decimal(price),
        quote_valid_until=valid_until,
        source_type="PRESALE",
        created_by=user.id,
    )
    db.add(rfq)
    db.flush()
    quote = PpfQuote(
        tenant_id=user.tenant_id,
        rfq_id=rfq.id,
        supplier_name="询价供应商",
        unit_price_untaxed=Decimal(price),
        unit_price_taxed=Decimal(price) * Decimal("1.13"),
        tax_rate=Decimal("13"),
        quoted_at=date.today() - timedelta(days=3),
        valid_until=valid_until,
        is_valid=True,
    )
    db.add(quote)
    db.flush()
    rfq.awarded_quote_id = quote.id
    db.commit()
    db.refresh(rfq)
    return rfq


@pytest.mark.unit
def test_resolve_line_rfq_ok(db_session: Session):
    user = _user(db_session)
    rfq = _awarded_rfq(db_session, user, valid_until=date.today() + timedelta(days=10))
    line = costed_quote.CostLine(
        name="待询价传感器",
        unit="件",
        quantity=Decimal("2"),
        source="rfq",
        source_id=rfq.id,
        unit_cost=Decimal("100.0000"),
        specification="A1",
        category="材料",
    )
    price, evidence = costed_quote.resolve_line(db_session, user, line)
    assert price == Decimal("100.0000")
    assert evidence["source"] == "rfq"
    assert evidence["rfq_id"] == rfq.id
    assert evidence["supplier_name"] == "询价供应商"


@pytest.mark.unit
def test_resolve_line_rfq_price_mismatch(db_session: Session):
    user = _user(db_session)
    rfq = _awarded_rfq(db_session, user, valid_until=date.today() + timedelta(days=10))
    line = costed_quote.CostLine(
        name="待询价传感器",
        unit="件",
        quantity=Decimal("1"),
        source="rfq",
        source_id=rfq.id,
        unit_cost=Decimal("99.0000"),
        category="材料",
    )
    with pytest.raises(ValueError, match="定标价格已变化"):
        costed_quote.resolve_line(db_session, user, line)


@pytest.mark.unit
def test_resolve_line_rfq_expired(db_session: Session):
    user = _user(db_session)
    rfq = _awarded_rfq(db_session, user, valid_until=date.today() - timedelta(days=1))
    line = costed_quote.CostLine(
        name="待询价传感器",
        unit="件",
        quantity=Decimal("1"),
        source="rfq",
        source_id=rfq.id,
        unit_cost=Decimal("100.0000"),
        category="材料",
    )
    with pytest.raises(ValueError, match="过期"):
        costed_quote.resolve_line(db_session, user, line)


@pytest.mark.unit
def test_calculate_with_rfq_source(db_session: Session):
    user = _user(db_session)
    ticket = _ticket(db_session, user)
    rfq = _awarded_rfq(db_session, user, valid_until=date.today() + timedelta(days=5))
    request = costed_quote.CostRequest(
        ticket_id=ticket.id,
        margin_pct=Decimal("20"),
        tax_pct=Decimal("13"),
        items=[
            costed_quote.CostLine(
                name="待询价传感器",
                unit="件",
                quantity=Decimal("1"),
                source="rfq",
                source_id=rfq.id,
                unit_cost=Decimal("100.0000"),
                category="材料",
                station_group="测试工站",
            )
        ],
    )
    with patch.object(costed_quote, "require_modules", return_value=None):
        with patch.object(costed_quote, "_check_quantity_storage", return_value=None):
            result = costed_quote.calculate(db_session, user, request)
    assert result["items"][0]["evidence"]["source"] == "rfq"
    assert result["items"][0]["evidence"]["station_group"] == "测试工站"
    assert Decimal(result["cost_total"]) == Decimal("100.00")
