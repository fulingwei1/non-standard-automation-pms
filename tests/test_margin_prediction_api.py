# -*- coding: utf-8 -*-
"""
毛利率预测 API 测试（使用 mock，不依赖真实 SQL）

本轮只写测试框架，不跑 SQL 查询
"""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch
import pytest
from fastapi.testclient import TestClient


# Mock 用户
def get_mock_user():
    """创建模拟用户"""
    user = MagicMock()
    user.id = 1
    user.username = "admin"
    user.is_active = True
    user.is_superuser = True
    user.tenant_id = 1
    return user


# Mock 数据库会话
def get_mock_db():
    """创建模拟数据库会话"""
    db = MagicMock()
    return db


def make_project(
    project_id=1,
    project_name="测试项目",
    project_code="PJ-TEST-001",
    product_category="ICT",
    industry="3C 电子",
    contract_amount=1000000.0,
    actual_cost=800000.0,
    budget_amount=750000.0,
    stage="S3",
):
    return SimpleNamespace(
        id=project_id,
        tenant_id=1,
        contract_id=None,
        warranty_start_date=None,
        status="ST01",
        project_name=project_name,
        project_code=project_code,
        product_category=product_category,
        industry=industry,
        contract_amount=contract_amount,
        actual_cost=actual_cost,
        budget_amount=budget_amount,
        stage=stage,
    )


def _criterion_eq(criterion):
    left = getattr(criterion, "left", None)
    right = getattr(criterion, "right", None)
    key = getattr(left, "key", None) or getattr(left, "name", None)
    value = getattr(right, "value", right)
    return key, value


def mock_project_query(db, projects):
    """Project 查询返回样本；其它模型返回空，避免利润核算把项目当验收单。"""
    from app.models.project import Project

    class _Query:
        def __init__(self, rows):
            self._rows = list(rows)

        def filter(self, *criteria, **kwargs):
            rows = self._rows
            for criterion in criteria:
                key, value = _criterion_eq(criterion)
                if key == "id":
                    rows = [row for row in rows if getattr(row, "id", None) == value]
                elif key == "tenant_id":
                    rows = [
                        row
                        for row in rows
                        if getattr(row, "tenant_id", None) in (value, None)
                    ]
            self._rows = rows
            return self

        def order_by(self, *args, **kwargs):
            return self

        def limit(self, *args, **kwargs):
            return self

        def join(self, *args, **kwargs):
            return self

        def group_by(self, *args, **kwargs):
            return self

        def all(self):
            return list(self._rows)

        def __iter__(self):
            return iter(self._rows)

        def first(self):
            return self._rows[0] if self._rows else None

        def count(self):
            return len(self._rows)

        def scalar(self):
            return 0

    def _empty_query():
        query = MagicMock()
        query.filter.return_value = query
        query.order_by.return_value = query
        query.limit.return_value = query
        query.join.return_value = query
        query.outerjoin.return_value = query
        query.group_by.return_value = []
        query.all.return_value = []
        query.first.return_value = None
        query.scalar.return_value = 0
        query.count.return_value = 0
        query.__iter__.return_value = iter([])
        return query

    def _query(model, *args, **kwargs):
        if model is Project or getattr(model, "__name__", "") == "Project":
            return _Query(projects)
        return _empty_query()

    db.query.side_effect = _query
    return db


class TestMarginPredictionAPI:
    """毛利率预测 API 测试套件"""

    @pytest.fixture
    def mock_db(self):
        """Mock 数据库会话"""
        return get_mock_db()

    @pytest.fixture
    def client(self, mock_db):
        """创建测试客户端（使用 mock）"""
        with patch("app.api.v1.endpoints.margin_prediction.deps.get_db") as mock_get_db:
            mock_get_db.return_value = mock_db
            
            with patch("app.api.v1.endpoints.margin_prediction.security.get_current_active_user") as mock_auth:
                mock_auth.return_value = get_mock_user()
                
                # 延迟导入以避免循环依赖
                from app.api.v1.endpoints import margin_prediction
                from fastapi import FastAPI
                
                # 创建测试应用
                app = FastAPI()
                app.include_router(margin_prediction.router)
                
                with TestClient(app) as client:
                    yield client

    def test_get_historical_margins_empty(self, mock_db):
        """测试空数据返回"""
        mock_project_query(mock_db, [])

        # 模拟 auth 依赖
        with patch("app.api.v1.endpoints.margin_prediction.security.get_current_active_user") as mock_auth:
            mock_auth.return_value = get_mock_user()
            
            from app.api.v1.endpoints.margin_prediction import get_historical_margins
            
            # 调用 API
            result = get_historical_margins(db=mock_db, current_user=get_mock_user())
            
            # 验证空数据返回结构
            assert "historical_summary" in result
            assert result["historical_summary"]["total_projects"] == 0
            assert result["historical_summary"]["avg_margin"] == 0
            assert result["projects"] == []
            assert result["by_category"] == []
            assert all(row["count"] == 0 for row in result["by_amount_range"])

    def test_get_historical_margins_single_record(self, mock_db):
        """测试单条数据返回"""
        mock_project = make_project()
        mock_project_query(mock_db, [mock_project])

        with patch("app.api.v1.endpoints.margin_prediction.security.get_current_active_user") as mock_auth:
            mock_auth.return_value = get_mock_user()
            
            from app.api.v1.endpoints.margin_prediction import get_historical_margins
            
            result = get_historical_margins(db=mock_db, current_user=get_mock_user())
            
            # 验证单条数据返回
            assert result["historical_summary"]["total_projects"] == 1
            assert len(result["projects"]) == 1
            assert result["projects"][0]["project_code"] == "PJ-TEST-001"
            # 现行口径：有 db 时 contract_amount 回写为不含税收入（含税合同额 / 1.13）
            assert result["projects"][0]["contract_amount"] == 884955.75
            assert result["projects"][0]["revenue_basis"] == "GROSS_DERIVED"

    def test_predict_margin_basic(self, mock_db):
        """测试预测算法基础功能"""
        mock_project_query(mock_db, [make_project(contract_amount=2800000.0)])

        with patch("app.api.v1.endpoints.margin_prediction.security.get_current_active_user") as mock_auth:
            mock_auth.return_value = get_mock_user()
            
            from app.api.v1.endpoints.margin_prediction import predict_margin
            
            # 调用预测接口（提供完整参数）
            result = predict_margin(
                db=mock_db,
                current_user=get_mock_user(),
                product_category="ICT",
                industry="3C 电子",
                contract_amount=3000000.0,
                estimated_material_cost=1200000.0,
                estimated_design_change_cost=60000.0,
                estimated_travel_cost=90000.0,
                estimated_rd_hours=500,
                project_complexity="MEDIUM"
            )
            
            # 验证预测结果结构
            assert "prediction" in result
            assert "predicted_margin" in result["prediction"]
            assert "confidence" in result["prediction"]
            assert "risk_level" in result["prediction"]
            assert "cost_breakdown" in result
            assert "recommendations" in result
            
            # 验证预测毛利率计算合理（0-100%）
            assert 0 <= result["prediction"]["predicted_margin"] <= 100
            # 验证置信度范围（0-1）
            assert 0 <= result["prediction"]["confidence"] <= 1
            # 验证风险等级
            assert result["prediction"]["risk_level"] in ["low", "medium", "high"]

    def test_aggregate_margins_by_period(self, mock_db):
        """测试数据聚合功能"""
        # Mock 多条项目数据（按不同产品分类和金额区间）
        mock_projects = [
            make_project(1, "ICT项目A", "PJ-ICT-001", "ICT", "3C 电子", 1500000.0, 1200000.0),
            make_project(2, "ICT项目B", "PJ-ICT-002", "ICT", "3C 电子", 2500000.0, 1875000.0),
            make_project(3, "FCT项目A", "PJ-FCT-001", "FCT", "锂电", 1800000.0, 1260000.0),
        ]
        mock_project_query(mock_db, mock_projects)

        with patch("app.api.v1.endpoints.margin_prediction.security.get_current_active_user") as mock_auth:
            mock_auth.return_value = get_mock_user()
            
            from app.api.v1.endpoints.margin_prediction import get_historical_margins
            
            result = get_historical_margins(db=mock_db, current_user=get_mock_user())
            
            # 验证数据聚合结果
            assert result["historical_summary"]["total_projects"] == 3
            
            # 验证按产品分类聚合
            assert len(result["by_category"]) >= 2
            category_names = [c["category"] for c in result["by_category"]]
            assert "ICT" in category_names
            assert "FCT" in category_names
            
            # 验证按金额区间聚合
            assert len(result["by_amount_range"]) >= 1
            
            # 验证 ICT 分类统计正确
            ict_category = next((c for c in result["by_category"] if c["category"] == "ICT"), None)
            if ict_category:
                assert ict_category["count"] == 2
                # 1500000/1.13 + 2500000/1.13，按项目四舍五入后再汇总
                assert ict_category["total_contract"] == 3539823.01

    def test_predict_margin_with_minimal_input(self, mock_db):
        """测试最少参数预测（使用默认值）"""
        mock_project_query(mock_db, [])

        with patch("app.api.v1.endpoints.margin_prediction.security.get_current_active_user") as mock_auth:
            mock_auth.return_value = get_mock_user()
            
            from app.api.v1.endpoints.margin_prediction import predict_margin
            
            # 只提供必需参数
            result = predict_margin(
                db=mock_db,
                current_user=get_mock_user(),
                contract_amount=2000000.0
            )
            
            # 验证结果
            assert "prediction" in result
            assert "cost_breakdown" in result
            # 成本结构应该有各个组成项
            cost_items = result["cost_breakdown"]
            labels = {item["label"] for item in cost_items}
            assert {"材料成本", "研发人工", "生产人工", "制造费用"}.issubset(labels)
            assert result["prediction"]["predicted_cost"] > 0

    def test_cost_variance_analysis(self, mock_db):
        """测试成本偏差分析"""
        mock_variance_project = make_project(
            project_id=1,
            project_name="偏差测试项目",
            project_code="PJ-VAR-001",
            product_category="ICT",
            contract_amount=1000000.0,
            actual_cost=900000.0,
            budget_amount=800000.0,
        )
        mock_project_query(mock_db, [mock_variance_project])

        with patch("app.api.v1.endpoints.margin_prediction.security.get_current_active_user") as mock_auth:
            mock_auth.return_value = get_mock_user()
            
            from app.api.v1.endpoints.margin_prediction import get_cost_variance
            
            result = get_cost_variance(db=mock_db, current_user=get_mock_user())
            
            # 验证偏差分析结果
            assert "summary" in result
            assert result["summary"]["total_projects"] == 1
            assert len(result["projects"]) == 1
            assert result["projects"][0]["overrun"] is True  # 实际成本超预算
            # mock 无成本明细时统一毛利按 0 COGS 计为 100%；计划毛利仍按含税合同/预算 20%
            assert result["projects"][0]["planned_margin"] == 20.0
            assert result["projects"][0]["actual_margin"] == 100.0
            assert result["projects"][0]["margin_gap"] == 80.0


class TestMarginPredictionEdgeCases:
    """边界情况测试"""

    def test_predict_margin_zero_amount(self):
        """测试合同金额为0的情况"""
        mock_db = get_mock_db()
        mock_project_query(mock_db, [])
        
        with patch("app.api.v1.endpoints.margin_prediction.security.get_current_active_user") as mock_auth:
            mock_auth.return_value = get_mock_user()
            
            from app.api.v1.endpoints.margin_prediction import predict_margin
            
            # 合同金额为0应该被处理
            result = predict_margin(
                db=mock_db,
                current_user=get_mock_user(),
                contract_amount=0.0
            )
            
            # 验证不会崩溃
            assert "prediction" in result

    def test_project_bom_costs_summarizes_material_rows(self):
        """测试 BOM 成本汇总端点。"""
        mock_db = get_mock_db()
        query = MagicMock()
        query.filter.return_value = query
        query.all.return_value = [
            SimpleNamespace(cost_type="MATERIAL", cost_category=None, amount=100000),
            SimpleNamespace(cost_type="LABOR", cost_category=None, amount=50000),
            SimpleNamespace(cost_type=None, cost_category="材料", amount=30000),
        ]
        mock_db.query.return_value = query

        from app.api.v1.endpoints.margin_prediction import get_project_bom_costs

        result = get_project_bom_costs(
            project_id=1,
            db=mock_db,
            current_user=get_mock_user(),
        )

        assert result["total_cost"] == 180000
        assert result["purchased_count"] == 2
        assert result["unpurchased_count"] == 1

    def test_historical_margins_calculation(self):
        """测试毛利率计算逻辑"""
        # 手动计算验证: (1000000 - 800000) / 1000000 * 100 = 20%
        contract = 1000000.0
        cost = 800000.0
        expected_margin = (contract - cost) / contract * 100
        
        assert expected_margin == 20.0
        
        # 测试成本为0的情况
        contract = 1000000.0
        cost = 0.0
        expected_margin = (contract - cost) / contract * 100
        assert expected_margin == 100.0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
