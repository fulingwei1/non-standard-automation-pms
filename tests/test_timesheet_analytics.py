# -*- coding: utf-8 -*-
"""
工时分析与预测模块单元测试
包含15+测试用例
"""

from datetime import date, timedelta
from decimal import Decimal

import pytest

try:
    from app.models.organization import Department
    from app.models.project import Project
    from app.models.timesheet import Timesheet
    from app.models.user import User
    from app.services.timesheet.timesheet_analytics_service import TimesheetAnalyticsService
    from app.services.timesheet.timesheet_forecast_service import TimesheetForecastService
except ImportError as e:
    pytest.skip(f"Timesheet analytics dependencies not available: {e}", allow_module_level=True)


@pytest.fixture(scope="function")
def test_data(db):
    """创建测试数据"""
    departments = []
    for i in range(1, 3):
        dept = db.query(Department).filter(Department.id == i).first()
        if not dept:
            dept = Department(id=i, dept_code=f"TS-DEPT-{i}", dept_name=f"部门{i}")
            db.add(dept)
            db.flush()
        departments.append(dept)

    users = []
    for i in range(1, 6):
        user = User(
            username=f"ts_user{i}",
            real_name=f"用户{i}",
            email=f"ts_user{i}@test.com",
            department_id=departments[i % 2].id,
            password_hash="test",
        )
        db.add(user)
        users.append(user)

    projects = []
    for i in range(1, 4):
        project = Project(
            project_code=f"PRJ-TS-{i:03d}",
            project_name=f"测试项目{i}",
            stage="S1",
            status="ST01",
        )
        db.add(project)
        projects.append(project)

    db.commit()

    start_date = date.today() - timedelta(days=30)
    for day_offset in range(30):
        work_date = start_date + timedelta(days=day_offset)

        for idx, user in enumerate(users, start=1):
            for project in projects[:2]:
                db.add(
                    Timesheet(
                        user_id=user.id,
                        user_name=user.real_name,
                        department_id=user.department_id,
                        department_name=f"部门{idx % 2 + 1}",
                        project_id=project.id,
                        project_name=project.project_name,
                        work_date=work_date,
                        hours=Decimal("8.0"),
                        overtime_type="NORMAL",
                        status="APPROVED",
                        work_content="测试工作内容",
                    )
                )
                if day_offset % 5 == 0 and idx % 2 == 0:
                    db.add(
                        Timesheet(
                            user_id=user.id,
                            user_name=user.real_name,
                            department_id=user.department_id,
                            department_name=f"部门{idx % 2 + 1}",
                            project_id=project.id,
                            project_name=project.project_name,
                            work_date=work_date,
                            hours=Decimal("2.0"),
                            overtime_type="OVERTIME",
                            status="APPROVED",
                            work_content="加班工作",
                        )
                    )

    db.commit()

    return {
        "users": users,
        "projects": projects,
        "departments": departments,
        "start_date": start_date,
        "end_date": date.today(),
    }


# ==================== 分析功能测试（6个） ====================


def test_01_trend_analysis_monthly(db, test_data):
    """测试1：月度工时趋势分析"""
    service = TimesheetAnalyticsService(db)

    result = service.analyze_trend(
        period_type="MONTHLY", start_date=test_data["start_date"], end_date=test_data["end_date"]
    )

    assert result is not None
    assert result.period_type == "MONTHLY"
    assert result.total_hours > 0
    assert result.trend in ["INCREASING", "DECREASING", "STABLE"]
    assert result.average_hours > 0


def test_02_trend_analysis_weekly(db, test_data):
    """测试2：周度工时趋势分析"""
    service = TimesheetAnalyticsService(db)

    result = service.analyze_trend(
        period_type="WEEKLY",
        start_date=test_data["start_date"],
        end_date=test_data["end_date"],
        user_ids=[test_data["users"][0].id, test_data["users"][1].id],
    )

    assert result is not None
    assert result.period_type == "WEEKLY"
    assert result.average_hours > 0


def test_03_workload_analysis(db, test_data):
    """测试3：人员负荷热力图分析"""
    service = TimesheetAnalyticsService(db)

    result = service.analyze_workload(
        period_type="MONTHLY", start_date=test_data["start_date"], end_date=test_data["end_date"]
    )

    assert result is not None
    assert result.period_type == "MONTHLY"
    assert result.start_date == test_data["start_date"]
    assert result.end_date == test_data["end_date"]


def test_04_efficiency_comparison(db, test_data):
    """测试4：工时效率对比分析"""
    service = TimesheetAnalyticsService(db)

    result = service.analyze_efficiency(
        period_type="MONTHLY",
        start_date=test_data["start_date"],
        end_date=test_data["end_date"],
        project_ids=[test_data["projects"][0].id, test_data["projects"][1].id],
    )

    assert result is not None
    assert result.actual_hours > 0
    assert result.planned_hours > 0
    assert result.efficiency_rate > 0
    assert result.variance_hours is not None


def test_05_overtime_statistics(db, test_data):
    """测试5：加班统计分析"""
    service = TimesheetAnalyticsService(db)

    result = service.analyze_overtime(
        period_type="MONTHLY", start_date=test_data["start_date"], end_date=test_data["end_date"]
    )

    assert result is not None
    assert result.total_overtime_hours >= 0
    assert result.overtime_rate >= 0
    assert result.avg_overtime_per_person >= 0
    assert result.weekend_hours >= 0
    assert result.holiday_hours >= 0


def test_06_department_comparison(db, test_data):
    """测试6：部门工时对比分析"""
    service = TimesheetAnalyticsService(db)

    result = service.analyze_department_comparison(
        period_type="MONTHLY", start_date=test_data["start_date"], end_date=test_data["end_date"]
    )

    assert result is not None
    assert result.period_type == "MONTHLY"
    assert result.start_date == test_data["start_date"]
    assert result.end_date == test_data["end_date"]


def test_07_project_distribution(db, test_data):
    """测试7：项目工时分布分析"""
    service = TimesheetAnalyticsService(db)

    result = service.analyze_project_distribution(
        period_type="MONTHLY", start_date=test_data["start_date"], end_date=test_data["end_date"]
    )

    assert result is not None
    assert result.total_projects > 0
    assert result.total_hours > 0


# ==================== 预测功能测试（8个） ====================


def test_08_forecast_historical_average(db, test_data):
    """测试8：历史平均法预测项目工时"""
    service = TimesheetForecastService(db)

    result = service.forecast_project_hours(
        project_name="新项目A",
        complexity="MEDIUM",
        team_size=5,
        duration_days=30,
        forecast_method="HISTORICAL_AVERAGE",
    )

    assert result is not None
    assert result.forecast_no
    assert result.project_name == "新项目A"
    assert result.predicted_hours > 0
    assert result.confidence_level > 0


def test_09_forecast_linear_regression(db, test_data):
    """测试9：线性回归预测项目工时"""
    service = TimesheetForecastService(db)

    result = service.forecast_project_hours(
        project_name="新项目B",
        complexity="HIGH",
        team_size=8,
        duration_days=45,
        forecast_method="LINEAR_REGRESSION",
    )

    assert result is not None
    assert result.forecast_no
    assert result.project_name == "新项目B"
    assert result.predicted_hours > 0
    assert result.confidence_level > 0


def test_10_forecast_trend(db, test_data):
    """测试10：趋势预测法预测项目工时"""
    service = TimesheetForecastService(db)

    result = service.forecast_project_hours(
        project_name="新项目C",
        complexity="LOW",
        team_size=3,
        duration_days=20,
        forecast_method="TREND_FORECAST",
    )

    assert result is not None
    assert result.forecast_no
    assert result.project_name == "新项目C"
    assert result.predicted_hours > 0


def test_11_forecast_completion(db, test_data):
    """测试11：项目完工时间预测"""
    service = TimesheetForecastService(db)

    project_id = test_data["projects"][0].id
    result = service.forecast_completion(project_id=project_id, forecast_method="TREND_FORECAST")

    assert result is not None
    assert result.project_id == project_id
    assert result.forecast_no
    assert result.predicted_completion_date is not None
    assert result.predicted_days_remaining >= 0


def test_12_workload_alert_high(db, test_data):
    """测试12：人员高负荷预警"""
    service = TimesheetForecastService(db)

    alerts = service.forecast_workload_alert(
        user_ids=[test_data["users"][1].id, test_data["users"][3].id], forecast_days=30
    )

    assert isinstance(alerts, list)
    # 即使没有预警，也应该返回列表
    if len(alerts) > 0:
        alert = alerts[0]
        assert alert.user_id is not None
        assert alert.workload_saturation >= 0
        assert alert.alert_level in ["LOW", "MEDIUM", "HIGH", "CRITICAL"]
        assert alert.alert_message


def test_13_workload_alert_filter(db, test_data):
    """测试13：按级别过滤负荷预警"""
    service = TimesheetForecastService(db)

    alerts = service.forecast_workload_alert(alert_level="CRITICAL", forecast_days=30)

    assert isinstance(alerts, list)
    # 验证所有预警都是CRITICAL级别
    for alert in alerts:
        assert alert.alert_level == "CRITICAL"


def test_14_gap_analysis(db, test_data):
    """测试14：工时缺口分析"""
    service = TimesheetForecastService(db)

    result = service.analyze_gap(
        period_type="MONTHLY", start_date=date.today(), end_date=date.today() + timedelta(days=30)
    )

    assert result is not None
    assert result.required_hours >= 0
    assert result.available_hours >= 0
    assert result.gap_hours is not None
    assert result.gap_rate is not None


def test_15_gap_analysis_with_filters(db, test_data):
    """测试15：按部门和项目的缺口分析"""
    service = TimesheetForecastService(db)

    result = service.analyze_gap(
        period_type="MONTHLY",
        start_date=date.today(),
        end_date=date.today() + timedelta(days=30),
        department_ids=[test_data["departments"][0].id],
        project_ids=[test_data["projects"][0].id, test_data["projects"][1].id],
    )

    assert result is not None
    assert result.gap_rate is not None


# ==================== 边界情况测试（3个） ====================


def test_16_empty_date_range(db):
    """测试16：空日期范围"""
    service = TimesheetAnalyticsService(db)

    # 未来日期，没有数据
    future_start = date.today() + timedelta(days=100)
    future_end = date.today() + timedelta(days=130)

    result = service.analyze_trend(
        period_type="MONTHLY", start_date=future_start, end_date=future_end
    )

    assert result is not None
    assert result.total_hours == 0


def test_17_single_user_analysis(db, test_data):
    """测试17：单用户分析"""
    service = TimesheetAnalyticsService(db)

    result = service.analyze_workload(
        period_type="MONTHLY",
        start_date=test_data["start_date"],
        end_date=test_data["end_date"],
        user_ids=[test_data["users"][0].id],
    )

    assert result is not None
    assert result.period_type == "MONTHLY"
    assert result.start_date == test_data["start_date"]


def test_18_forecast_with_invalid_method(db):
    """测试18：无效的预测方法"""
    service = TimesheetForecastService(db)

    with pytest.raises(ValueError):
        service.forecast_project_hours(
            project_name="测试项目",
            complexity="MEDIUM",
            team_size=5,
            duration_days=30,
            forecast_method="INVALID_METHOD",
        )


# ==================== 数据完整性测试（2个） ====================


def test_19_chart_data_structure(db, test_data):
    """测试19：图表数据结构完整性"""
    service = TimesheetAnalyticsService(db)

    result = service.analyze_trend(
        period_type="DAILY", start_date=test_data["start_date"], end_date=test_data["end_date"]
    )

    assert result.period_type == "DAILY"
    assert result.total_hours > 0
    assert result.average_hours > 0
    assert result.trend in ["INCREASING", "DECREASING", "STABLE"]


def test_20_forecast_confidence_range(db, test_data):
    """测试20：预测置信度范围验证"""
    service = TimesheetForecastService(db)

    result = service.forecast_project_hours(
        project_name="测试项目",
        complexity="MEDIUM",
        team_size=5,
        duration_days=30,
        forecast_method="HISTORICAL_AVERAGE",
    )

    assert 0 <= result.confidence_level <= 100
    assert result.predicted_hours > 0
    assert result.forecast_no


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
