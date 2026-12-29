# -*- coding: utf-8 -*-
"""月度财务关账 API 测试。"""

from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.period_closing import AccountingPeriod
from app.models.project import Project, ProjectCost
from app.models.user import User
from app.common.date_range import get_month_range_by_ym


ROOT = f"{settings.API_V1_PREFIX}/period-closing"


@pytest.fixture
def pc_headers(admin_auth_headers):
    if not admin_auth_headers:
        pytest.skip("Admin headers not available")
    return admin_auth_headers


@pytest.fixture
def pc_admin(db_session: Session):
    user = db_session.query(User).filter_by(username="admin").first()
    if not user:
        pytest.skip("admin 用户不存在")
    if user.tenant_id is None:
        # 部分环境 admin 为平台超管，补一个租户上下文用户关联
        tenant_user = (
            db_session.query(User)
            .filter(User.tenant_id.isnot(None))
            .order_by(User.id)
            .first()
        )
        if tenant_user:
            return tenant_user
    return user


def _seed_period(db: Session, tenant_id: int, period: str, status: str = "OPEN"):
    year, month = int(period[:4]), int(period[5:7])
    start, end = get_month_range_by_ym(year, month)
    row = (
        db.query(AccountingPeriod)
        .filter_by(tenant_id=tenant_id, period=period)
        .first()
    )
    if row is None:
        row = AccountingPeriod(
            tenant_id=tenant_id,
            period=period,
            status=status,
            start_date=start,
            end_date=end,
            revision=0,
        )
        db.add(row)
    else:
        row.status = status
    db.commit()
    db.refresh(row)
    return row


class TestPeriodClosingAPI:
    def test_create_close_guard_and_export(
        self, client: TestClient, pc_headers, pc_admin, db_session: Session
    ):
        tid = pc_admin.tenant_id
        if not tid:
            pytest.skip("需要租户用户")
        period = "2026-06"
        suffix = uuid4().hex[:6]

        # 创建期间
        res = client.post(
            f"{ROOT}/periods",
            json={"period": period},
            headers=pc_headers,
        )
        assert res.status_code == 200, res.text
        assert res.json()["period"] == period
        assert res.json()["status"] == "OPEN"

        # 写入成本，便于凭证生成
        project = Project(
            tenant_id=tid,
            project_name="关账API项目",
            project_code=f"PJAPI{suffix}",
            stage="S3",
            actual_cost=0,
            created_by=pc_admin.id,
        )
        db_session.add(project)
        db_session.flush()
        cost = ProjectCost(
            project_id=project.id,
            tenant_id=tid,
            amount=Decimal("500.00"),
            cost_date=date(2026, 6, 8),
            cost_category="MATERIAL",
            cost_type="MATERIAL",
        )
        db_session.add(cost)
        db_session.commit()

        # 自检
        res = client.post(f"{ROOT}/periods/{period}/checklist", headers=pc_headers)
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["period"] == period
        assert "blocker_count" in body

        # 关账
        res = client.post(
            f"{ROOT}/periods/{period}/close",
            json={"force": True, "force_note": "测试特批", "request_id": f"close-{suffix}"},
            headers=pc_headers,
        )
        assert res.status_code == 200, res.text
        assert res.json()["status"] == "CLOSED"

        # 硬拦截倒签
        res = client.post(
            f"{ROOT}/guard/check",
            json={"business_date": "2026-06-08", "action": "backdate"},
            headers=pc_headers,
        )
        assert res.status_code == 200, res.text
        assert res.json()["allowed"] is False

        # 反关账需要另一审批人
        approver = User(
            username=f"pc_api_appr_{suffix}",
            password_hash="x",
            is_active=True,
            tenant_id=tid,
            real_name="API审批",
        )
        db_session.add(approver)
        db_session.commit()
        db_session.refresh(approver)

        res = client.post(
            f"{ROOT}/periods/{period}/reopen",
            json={
                "reason": "补记跨期材料",
                "approver_id": approver.id,
                "request_id": f"reopen-{suffix}",
            },
            headers=pc_headers,
        )
        assert res.status_code == 200, res.text
        assert res.json()["status"] == "REOPENED"
        assert res.json()["reopen_reason"] == "补记跨期材料"

        # 审计日志
        res = client.get(f"{ROOT}/periods/{period}/audit-logs", headers=pc_headers)
        assert res.status_code == 200, res.text
        actions = {i["action"] for i in res.json()["items"]}
        assert "CLOSE" in actions or "FORCE_CLOSE" in actions
        assert "REOPEN" in actions

        # 再关账后生成凭证与导出
        res = client.post(
            f"{ROOT}/periods/{period}/close",
            json={"force": True, "force_note": "再次关账", "request_id": f"close2-{suffix}"},
            headers=pc_headers,
        )
        assert res.status_code == 200, res.text

        res = client.post(
            f"{ROOT}/periods/{period}/vouchers/generate", headers=pc_headers
        )
        assert res.status_code == 200, res.text
        preview = res.json()
        assert preview["balanced"] is True

        res = client.get(
            f"{ROOT}/periods/{period}/vouchers/export?format=kingdee",
            headers=pc_headers,
        )
        assert res.status_code == 200, res.text
        assert "text/csv" in res.headers.get("content-type", "")

        res = client.get(
            f"{ROOT}/periods/{period}/audit-workbook", headers=pc_headers
        )
        assert res.status_code == 200, res.text

    def test_tenant_isolation_on_get(
        self, client: TestClient, pc_headers, pc_admin, db_session: Session
    ):
        tid = pc_admin.tenant_id
        if not tid:
            pytest.skip("需要租户用户")
        period = "2025-01"
        _seed_period(db_session, tid, period, "OPEN")
        res = client.get(f"{ROOT}/periods/{period}", headers=pc_headers)
        assert res.status_code == 200
        assert res.json()["tenant_id"] == tid
