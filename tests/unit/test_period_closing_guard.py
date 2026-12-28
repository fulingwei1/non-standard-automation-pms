# -*- coding: utf-8 -*-
"""关账硬锁守卫单元测试。"""

from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.common.date_range import get_month_range_by_ym
from app.common.pagination import PaginationParams
from app.models.period_closing import AccountingPeriod
from app.models.tenant import Tenant
from app.models.user import User
from app.services.period_closing.closing import PeriodClosingService
from app.services.period_closing.guard import PeriodClosingGuardService
from app.services.period_closing.voucher import PeriodClosingVoucherService


@pytest.fixture
def tenant_actor(db_session):
    suffix = uuid4().hex[:8]
    tenant = Tenant(
        tenant_code=f"PC-{suffix}",
        tenant_name="关账测试租户",
        status="ACTIVE",
    )
    db_session.add(tenant)
    db_session.flush()
    user = User(
        username=f"pc_actor_{suffix}",
        password_hash="x",
        is_active=True,
        tenant_id=tenant.id,
        real_name="关账经办",
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def _ensure_period(db, tenant_id, period, status="OPEN"):
    year, month = int(period[:4]), int(period[5:7])
    start, end = get_month_range_by_ym(year, month)
    row = (
        db.query(AccountingPeriod)
        .filter_by(tenant_id=tenant_id, period=period)
        .first()
    )
    if not row:
        row = AccountingPeriod(
            tenant_id=tenant_id,
            period=period,
            status=status,
            start_date=start,
            end_date=end,
            revision=0,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
    else:
        row.status = status
        db.commit()
        db.refresh(row)
    return row


class TestPeriodClosingGuard:
    def test_missing_period_allows(self, db_session, tenant_actor):
        guard = PeriodClosingGuardService(db_session)
        allowed, key, status, _ = guard.check(
            tenant_actor.tenant_id, date(2099, 1, 15)
        )
        assert allowed is True
        assert key == "2099-01"
        assert status is None

    def test_open_period_allows(self, db_session, tenant_actor):
        _ensure_period(db_session, tenant_actor.tenant_id, "2026-11", "OPEN")
        guard = PeriodClosingGuardService(db_session)
        allowed, key, status, _ = guard.check(
            tenant_actor.tenant_id, date(2026, 11, 10)
        )
        assert allowed is True
        assert key == "2026-11"
        assert status == "OPEN"

    def test_closed_period_blocks_backdate(self, db_session, tenant_actor):
        _ensure_period(db_session, tenant_actor.tenant_id, "2026-10", "CLOSED")
        guard = PeriodClosingGuardService(db_session)
        with pytest.raises(HTTPException) as exc:
            guard.ensure_open(tenant_actor.tenant_id, date(2026, 10, 5))
        assert exc.value.status_code == 409
        assert "关账" in str(exc.value.detail)


class TestPeriodClosingFlow:
    def test_close_and_reopen_audit(self, db_session, tenant_actor):
        svc = PeriodClosingService(db_session)
        period = "2026-09"
        approver = User(
            username=f"pc_approver_{uuid4().hex[:6]}",
            password_hash="x",
            is_active=True,
            tenant_id=tenant_actor.tenant_id,
            real_name="审批人",
        )
        db_session.add(approver)
        db_session.commit()
        db_session.refresh(approver)

        closed = svc.close(tenant_actor.tenant_id, period, tenant_actor)
        assert closed.status == "CLOSED"

        reopened = svc.reopen(
            tenant_actor.tenant_id,
            period,
            tenant_actor,
            reason="更正漏记成本",
            approver_id=approver.id,
            request_id=f"req-reopen-{uuid4().hex[:8]}",
        )
        assert reopened.status == "REOPENED"
        assert reopened.reopen_reason == "更正漏记成本"
        assert reopened.reopen_approver_id == approver.id
        assert reopened.reopen_approved_at is not None

        logs, total = svc.list_audit_logs(
            tenant_actor.tenant_id,
            period,
            PaginationParams(page=1, page_size=50, offset=0, limit=50),
        )
        actions = {log.action for log in logs}
        assert "CLOSE" in actions
        assert "REOPEN" in actions
        assert total >= 2

    def test_voucher_balance_and_export(self, db_session, tenant_actor):
        from app.models.project import Project, ProjectCost

        period = "2026-08"
        svc = PeriodClosingService(db_session)
        svc.get_or_create(tenant_actor.tenant_id, period, actor=tenant_actor)
        db_session.commit()

        project = Project(
            tenant_id=tenant_actor.tenant_id,
            project_name="关账测试项目",
            project_code=f"PJPC{uuid4().hex[:6]}",
            stage="S3",
            actual_cost=0,
            created_by=tenant_actor.id,
        )
        db_session.add(project)
        db_session.flush()

        cost_kwargs = {
            "project_id": project.id,
            "amount": Decimal("1000.00"),
            "cost_date": date(2026, 8, 12),
            "tenant_id": tenant_actor.tenant_id,
            "cost_category": "MATERIAL",
            "cost_type": "MATERIAL",
            "description": "材料领用",
            "created_by": tenant_actor.id,
        }
        db_session.add(ProjectCost(**cost_kwargs))
        db_session.commit()

        voucher_svc = PeriodClosingVoucherService(db_session)
        data = voucher_svc.generate(tenant_actor.tenant_id, period, tenant_actor)
        assert data["balanced"] is True
        assert Decimal(str(data["total_debit"])) == Decimal(str(data["total_credit"]))

        csv_text = voucher_svc.export_csv(
            tenant_actor.tenant_id, period, fmt="kingdee"
        )
        assert "科目代码" in csv_text
        assert "JZ-" in csv_text

        workbook = voucher_svc.export_audit_workbook_csv(
            tenant_actor.tenant_id, period
        )
        assert "是否平衡" in workbook

    def test_tenant_isolation(self, db_session, tenant_actor):
        other_tenant = Tenant(
            tenant_code=f"PC-O-{uuid4().hex[:6]}",
            tenant_name="其他租户",
            status="ACTIVE",
        )
        db_session.add(other_tenant)
        db_session.commit()
        db_session.refresh(other_tenant)

        _ensure_period(db_session, tenant_actor.tenant_id, "2026-07", "CLOSED")
        guard = PeriodClosingGuardService(db_session)
        allowed, _, status, _ = guard.check(other_tenant.id, date(2026, 7, 1))
        assert allowed is True
        assert status is None
