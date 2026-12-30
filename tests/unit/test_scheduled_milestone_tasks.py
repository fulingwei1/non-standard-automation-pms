# -*- coding: utf-8 -*-
"""
单元测试 - 定时任务：里程碑相关 (milestone_tasks.py)
L2组覆盖率提升
"""
import sys
from contextlib import contextmanager
from datetime import date, timedelta
from unittest.mock import MagicMock, patch

sys.modules.setdefault("redis", MagicMock())
sys.modules.setdefault("redis.exceptions", MagicMock())

import pytest


def make_mock_db_ctx(return_data=None):
    mock_db = MagicMock()
    mock_db.query.return_value.filter.return_value.all.return_value = return_data or []
    mock_db.query.return_value.all.return_value = return_data or []
    mock_db.query.return_value.filter.return_value.first.return_value = (
        return_data[0] if return_data else None
    )

    @contextmanager
    def ctx():
        yield mock_db

    return ctx, mock_db


# ================================================================
#  check_milestone_alerts
# ================================================================


class TestCheckMilestoneAlerts:

    @patch("app.utils.scheduled_tasks.milestone_tasks.get_db_session")
    def test_zero_alerts(self, mock_get_db):
        """MilestoneAlertService 返回 0 预警"""
        ctx, mock_db = make_mock_db_ctx()
        mock_get_db.side_effect = ctx

        with patch("app.services.alert.milestone_alert_service.MilestoneAlertService") as MockSvc:
            instance = MagicMock()
            instance.check_milestone_alerts.return_value = 0
            MockSvc.return_value = instance

            from app.utils.scheduled_tasks.milestone_tasks import check_milestone_alerts

            result = check_milestone_alerts()

        assert result["alert_count"] == 0
        assert "timestamp" in result

    @patch("app.utils.scheduled_tasks.milestone_tasks.get_db_session")
    def test_with_alerts(self, mock_get_db):
        """MilestoneAlertService 返回有预警"""
        ctx, mock_db = make_mock_db_ctx()
        mock_get_db.side_effect = ctx

        with patch("app.services.alert.milestone_alert_service.MilestoneAlertService") as MockSvc:
            instance = MagicMock()
            instance.check_milestone_alerts.return_value = 5
            MockSvc.return_value = instance

            from app.utils.scheduled_tasks.milestone_tasks import check_milestone_alerts

            result = check_milestone_alerts()

        assert result["alert_count"] == 5

    @patch("app.utils.scheduled_tasks.milestone_tasks.get_db_session")
    def test_exception_returns_error(self, mock_get_db):
        """异常 → 返回 error 字段"""
        ctx, mock_db = make_mock_db_ctx()
        mock_get_db.side_effect = ctx

        with patch(
            "app.services.alert.milestone_alert_service.MilestoneAlertService",
            side_effect=Exception("milestone error"),
        ):
            from app.utils.scheduled_tasks.milestone_tasks import check_milestone_alerts

            result = check_milestone_alerts()

        assert "error" in result


# ================================================================
#  check_milestone_status_and_adjust_payments
# ================================================================


class TestCheckMilestoneStatusAndAdjustPayments:

    @patch("app.utils.scheduled_tasks.milestone_tasks.get_db_session")
    def test_nothing_to_adjust(self, mock_get_db):
        """无需调整 → checked=0, adjusted=0"""
        ctx, mock_db = make_mock_db_ctx()
        mock_get_db.side_effect = ctx

        with patch("app.services.payment_adjustment_service.PaymentAdjustmentService") as MockSvc:
            instance = MagicMock()
            instance.check_and_adjust_all.return_value = {"checked": 0, "adjusted": 0}
            MockSvc.return_value = instance

            from app.utils.scheduled_tasks.milestone_tasks import (
                check_milestone_status_and_adjust_payments,
            )

            result = check_milestone_status_and_adjust_payments()

        assert result.get("checked") == 0
        assert result.get("adjusted") == 0

    @patch("app.utils.scheduled_tasks.milestone_tasks.get_db_session")
    def test_with_adjustments(self, mock_get_db):
        """有收款计划需要调整"""
        ctx, mock_db = make_mock_db_ctx()
        mock_get_db.side_effect = ctx

        with patch("app.services.payment_adjustment_service.PaymentAdjustmentService") as MockSvc:
            instance = MagicMock()
            instance.check_and_adjust_all.return_value = {"checked": 5, "adjusted": 2}
            MockSvc.return_value = instance

            from app.utils.scheduled_tasks.milestone_tasks import (
                check_milestone_status_and_adjust_payments,
            )

            result = check_milestone_status_and_adjust_payments()

        assert result["adjusted"] == 2

    @patch("app.utils.scheduled_tasks.milestone_tasks.get_db_session")
    def test_exception_returns_error(self, mock_get_db):
        """异常 → 返回 error"""
        ctx, mock_db = make_mock_db_ctx()
        mock_get_db.side_effect = ctx

        with patch(
            "app.services.payment_adjustment_service.PaymentAdjustmentService",
            side_effect=Exception("adjustment error"),
        ):
            from app.utils.scheduled_tasks.milestone_tasks import (
                check_milestone_status_and_adjust_payments,
            )

            result = check_milestone_status_and_adjust_payments()

        assert "error" in result


# ================================================================
#  check_milestone_risk_alerts
# ================================================================


def _make_risk_milestone(**kwargs):
    today = date.today()
    milestone = MagicMock()
    milestone.id = kwargs.get("id", 10)
    milestone.project_id = kwargs.get("project_id", 2)
    milestone.planned_date = kwargs.get("planned_date", today + timedelta(days=5))
    milestone.status = kwargs.get("status", "PENDING")
    milestone.stage_code = kwargs.get("stage_code", None)
    milestone.is_key = kwargs.get("is_key", False)
    milestone.milestone_code = kwargs.get("milestone_code", "MS-001")
    milestone.milestone_name = kwargs.get("milestone_name", "风险里程碑")
    milestone.owner_id = kwargs.get("owner_id", None)
    return milestone


def _bind_risk_db(mock_db, milestones, earlier_overdue=0, existing_alert=None):
    """对齐现行风险预警：规则、窗口内里程碑、前置逾期计数、去重。"""
    rule = MagicMock()
    rule.id = 1

    def query_side_effect(*entities):
        q = MagicMock()
        q.filter.return_value = q
        q.order_by.return_value = q
        entity = entities[0] if entities else None
        text = f"{getattr(entity, '__name__', '')} {entity}"
        if "AlertRule" in text:
            q.first.return_value = rule
        elif "count" in text.lower():
            q.scalar.return_value = earlier_overdue
        elif "AlertRecord" in text:
            q.first.return_value = existing_alert
        elif "ProjectMilestone" in text:
            q.all.return_value = milestones
            q.first.return_value = milestones[0] if milestones else None
        else:
            q.first.return_value = None
            q.all.return_value = []
            q.scalar.return_value = 0
        return q

    mock_db.query.side_effect = query_side_effect


class TestCheckMilestoneRiskAlerts:

    @patch("app.utils.scheduled_tasks.milestone_tasks.get_db_session")
    def test_no_active_projects(self, mock_get_db):
        """窗口内无待评估里程碑 → risk_alerts=0"""
        ctx, mock_db = make_mock_db_ctx()
        _bind_risk_db(mock_db, milestones=[])
        mock_get_db.side_effect = ctx

        from app.utils.scheduled_tasks.milestone_tasks import check_milestone_risk_alerts

        result = check_milestone_risk_alerts()

        assert result["risk_alerts"] == 0
        assert "timestamp" in result

    @patch("app.utils.scheduled_tasks.milestone_tasks.get_db_session")
    def test_project_no_milestones(self, mock_get_db):
        """项目无里程碑 → 不生成预警"""
        ctx, mock_db = make_mock_db_ctx()
        _bind_risk_db(mock_db, milestones=[])
        mock_get_db.side_effect = ctx

        from app.utils.scheduled_tasks.milestone_tasks import check_milestone_risk_alerts

        result = check_milestone_risk_alerts()

        assert result["risk_alerts"] == 0

    @patch("app.utils.scheduled_tasks.milestone_tasks.get_db_session")
    def test_project_high_overdue_ratio_creates_alert(self, mock_get_db):
        """前置逾期 + 临期未启动 → 风险评分≥60% 生成预警"""
        ctx, mock_db = make_mock_db_ctx()
        mock_get_db.side_effect = ctx

        milestone = _make_risk_milestone(status="PENDING")
        _bind_risk_db(mock_db, milestones=[milestone], earlier_overdue=2)

        from app.utils.scheduled_tasks.milestone_tasks import check_milestone_risk_alerts

        result = check_milestone_risk_alerts()

        assert mock_db.add.called
        assert result["risk_alerts"] >= 1

    @patch("app.utils.scheduled_tasks.milestone_tasks.get_db_session")
    def test_project_low_overdue_ratio_no_alert(self, mock_get_db):
        """进行中且无前置逾期 → 不生成预警"""
        ctx, mock_db = make_mock_db_ctx()
        mock_get_db.side_effect = ctx

        milestone = _make_risk_milestone(
            status="IN_PROGRESS",
            planned_date=date.today() + timedelta(days=10),
        )
        _bind_risk_db(mock_db, milestones=[milestone], earlier_overdue=0)

        from app.utils.scheduled_tasks.milestone_tasks import check_milestone_risk_alerts

        result = check_milestone_risk_alerts()

        assert result["risk_alerts"] == 0

    @patch("app.utils.scheduled_tasks.milestone_tasks.get_db_session")
    def test_existing_alert_not_duplicated(self, mock_get_db):
        """已有 PENDING 预警 → 不重复创建"""
        ctx, mock_db = make_mock_db_ctx()
        mock_get_db.side_effect = ctx

        milestone = _make_risk_milestone(status="PENDING")
        _bind_risk_db(
            mock_db,
            milestones=[milestone],
            earlier_overdue=2,
            existing_alert=MagicMock(),
        )

        from app.utils.scheduled_tasks.milestone_tasks import check_milestone_risk_alerts

        result = check_milestone_risk_alerts()

        assert result["risk_alerts"] == 0

    @patch("app.utils.scheduled_tasks.milestone_tasks.get_db_session")
    def test_exception_returns_error(self, mock_get_db):
        """异常 → 返回 error"""

        @contextmanager
        def bad_ctx():
            raise Exception("milestone risk error")
            yield  # noqa

        mock_get_db.side_effect = bad_ctx

        from app.utils.scheduled_tasks.milestone_tasks import check_milestone_risk_alerts

        result = check_milestone_risk_alerts()

        assert "error" in result
