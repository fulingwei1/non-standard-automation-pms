# -*- coding: utf-8 -*-
"""
生产排程 API 端点单元测试
Covers: app/api/v1/endpoints/production/schedule.py

端点现在是同步薄封装：解析入参 -> 调 ProductionScheduleService -> 用响应 schema 包一层，
并把服务抛出的 ValueError / RuntimeError / 其他异常映射成 400 / 404 / 500。
因此这里 patch 掉服务类，只验证端点这一层的契约：委托参数、响应模型、异常映射。
"""

from datetime import datetime
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException

from app.api.v1.endpoints.production.schedule import (
    adjust_schedule,
    check_conflicts,
    compare_schedules,
    confirm_schedule,
    generate_schedule,
    get_gantt_data,
    get_schedule_history,
    preview_schedule,
    reset_schedule,
    urgent_insert,
)

SERVICE_PATH = "app.api.v1.endpoints.production.schedule.ProductionScheduleService"


@pytest.fixture
def mock_db():
    return MagicMock()


@pytest.fixture
def mock_user():
    user = MagicMock()
    user.id = 1
    user.username = "test_user"
    return user


@pytest.fixture
def mock_service():
    """patch 端点里引用的服务类，yield 出来的 mock 可直接配置返回值。"""
    with patch(SERVICE_PATH) as service_cls:
        service = MagicMock()
        service_cls.return_value = service
        yield service


# ==================== payload helpers ====================


def _schedule_payload(**overrides):
    """ScheduleResponse 的必填字段（Optional 但无默认值的也必须显式给）。"""
    payload = {
        "id": 1,
        "work_order_id": 1,
        "schedule_plan_id": 1,
        "scheduled_start_time": datetime(2025, 1, 1, 8, 0),
        "scheduled_end_time": datetime(2025, 1, 1, 16, 0),
        "duration_hours": 8.0,
        "status": "PENDING",
        "actual_start_time": None,
        "actual_end_time": None,
        "actual_duration_hours": None,
        "algorithm_version": None,
        "score": None,
        "constraints_met": None,
        "is_manually_adjusted": False,
        "adjustment_reason": None,
        "sequence_no": None,
        "created_at": datetime(2025, 1, 1, 0, 0),
        "updated_at": datetime(2025, 1, 1, 0, 0),
        "confirmed_at": None,
    }
    payload.update(overrides)
    return payload


def _conflict_payload(**overrides):
    payload = {
        "id": 1,
        "schedule_id": 1,
        "conflicting_schedule_id": 2,
        "conflict_type": "EQUIPMENT",
        "resource_type": "EQUIPMENT",
        "resource_id": 1,
        "conflict_description": "设备冲突",
        "severity": "HIGH",
        "conflict_start_time": datetime(2025, 1, 1, 8, 0),
        "conflict_end_time": datetime(2025, 1, 1, 10, 0),
        "overlap_duration_hours": 2.0,
        "resolution_suggestion": None,
        "status": "UNRESOLVED",
        "detected_at": datetime(2025, 1, 1, 0, 0),
    }
    payload.update(overrides)
    return payload


def _adjustment_payload(**overrides):
    payload = {
        "id": 1,
        "schedule_id": 1,
        "adjustment_type": "TIME_CHANGE",
        "trigger_source": "MANUAL",
        "before_data": None,
        "after_data": None,
        "changes_summary": "开始时间调整",
        "reason": "手动调整",
        "impact_analysis": None,
        "adjusted_at": datetime(2025, 1, 1, 0, 0),
    }
    payload.update(overrides)
    return payload


def _gantt_task_payload(**overrides):
    payload = {
        "id": 1,
        "name": "任务1",
        "work_order_no": "WO-001",
        "start": datetime(2025, 1, 1, 8, 0),
        "end": datetime(2025, 1, 1, 16, 0),
        "duration": 8.0,
        "progress": 0,
        "resource": None,
        "equipment": None,
        "worker": None,
        "status": "PENDING",
        "priority": "NORMAL",
        "color": None,
    }
    payload.update(overrides)
    return payload


def _generate_result(**overrides):
    result = {
        "plan_id": 1,
        "schedules": [_schedule_payload()],
        "total_count": 1,
        "success_count": 1,
        "failed_count": 0,
        "conflicts_count": 0,
        "score": 85.0,
        "metrics": {"completion_rate": 0.9},
        "warnings": [],
    }
    result.update(overrides)
    return result


# ==================== generate_schedule ====================


class TestGenerateSchedule:

    def test_generate_success(self, mock_db, mock_user, mock_service):
        """正常生成排程"""
        mock_request = MagicMock()
        mock_request.work_orders = [1, 2]
        mock_service.generate_and_evaluate_schedule.return_value = _generate_result()

        result = generate_schedule(
            request=mock_request, db=mock_db, current_user=mock_user
        )

        assert result.plan_id == 1
        assert result.total_count == 1
        assert len(result.schedules) == 1
        mock_service.generate_and_evaluate_schedule.assert_called_once_with(
            mock_request, mock_user.id
        )

    def test_generate_with_conflicts(self, mock_db, mock_user, mock_service):
        """生成排程含冲突时带出警告"""
        mock_request = MagicMock()
        mock_request.work_orders = [1]
        mock_service.generate_and_evaluate_schedule.return_value = _generate_result(
            plan_id=2,
            schedules=[],
            total_count=0,
            success_count=0,
            conflicts_count=1,
            score=65.0,
            warnings=["存在 1 个资源冲突"],
        )

        result = generate_schedule(
            request=mock_request, db=mock_db, current_user=mock_user
        )

        assert result.conflicts_count == 1
        assert len(result.warnings) > 0

    def test_generate_value_error_raises_400(self, mock_db, mock_user, mock_service):
        """service 抛出 ValueError 时应返回 400"""
        mock_request = MagicMock()
        mock_request.work_orders = []
        mock_service.generate_and_evaluate_schedule.side_effect = ValueError(
            "工单列表不能为空"
        )

        with pytest.raises(HTTPException) as exc:
            generate_schedule(request=mock_request, db=mock_db, current_user=mock_user)
        assert exc.value.status_code == 400

    def test_generate_unexpected_error_raises_500(self, mock_db, mock_user, mock_service):
        """意外错误应返回 500 并回滚"""
        mock_request = MagicMock()
        mock_request.work_orders = [1]
        mock_service.generate_and_evaluate_schedule.side_effect = RuntimeError("数据库错误")

        with pytest.raises(HTTPException) as exc:
            generate_schedule(request=mock_request, db=mock_db, current_user=mock_user)
        assert exc.value.status_code == 500
        mock_db.rollback.assert_called_once()


# ==================== preview_schedule ====================


class TestPreviewSchedule:

    def test_preview_plan_not_found(self, mock_db, mock_user, mock_service):
        """方案不存在时抛出 404"""
        mock_service.get_schedule_preview.side_effect = ValueError("排程方案不存在")

        with pytest.raises(HTTPException) as exc:
            preview_schedule(plan_id=999, db=mock_db, current_user=mock_user)
        assert exc.value.status_code == 404

    def test_preview_success(self, mock_db, mock_user, mock_service):
        """正常预览"""
        mock_service.get_schedule_preview.return_value = {
            "plan_id": 1,
            "schedules": [_schedule_payload()],
            "statistics": {"total_duration_hours": 8.0},
            "conflicts": [],
            "warnings": [],
            "is_optimizable": True,
            "optimization_suggestions": [],
        }

        result = preview_schedule(plan_id=1, db=mock_db, current_user=mock_user)

        assert result.plan_id == 1
        assert result.is_optimizable is True
        mock_service.get_schedule_preview.assert_called_once_with(1)

    def test_preview_unexpected_error_raises_500(self, mock_db, mock_user, mock_service):
        """意外错误应返回 500"""
        mock_service.get_schedule_preview.side_effect = RuntimeError("boom")

        with pytest.raises(HTTPException) as exc:
            preview_schedule(plan_id=1, db=mock_db, current_user=mock_user)
        assert exc.value.status_code == 500


# ==================== confirm_schedule ====================


class TestConfirmSchedule:

    def test_confirm_no_pending_raises_404(self, mock_db, mock_user, mock_service):
        """无待确认排程时抛出 404"""
        mock_service.confirm_schedule.side_effect = ValueError("没有待确认的排程")

        with pytest.raises(HTTPException) as exc:
            confirm_schedule(plan_id=1, db=mock_db, current_user=mock_user)
        assert exc.value.status_code == 404

    def test_confirm_with_high_conflicts_raises_400(self, mock_db, mock_user, mock_service):
        """高优先级冲突时抛出 400"""
        mock_service.confirm_schedule.side_effect = RuntimeError("存在高优先级冲突")

        with pytest.raises(HTTPException) as exc:
            confirm_schedule(plan_id=1, db=mock_db, current_user=mock_user)
        assert exc.value.status_code == 400

    def test_confirm_success(self, mock_db, mock_user, mock_service):
        """无冲突时成功确认"""
        mock_service.confirm_schedule.return_value = {
            "success": True,
            "confirmed_count": 1,
        }

        result = confirm_schedule(plan_id=1, db=mock_db, current_user=mock_user)

        assert result["success"] is True
        assert result["confirmed_count"] == 1
        mock_service.confirm_schedule.assert_called_once_with(1, mock_user.id)


# ==================== check_conflicts ====================


class TestCheckConflicts:

    def test_no_conflicts(self, mock_db, mock_user, mock_service):
        """无冲突"""
        mock_service.get_conflict_summary.return_value = {
            "has_conflicts": False,
            "total_conflicts": 0,
            "conflicts_by_type": {},
            "conflicts": [],
            "severity_summary": {},
        }

        result = check_conflicts(
            plan_id=1,
            schedule_id=None,
            status=None,
            db=mock_db,
            current_user=mock_user,
        )

        assert result.has_conflicts is False
        assert result.total_conflicts == 0
        mock_service.get_conflict_summary.assert_called_once_with(1, None, None)

    def test_with_conflicts(self, mock_db, mock_user, mock_service):
        """有冲突时正确统计"""
        mock_service.get_conflict_summary.return_value = {
            "has_conflicts": True,
            "total_conflicts": 1,
            "conflicts_by_type": {"EQUIPMENT": 1},
            "conflicts": [_conflict_payload()],
            "severity_summary": {"HIGH": 1},
        }

        result = check_conflicts(
            plan_id=None,
            schedule_id=1,
            status=None,
            db=mock_db,
            current_user=mock_user,
        )

        assert result.has_conflicts is True
        assert result.total_conflicts == 1
        assert result.conflicts[0].conflict_type == "EQUIPMENT"

    def test_filter_by_status(self, mock_db, mock_user, mock_service):
        """按状态筛选冲突"""
        mock_service.get_conflict_summary.return_value = {
            "has_conflicts": False,
            "total_conflicts": 0,
            "conflicts_by_type": {},
            "conflicts": [],
            "severity_summary": {},
        }

        result = check_conflicts(
            plan_id=None,
            schedule_id=None,
            status="UNRESOLVED",
            db=mock_db,
            current_user=mock_user,
        )

        assert result is not None
        mock_service.get_conflict_summary.assert_called_once_with(None, None, "UNRESOLVED")

    def test_conflicts_unexpected_error_raises_500(self, mock_db, mock_user, mock_service):
        """冲突检测异常应返回 500"""
        mock_service.get_conflict_summary.side_effect = RuntimeError("boom")

        with pytest.raises(HTTPException) as exc:
            check_conflicts(
                plan_id=1,
                schedule_id=None,
                status=None,
                db=mock_db,
                current_user=mock_user,
            )
        assert exc.value.status_code == 500


# ==================== adjust_schedule ====================


class TestAdjustSchedule:

    def test_schedule_not_found_raises_404(self, mock_db, mock_user, mock_service):
        """排程不存在时抛出 404"""
        mock_service.adjust_schedule.side_effect = ValueError("排程不存在")

        mock_request = MagicMock()
        mock_request.schedule_id = 999

        with pytest.raises(HTTPException) as exc:
            adjust_schedule(request=mock_request, db=mock_db, current_user=mock_user)
        assert exc.value.status_code == 404

    def test_adjust_start_time(self, mock_db, mock_user, mock_service):
        """调整开始时间"""
        mock_service.adjust_schedule.return_value = {
            "success": True,
            "changes": ["开始时间: 2025-01-01 08:00 -> 2025-01-02 09:00"],
        }

        mock_request = MagicMock()
        mock_request.schedule_id = 1
        mock_request.adjustment_type = "TIME_CHANGE"

        result = adjust_schedule(
            request=mock_request, db=mock_db, current_user=mock_user
        )

        assert result["success"] is True
        assert "开始时间" in result["changes"][0]
        mock_service.adjust_schedule.assert_called_once_with(mock_request, mock_user.id)

    def test_adjust_equipment(self, mock_db, mock_user, mock_service):
        """调整设备"""
        mock_service.adjust_schedule.return_value = {
            "success": True,
            "changes": ["设备: 1 -> 5"],
        }

        mock_request = MagicMock()
        mock_request.schedule_id = 1
        mock_request.adjustment_type = "RESOURCE_CHANGE"

        result = adjust_schedule(
            request=mock_request, db=mock_db, current_user=mock_user
        )

        assert result["success"] is True
        assert "设备" in result["changes"][0]

    def test_adjust_with_auto_resolve(self, mock_db, mock_user, mock_service):
        """调整时自动解决冲突"""
        mock_service.adjust_schedule.return_value = {
            "success": True,
            "changes": ["开始时间调整"],
            "resolved_conflicts": 2,
        }

        mock_request = MagicMock()
        mock_request.schedule_id = 1
        mock_request.auto_resolve_conflicts = True

        result = adjust_schedule(
            request=mock_request, db=mock_db, current_user=mock_user
        )

        assert result["success"] is True
        assert result["resolved_conflicts"] == 2


# ==================== urgent_insert ====================


class TestUrgentInsert:

    def test_urgent_insert_success(self, mock_db, mock_user, mock_service):
        """紧急插单成功"""
        mock_service.execute_urgent_insert_with_logging.return_value = {
            "success": True,
            "schedule": _schedule_payload(),
            "adjusted_schedules": [],
            "conflicts": [],
            "message": "插单成功",
        }

        mock_request = MagicMock()
        mock_request.work_order_id = 1
        mock_request.insert_time = datetime(2025, 1, 2, 8, 0)
        mock_request.max_delay_hours = 4
        mock_request.auto_adjust = True

        result = urgent_insert(
            request=mock_request, db=mock_db, current_user=mock_user
        )

        assert result.success is True
        assert result.message == "插单成功"
        mock_service.execute_urgent_insert_with_logging.assert_called_once_with(
            work_order_id=1,
            insert_time=datetime(2025, 1, 2, 8, 0),
            max_delay_hours=4,
            auto_adjust=True,
            user_id=mock_user.id,
        )

    def test_urgent_insert_value_error_raises_400(self, mock_db, mock_user, mock_service):
        """插单参数非法时返回 400"""
        mock_service.execute_urgent_insert_with_logging.side_effect = ValueError(
            "工单不存在"
        )

        mock_request = MagicMock()

        with pytest.raises(HTTPException) as exc:
            urgent_insert(request=mock_request, db=mock_db, current_user=mock_user)
        assert exc.value.status_code == 400


# ==================== reset_schedule ====================


class TestResetSchedule:

    def test_reset_success(self, mock_db, mock_user, mock_service):
        """成功重置排程"""
        mock_service.reset_schedule_plan.return_value = {"success": True, "plan_id": 1}

        result = reset_schedule(plan_id=1, db=mock_db, current_user=mock_user)

        assert result["success"] is True
        assert result["plan_id"] == 1
        mock_service.reset_schedule_plan.assert_called_once_with(1)

    def test_reset_unexpected_error_raises_500(self, mock_db, mock_user, mock_service):
        """重置异常应返回 500 并回滚"""
        mock_service.reset_schedule_plan.side_effect = RuntimeError("boom")

        with pytest.raises(HTTPException) as exc:
            reset_schedule(plan_id=1, db=mock_db, current_user=mock_user)
        assert exc.value.status_code == 500
        mock_db.rollback.assert_called_once()


# ==================== get_schedule_history ====================


class TestGetScheduleHistory:

    def test_history_empty(self, mock_db, mock_user, mock_service):
        """无历史记录"""
        mock_service.get_schedule_history.return_value = {
            "schedules": [],
            "adjustments": [],
            "total_count": 0,
            "page": 1,
            "page_size": 20,
        }

        result = get_schedule_history(
            schedule_id=None,
            plan_id=None,
            page=1,
            page_size=20,
            db=mock_db,
            current_user=mock_user,
        )

        assert result.total_count == 0
        assert result.schedules == []
        mock_service.get_schedule_history.assert_called_once_with(None, None, 1, 20)

    def test_history_with_data(self, mock_db, mock_user, mock_service):
        """有调整历史"""
        mock_service.get_schedule_history.return_value = {
            "schedules": [_schedule_payload()],
            "adjustments": [_adjustment_payload()],
            "total_count": 1,
            "page": 1,
            "page_size": 20,
        }

        result = get_schedule_history(
            schedule_id=1,
            plan_id=None,
            page=1,
            page_size=20,
            db=mock_db,
            current_user=mock_user,
        )

        assert result.total_count == 1
        assert len(result.schedules) == 1
        assert len(result.adjustments) == 1

    def test_history_unexpected_error_raises_500(self, mock_db, mock_user, mock_service):
        """历史查询异常应返回 500"""
        mock_service.get_schedule_history.side_effect = RuntimeError("boom")

        with pytest.raises(HTTPException) as exc:
            get_schedule_history(
                schedule_id=None,
                plan_id=None,
                page=1,
                page_size=20,
                db=mock_db,
                current_user=mock_user,
            )
        assert exc.value.status_code == 500


# ==================== compare_schedules ====================


class TestCompareSchedules:

    def test_compare_two_plans(self, mock_db, mock_user, mock_service):
        """对比两个方案"""
        mock_service.compare_schedule_plans.return_value = {
            "comparison_time": datetime(2025, 1, 1, 0, 0),
            "plans_compared": 2,
            "results": [
                {
                    "plan_id": 1,
                    "plan_name": "方案1",
                    "metrics": {"completion_rate": 0.9},
                    "rank": 1,
                    "recommendation": None,
                },
                {
                    "plan_id": 2,
                    "plan_name": "方案2",
                    "metrics": {"completion_rate": 0.8},
                    "rank": 2,
                    "recommendation": None,
                },
            ],
            "best_plan_id": 1,
            "comparison_summary": {},
        }

        result = compare_schedules(plan_ids="1,2", db=mock_db, current_user=mock_user)

        assert result.plans_compared == 2
        assert result.best_plan_id == 1
        mock_service.compare_schedule_plans.assert_called_once_with([1, 2])

    def test_compare_invalid_plan_ids_raises_400(self, mock_db, mock_user, mock_service):
        """方案 ID 不是数字时返回 400"""
        with pytest.raises(HTTPException) as exc:
            compare_schedules(plan_ids="abc", db=mock_db, current_user=mock_user)
        assert exc.value.status_code == 400

    def test_compare_too_few_plans_raises_400(self, mock_db, mock_user, mock_service):
        """少于2个方案时服务抛 ValueError，端点映射为 400"""
        mock_service.compare_schedule_plans.side_effect = ValueError(
            "至少需要2个方案进行对比"
        )

        with pytest.raises(HTTPException) as exc:
            compare_schedules(plan_ids="1", db=mock_db, current_user=mock_user)
        assert exc.value.status_code == 400


# ==================== get_gantt_data ====================


class TestGetGanttData:

    def test_gantt_plan_not_found_raises_404(self, mock_db, mock_user, mock_service):
        """甘特图方案不存在时抛出 404"""
        mock_service.generate_gantt_data.side_effect = ValueError("排程方案不存在")

        with pytest.raises(HTTPException) as exc:
            get_gantt_data(plan_id=999, db=mock_db, current_user=mock_user)
        assert exc.value.status_code == 404

    def test_gantt_success(self, mock_db, mock_user, mock_service):
        """正常获取甘特图数据"""
        mock_service.generate_gantt_data.return_value = {
            "tasks": [_gantt_task_payload()],
            "total_tasks": 1,
            "start_date": datetime(2025, 1, 1, 8, 0),
            "end_date": datetime(2025, 1, 1, 16, 0),
            "resources": [],
            "milestones": [],
        }

        result = get_gantt_data(plan_id=1, db=mock_db, current_user=mock_user)

        assert result.total_tasks == 1
        assert len(result.tasks) == 1
        mock_service.generate_gantt_data.assert_called_once_with(1)

    def test_gantt_schedule_without_work_order(self, mock_db, mock_user, mock_service):
        """排程对应的工单不存在时跳过该排程"""
        mock_service.generate_gantt_data.return_value = {
            "tasks": [],
            "total_tasks": 0,
            "start_date": datetime(2025, 1, 1, 8, 0),
            "end_date": datetime(2025, 1, 1, 16, 0),
            "resources": [],
            "milestones": [],
        }

        result = get_gantt_data(plan_id=1, db=mock_db, current_user=mock_user)

        assert result.total_tasks == 0
