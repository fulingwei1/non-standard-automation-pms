# -*- coding: utf-8 -*-
"""
性能分析服务测试
"""

from datetime import date
from unittest.mock import MagicMock


def _chain_query(mock_db):
    """构造可链式调用的 Query Mock，返回空结果。"""
    query = MagicMock()
    query.filter.return_value = query
    query.join.return_value = query
    query.order_by.return_value = query
    query.limit.return_value = query
    query.group_by.return_value = query
    query.all.return_value = []
    query.count.return_value = 0
    query.scalar.return_value = 0
    query.first.return_value = None
    mock_db.query.return_value = query
    return query


class TestPerformanceAnalysisService:
    """性能分析服务测试"""

    def test_get_performance_ranking(self):
        """测试获取性能排名"""
        from app.services.performance_analysis_service import PerformanceAnalysisService

        mock_db = MagicMock()
        _chain_query(mock_db)
        service = PerformanceAnalysisService(mock_db)

        result = service.get_performance_ranking()
        assert isinstance(result, (dict, list))

    def test_get_team_efficiency(self):
        """测试获取团队效率"""
        from app.services.performance_analysis_service import PerformanceAnalysisService

        mock_db = MagicMock()
        _chain_query(mock_db)
        service = PerformanceAnalysisService(mock_db)

        result = service.get_team_efficiency()
        assert isinstance(result, (dict, type(None)))

    def test_get_pm_performance(self):
        """测试获取项目经理绩效"""
        from app.services.performance_analysis_service import PerformanceAnalysisService

        mock_db = MagicMock()
        _chain_query(mock_db)
        service = PerformanceAnalysisService(mock_db)

        result = service.get_pm_performance(pm_id=1)
        assert isinstance(result, (dict, type(None)))

    def test_get_improvement_tracking(self):
        """测试获取改进追踪"""
        from app.services.performance_analysis_service import PerformanceAnalysisService

        mock_db = MagicMock()
        _chain_query(mock_db)
        service = PerformanceAnalysisService(mock_db)

        result = service.get_improvement_tracking(project_id=1)
        assert isinstance(result, (dict, list))

    def test_health_score(self):
        """测试健康评分计算"""
        from app.services.performance_analysis_service import PerformanceAnalysisService

        mock_db = MagicMock()
        service = PerformanceAnalysisService(mock_db)

        mock_project = MagicMock()
        mock_project.health = "H1"
        result = service._health_score(mock_project)
        assert isinstance(result, (int, float))

    def test_budget_score(self):
        """测试预算评分计算"""
        from app.services.performance_analysis_service import PerformanceAnalysisService

        mock_db = MagicMock()
        service = PerformanceAnalysisService(mock_db)

        mock_project = MagicMock()
        mock_project.budget_amount = 100000
        mock_project.actual_cost = 80000
        result = service._budget_score(mock_project)
        assert isinstance(result, (int, float))

    def test_schedule_score(self):
        """测试进度评分计算"""
        from app.services.performance_analysis_service import PerformanceAnalysisService

        mock_db = MagicMock()
        service = PerformanceAnalysisService(mock_db)

        mock_project = MagicMock()
        mock_project.planned_start_date = date(2026, 1, 1)
        mock_project.planned_end_date = date(2026, 12, 31)
        mock_project.progress_pct = 50
        result = service._schedule_score(mock_project)
        assert isinstance(result, (int, float))

    def test_risk_score(self):
        """测试风险评分计算"""
        from app.services.performance_analysis_service import PerformanceAnalysisService

        mock_db = MagicMock()
        _chain_query(mock_db)
        service = PerformanceAnalysisService(mock_db)

        mock_project = MagicMock()
        mock_project.id = 1
        result = service._risk_score(mock_project)
        assert isinstance(result, (int, float))

    def test_calc_dept_efficiency(self):
        """测试计算部门效率"""
        from app.services.performance_analysis_service import PerformanceAnalysisService

        mock_db = MagicMock()
        _chain_query(mock_db)
        service = PerformanceAnalysisService(mock_db)

        mock_project = MagicMock()
        mock_project.id = 1
        mock_project.health = "H1"
        mock_project.budget_amount = 100000
        mock_project.actual_cost = 80000
        mock_project.department = None

        result = service._calc_dept_efficiency(dept_id=1, projects=[mock_project])
        assert isinstance(result, (dict, type(None)))
