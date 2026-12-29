# -*- coding: utf-8 -*-
"""发出商品审计服务单元测试。"""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.schemas.shipped_goods_audit import (
    ConfirmationCampaignCreate,
    ConfirmationLetterUpdate,
    ShippedGoodsLedgerAdvance,
    ShippedGoodsLedgerCreate,
    ShippedGoodsLedgerWriteOff,
    StockCountLineCreate,
    StockCountTaskCreate,
    VarianceActionRequest,
)
from app.models.user import User
from app.services.shipped_goods_audit import confirmation, dashboard, ledger, stock_count
from app.services.shipped_goods_audit.ledger import calc_overdue_level


@pytest.fixture
def admin_user(db_session):
    from app.core.security import get_password_hash
    from app.models.tenant import Tenant

    user = db_session.query(User).filter(User.username == "admin").first()
    if user is None:
        tenant = db_session.query(Tenant).order_by(Tenant.id.asc()).first()
        if tenant is None:
            tenant = Tenant(
                tenant_code="SGA-TEST",
                tenant_name="发出商品审计测试租户",
                status="ACTIVE",
            )
            db_session.add(tenant)
            db_session.flush()
        user = User(
            tenant_id=tenant.id,
            username="admin",
            password_hash=get_password_hash("admin123"),
            real_name="系统管理员",
            is_active=True,
            is_superuser=True,
        )
        db_session.add(user)
        db_session.commit()
        db_session.refresh(user)
    assert user.tenant_id is not None
    return user


@pytest.mark.unit
def test_calc_overdue_level_thresholds():
    base = date(2026, 12, 31)
    assert calc_overdue_level(base - timedelta(days=30), base) == "NONE"
    assert calc_overdue_level(base - timedelta(days=100), base) == "D90"
    assert calc_overdue_level(base - timedelta(days=200), base) == "D180"
    assert calc_overdue_level(base - timedelta(days=400), base) == "D365"


@pytest.mark.unit
def test_ledger_lifecycle_and_write_off(db_session, admin_user):
    db = db_session
    tid = admin_user.tenant_id
    row = ledger.create_ledger(
        db,
        tid,
        admin_user.id,
        ShippedGoodsLedgerCreate(
            equipment_name="EOL测试机",
            customer_name="某车企",
            book_amount=Decimal("1280000.00"),
            ship_date=date(2026, 1, 10),
            site_address="客户一厂区A栋",
            site_keeper="张三",
            is_demo_loan=False,
        ),
    )
    assert row.ledger_no.startswith("SGL")
    assert row.status == "SHIPPED"

    row = ledger.advance_ledger(
        db,
        row,
        ShippedGoodsLedgerAdvance(
            target_status="IN_TRANSIT",
            receive_date=date(2026, 1, 15),
        ),
    )
    assert row.status == "IN_TRANSIT"

    row = ledger.advance_ledger(
        db,
        row,
        ShippedGoodsLedgerAdvance(
            target_status="SITE_STORED",
            site_address="客户一厂区A栋",
            site_keeper="张三",
            as_of_date=date(2026, 2, 1),
        ),
    )
    assert row.status in ("SITE_STORED", "OVERDUE")
    assert row.site_days is not None

    row = ledger.advance_ledger(
        db,
        row,
        ShippedGoodsLedgerAdvance(
            target_status="FINAL_ACCEPTED",
            final_accept_date=date(2026, 6, 1),
        ),
    )
    assert row.status == "FINAL_ACCEPTED"

    row = ledger.write_off_ledger(
        db,
        row,
        ShippedGoodsLedgerWriteOff(
            write_off_amount=Decimal("1280000.00"),
            final_accept_date=date(2026, 6, 1),
        ),
    )
    assert row.status == "WRITTEN_OFF"
    assert row.write_off_amount == Decimal("1280000.00")


@pytest.mark.unit
def test_confirmation_generate_and_reply(db_session, admin_user):
    db = db_session
    tid = admin_user.tenant_id
    ledger.create_ledger(
        db,
        tid,
        admin_user.id,
        ShippedGoodsLedgerCreate(
            equipment_name="ICT治具",
            customer_name="函证客户A",
            book_amount=Decimal("500000.00"),
            ship_date=date(2026, 6, 1),
        ),
    )
    campaign = confirmation.create_campaign(
        db,
        tid,
        admin_user.id,
        ConfirmationCampaignCreate(
            title="2026年末发出商品函证",
            balance_sheet_date=date(2026, 12, 31),
        ),
    )
    letters = confirmation.generate_letters(db, campaign, send_date=date(2027, 1, 5))
    assert len(letters) >= 1
    letter = letters[0]
    updated = confirmation.update_letter(
        db,
        letter,
        ConfirmationLetterUpdate(
            reply_status="MATCHED",
            reply_date=date(2027, 1, 20),
            confirmed_amount=letter.book_amount,
        ),
    )
    assert updated.reply_status == "MATCHED"


@pytest.mark.unit
def test_stock_count_variance_approval_flow(db_session, admin_user):
    db = db_session
    tid = admin_user.tenant_id
    task = stock_count.create_task(
        db,
        tid,
        admin_user.id,
        StockCountTaskCreate(
            title="年终抽盘",
            count_type="SAMPLE",
            count_date=date(2026, 12, 30),
            warehouse_name="主仓",
            lines=[
                StockCountLineCreate(
                    material_name="标准气缸",
                    book_qty=Decimal("10"),
                    counted_qty=Decimal("8"),
                    unit_cost=Decimal("250.00"),
                )
            ],
        ),
    )
    assert task.status == "COUNTING"
    assert stock_count.task_diff_total(db, task.id) == Decimal("-500.00")

    variance = stock_count.submit_variance(db, task, admin_user.id)
    assert variance.status == "PENDING_WAREHOUSE"

    variance = stock_count.warehouse_approve(
        db, variance, admin_user.id, VarianceActionRequest(note="仓复核")
    )
    assert variance.status == "PENDING_FINANCE"

    variance = stock_count.finance_approve(
        db, variance, admin_user.id, VarianceActionRequest(note="财审过")
    )
    assert variance.status == "APPROVED"
    logs = stock_count.list_approval_logs(db, variance.id)
    assert len(logs) >= 3


@pytest.mark.unit
def test_dashboard_summary_counts(db_session, admin_user):
    db = db_session
    tid = admin_user.tenant_id
    ledger.create_ledger(
        db,
        tid,
        admin_user.id,
        ShippedGoodsLedgerCreate(
            equipment_name="老化柜",
            customer_name="汇总客户",
            book_amount=Decimal("100.00"),
            ship_date=date.today() - timedelta(days=200),
        ),
    )
    ledger.refresh_overdue(db, tid, as_of=date.today())
    summary = dashboard.get_summary(db, tid)
    assert summary.shipped_goods_total_amount >= Decimal("100.00")
    assert summary.open_ledger_count >= 1
