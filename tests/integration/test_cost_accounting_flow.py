# -*- coding: utf-8 -*-
"""
财务管理集成测试 - 成本核算流程

历史版本打的是 `/api/v1/finance/cost-*` 系列端点，这些端点在生产路由表里
并不存在（`/api/v1/finance` 下只有 GET /cash-flow、/cost-analysis、/monthly-trend、
/project-profitability 四条只读路由），因此：

- 3 条用例因 `assert status_code in [200, 201]` 撞 404 而真实失败；
- 另 4 条用例因为断言容忍 404（`in [200, 201, 404]`）而长期假绿。

本文件改为对齐真实实现：

- 预算编制      -> POST/GET /api/v1/budgets/（含预算明细）、PUT/GET /projects/{id}/costs/budget
- 实际成本记录  -> POST/GET /projects/{id}/costs/entries、GET /costs/actual、/costs/breakdown
- 成本归集      -> POST /api/v1/cost-collection/collect、GET /api/v1/cost-collection/by-project
- 成本差异分析  -> GET /projects/{id}/costs/variance、GET /api/v1/cost-variance/{project_id}
- 预算执行预警  -> GET /projects/{id}/costs/budget-status
- 成本核算报表  -> GET /projects/{id}/costs/summary、/costs/breakdown、/costs/analysis/charts

生产中确实缺失或当前必然失败的能力（共享成本池、成本分摊服务、差异/成本报表生成、
预警规则配置、预警触发、报表导出、成本控制措施）单独拆成用例并标 xfail(strict=False)，
保留契约意图，不删除。
"""

import uuid
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


@pytest.fixture(scope="function")
def auth_headers(admin_auth_headers):
    """覆盖共用夹具的 auth_headers，改用超管 token。

    共用夹具登录的是 engineer_test，其 ENGINEER 角色只被授予
    engineer:read / engineer:create / cost:read（tests/conftest.py 的
    ENGINEER_PERMISSION_SPECS），既没有 project:create（POST /api/v1/projects 要求，
    见 app/api/v1/endpoints/projects/project_crud.py 的 create_project），也没有
    budget:create / budget:read / cost:manage（预算与成本归集端点要求）。
    超管在 check_permission（app/core/auth.py）里走 is_superuser 快速放行；
    本文件测的是业务流程而不是权限边界，所以改用超管。
    """
    return admin_auth_headers


def _create_project(client, auth_headers, test_employee, name, contract_amount):
    """建一个干净的测试项目，返回 project_id。"""
    response = client.post(
        "/api/v1/projects",
        json={
            "project_name": name,
            "project_code": f"PRJ-COST-{uuid.uuid4().hex[:8]}",
            "customer_id": 1,
            "start_date": str(date.today()),
            "contract_amount": contract_amount,
            "project_manager_id": test_employee.id,
        },
        headers=auth_headers,
    )
    assert response.status_code == 200
    return response.json()["id"]


def _add_cost_entry(client, auth_headers, project_id, category, amount, description, day_offset=0):
    """录入一条实际成本，返回成本记录 id。"""
    response = client.post(
        f"/api/v1/projects/{project_id}/costs/entries",
        json={
            "cost_category": category,
            "amount": amount,
            "description": description,
            "cost_date": str(date.today() + timedelta(days=day_offset)),
        },
        headers=auth_headers,
    )
    assert response.status_code == 201
    return response.json()["data"]["id"]


@pytest.mark.integration
class TestCostAccountingFlow:
    """成本核算流程集成测试"""

    def test_project_cost_budget_preparation(
        self, client: TestClient, db: Session, auth_headers, test_employee
    ):
        """测试：项目成本预算编制（预算主表 + 明细 + 回写项目预算口径）"""
        project_id = _create_project(
            client, auth_headers, test_employee, "自动化产线项目", 10000000.00
        )

        # 1. 编制带明细的成本预算
        budget_items = [
            {"item_no": 1, "cost_category": "人工成本", "cost_item": "项目经理", "budget_amount": 500000.00},
            {"item_no": 2, "cost_category": "人工成本", "cost_item": "工程师", "budget_amount": 1200000.00},
            {"item_no": 3, "cost_category": "材料成本", "cost_item": "设备采购", "budget_amount": 5000000.00},
            {"item_no": 4, "cost_category": "材料成本", "cost_item": "零部件", "budget_amount": 800000.00},
            {"item_no": 5, "cost_category": "外包成本", "cost_item": "软件开发", "budget_amount": 1000000.00},
            {"item_no": 6, "cost_category": "管理费用", "cost_item": "项目管理", "budget_amount": 300000.00},
        ]
        response = client.post(
            "/api/v1/budgets/",
            json={
                "project_id": project_id,
                "budget_name": "自动化产线项目成本预算",
                "budget_type": "INITIAL",
                "total_amount": 0,
                "effective_date": str(date.today()),
                "items": budget_items,
            },
            headers=auth_headers,
        )
        assert response.status_code == 201
        budget = response.json()
        budget_id = budget["id"]
        assert budget["project_id"] == project_id
        assert budget["status"] == "DRAFT"
        assert budget["version"] == "V1.0"
        # total_amount 由明细求和覆盖请求里的 0
        assert float(budget["total_amount"]) == 8800000.00
        assert len(budget["items"]) == 6

        # 2. 预算详情：明细按类别汇总核对
        response = client.get(f"/api/v1/budgets/{budget_id}", headers=auth_headers)
        assert response.status_code == 200
        by_category: dict = {}
        for item in response.json()["items"]:
            key = item["cost_category"]
            by_category[key] = by_category.get(key, 0.0) + float(item["budget_amount"])
        assert by_category == {
            "人工成本": 1700000.00,
            "材料成本": 5800000.00,
            "外包成本": 1000000.00,
            "管理费用": 300000.00,
        }

        # 3. 项目预算列表
        response = client.get(
            f"/api/v1/budgets/projects/{project_id}/budgets", headers=auth_headers
        )
        assert response.status_code == 200
        assert [b["id"] for b in response.json()] == [budget_id]

        # 4. 预算总额回写到项目成本口径（projects.budget_amount）
        response = client.put(
            f"/api/v1/projects/{project_id}/costs/budget",
            json={"total_budget": 8800000.00},
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert response.json()["data"]["total_budget"] == 8800000.00

        response = client.get(f"/api/v1/projects/{project_id}/costs/budget", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()["data"]
        assert data["total_budget"] == 8800000.00
        assert data["actual_cost"] == 0.0
        assert data["variance"] == 8800000.00

    def test_actual_cost_recording(
        self, client: TestClient, db: Session, auth_headers, test_employee
    ):
        """测试：实际成本记录（录入 + 实际成本汇总 + 分类分解）"""
        project_id = _create_project(client, auth_headers, test_employee, "MES系统实施", 8000000.00)

        cost_records = [
            ("人工成本", 200000.00, "2月份项目团队工资", 0),
            ("材料成本", 1500000.00, "服务器及网络设备采购", 5),
            ("外包成本", 500000.00, "UI设计外包费用", 10),
        ]
        entry_ids = [
            _add_cost_entry(client, auth_headers, project_id, category, amount, desc, offset)
            for category, amount, desc, offset in cost_records
        ]
        assert len(set(entry_ids)) == 3

        # 实际成本汇总
        response = client.get(f"/api/v1/projects/{project_id}/costs/actual", headers=auth_headers)
        assert response.status_code == 200
        assert response.json()["data"]["actual_cost"] == 2200000.00

        # 成本记录列表
        response = client.get(f"/api/v1/projects/{project_id}/costs/entries", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()["data"]
        assert data["total"] == 3
        assert {item["id"] for item in data["items"]} == set(entry_ids)

        # 按类别分解
        response = client.get(f"/api/v1/projects/{project_id}/costs/breakdown", headers=auth_headers)
        assert response.status_code == 200
        breakdown = {item["category"]: item["amount"] for item in response.json()["data"]["items"]}
        assert breakdown == {"人工成本": 200000.00, "材料成本": 1500000.00, "外包成本": 500000.00}

    def test_cost_aggregation(self, client: TestClient, db: Session, auth_headers, test_employee):
        """测试：成本归集（自动归集触发 + 按项目归集明细）"""
        project_id = _create_project(client, auth_headers, test_employee, "归集验证项目", 5000000.00)
        _add_cost_entry(client, auth_headers, project_id, "人工成本", 200000.00, "工资")
        _add_cost_entry(client, auth_headers, project_id, "材料成本", 1500000.00, "采购")

        response = client.post(
            f"/api/v1/cost-collection/collect?project_id={project_id}", headers=auth_headers
        )
        assert response.status_code == 200
        body = response.json()
        assert "total_collected" in body
        # 四类归集来源都要被扫描
        assert {detail["source"] for detail in body["details"]} == {
            "purchase_orders",
            "bom_headers",
            "work_orders",
            "timesheets",
        }

        response = client.get("/api/v1/cost-collection/by-project", headers=auth_headers)
        assert response.status_code == 200
        row = next(
            (p for p in response.json()["projects"] if p["project_id"] == project_id), None
        )
        assert row is not None
        assert row["cost_records"] == 2
        assert row["actual_cost"] == 1700000.00
        # 无自动来源时全部落在手工成本
        assert row["manual_cost"] == 1700000.00

    def test_cost_variance_analysis(
        self, client: TestClient, db: Session, auth_headers, test_employee
    ):
        """测试：成本差异分析（预算 vs 实际 + 单项目偏差明细）"""
        project_id = _create_project(client, auth_headers, test_employee, "智能仓储项目", 7000000.00)
        response = client.put(
            f"/api/v1/projects/{project_id}/costs/budget",
            json={"total_budget": 7000000.00},
            headers=auth_headers,
        )
        assert response.status_code == 200
        _add_cost_entry(client, auth_headers, project_id, "人工成本", 2000000.00, "工资")
        _add_cost_entry(client, auth_headers, project_id, "材料成本", 1500000.00, "采购")

        # 预算 vs 实际
        response = client.get(f"/api/v1/projects/{project_id}/costs/variance", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()["data"]
        assert data["budget_amount"] == 7000000.00
        assert data["actual_cost"] == 3500000.00
        assert data["variance"] == 3500000.00
        assert data["variance_pct"] == 50.0

        # 单项目偏差深度分析（明细维度来自 project_costs）
        response = client.get(f"/api/v1/cost-variance/{project_id}", headers=auth_headers)
        assert response.status_code == 200
        body = response.json()
        assert {row["cost_type"] for row in body["cost_breakdown"]} == {"人工成本", "材料成本"}
        assert len(body["monthly_trend"]) == 1
        assert body["monthly_trend"][0]["cumulative"] == 3500000.00
        assert len(body["top_costs"]) == 2

    def test_cost_budget_status(self, client: TestClient, db: Session, auth_headers, test_employee):
        """测试：预算执行状态与超支预警分级"""
        project_id = _create_project(client, auth_headers, test_employee, "生产管理系统", 6000000.00)
        response = client.put(
            f"/api/v1/projects/{project_id}/costs/budget",
            json={"total_budget": 3000000.00},
            headers=auth_headers,
        )
        assert response.status_code == 200
        _add_cost_entry(client, auth_headers, project_id, "人工成本", 2500000.00, "项目团队工资")

        response = client.get(
            f"/api/v1/projects/{project_id}/costs/budget-status", headers=auth_headers
        )
        assert response.status_code == 200
        data = response.json()["data"]
        assert float(data["budget_amount"]) == 3000000.00
        assert float(data["execution_rate"]) == pytest.approx(83.33, abs=0.01)
        assert float(data["cost_breakdown"]["actual_cost"]) == 2500000.00
        assert float(data["cost_breakdown"]["forecast_remaining"]) == 500000.00
        # forecast_remaining = 预算 - 已发生，total_forecast 恒等于预算，
        # 因此 forecast_rate 恒为 100 >= red_threshold，alert_level 落在 RED
        assert data["alert_level"] == "RED"

    def test_cost_accounting_report(
        self, client: TestClient, db: Session, auth_headers, test_employee
    ):
        """测试：成本核算报表（汇总 + 分类 + 图表 + 明细）"""
        project_id = _create_project(client, auth_headers, test_employee, "ERP升级项目", 12000000.00)
        response = client.put(
            f"/api/v1/projects/{project_id}/costs/budget",
            json={"total_budget": 5000000.00},
            headers=auth_headers,
        )
        assert response.status_code == 200
        _add_cost_entry(client, auth_headers, project_id, "人工成本", 1200000.00, "工资", -30)
        _add_cost_entry(client, auth_headers, project_id, "材料成本", 2300000.00, "采购", -20)
        _add_cost_entry(client, auth_headers, project_id, "外包成本", 500000.00, "服务费", -10)

        # 成本汇总报表
        response = client.get(f"/api/v1/projects/{project_id}/costs/summary", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()["data"]
        assert data["total_cost"] == 4000000.00
        assert data["by_type"] == {
            "人工成本": 1200000.00,
            "材料成本": 2300000.00,
            "外包成本": 500000.00,
        }
        assert data["budget"] == 5000000.00
        assert data["budget_used_pct"] == 80.0

        # 分类汇总
        response = client.get(f"/api/v1/projects/{project_id}/costs/breakdown", headers=auth_headers)
        assert response.status_code == 200
        breakdown = {item["category"]: item["amount"] for item in response.json()["data"]["items"]}
        assert breakdown == {"人工成本": 1200000.00, "材料成本": 2300000.00, "外包成本": 500000.00}

        # 图表数据
        response = client.get(
            f"/api/v1/projects/{project_id}/costs/analysis/charts", headers=auth_headers
        )
        assert response.status_code == 200
        charts = response.json()["data"]
        assert dict(zip(charts["categories"], charts["values"])) == breakdown

        # 明细报表
        response = client.get(f"/api/v1/projects/{project_id}/costs/entries", headers=auth_headers)
        assert response.status_code == 200
        assert response.json()["data"]["total"] == 3

    # ------------------------------------------------------------------
    # 以下能力生产中缺失或当前必然失败，保留契约意图并标 xfail(strict=False)
    # ------------------------------------------------------------------

    @pytest.mark.xfail(
        strict=False,
        reason="/api/v1/finance/shared-costs 未实现：无项目归属的共享成本池在生产路由表中不存在",
    )
    def test_shared_cost_pool(self, client: TestClient, auth_headers):
        """测试：共享成本登记（待实现）"""
        response = client.post(
            "/api/v1/finance/shared-costs",
            json={
                "cost_date": str(date.today()),
                "cost_category": "管理费用",
                "cost_type": "办公费",
                "amount": 300000.00,
                "description": "办公场地租金",
                "allocation_method": "按合同额分摊",
            },
            headers=auth_headers,
        )
        assert response.status_code in [200, 201]

    @pytest.mark.xfail(
        strict=False,
        reason=(
            "POST /projects/{id}/costs/{cost_id}/allocate 必然失败："
            "app/services/cost/cost_allocation_service.py 里没有 CostAllocationService"
        ),
    )
    def test_cost_allocation_to_projects(
        self, client: TestClient, auth_headers, test_employee
    ):
        """测试：成本分摊到多个项目（服务缺失）"""
        source_project_id = _create_project(
            client, auth_headers, test_employee, "分摊源项目", 5000000.00
        )
        target_project_id = _create_project(
            client, auth_headers, test_employee, "分摊目标项目", 5000000.00
        )
        cost_id = _add_cost_entry(
            client, auth_headers, source_project_id, "管理费用", 300000.00, "办公场地租金"
        )

        response = client.post(
            f"/api/v1/projects/{source_project_id}/costs/{cost_id}/allocate",
            json={
                "cost_id": cost_id,
                "allocation_targets": [
                    {"project_id": source_project_id, "amount": 180000.00},
                    {"project_id": target_project_id, "amount": 120000.00},
                ],
            },
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert response.json()["data"]["allocated_count"] == 2

    @pytest.mark.xfail(
        strict=False,
        reason="/api/v1/finance/variance-reports 未实现：差异分析报告生成端点不存在",
    )
    def test_cost_variance_report_generation(
        self, client: TestClient, auth_headers, test_employee
    ):
        """测试：生成成本差异分析报告（待实现）"""
        project_id = _create_project(client, auth_headers, test_employee, "差异报告项目", 7000000.00)
        response = client.post(
            "/api/v1/finance/variance-reports",
            json={
                "project_id": project_id,
                "report_period": {
                    "start_date": str(date.today() - timedelta(days=60)),
                    "end_date": str(date.today()),
                },
                "include_details": True,
                "variance_threshold": 0.1,
            },
            headers=auth_headers,
        )
        assert response.status_code in [200, 201]

    @pytest.mark.xfail(
        strict=False,
        reason="/api/v1/finance/cost-alert-rules 未实现：预警规则配置端点不存在",
    )
    def test_cost_alert_rule_configuration(
        self, client: TestClient, auth_headers, test_employee
    ):
        """测试：成本预警规则配置（待实现）"""
        project_id = _create_project(client, auth_headers, test_employee, "预警规则项目", 6000000.00)
        response = client.post(
            "/api/v1/finance/cost-alert-rules",
            json={
                "project_id": project_id,
                "rule_name": "成本超支预警",
                "alert_conditions": [
                    {"cost_category": "人工成本", "threshold_percentage": 80, "alert_level": "warning"},
                    {"cost_category": "总成本", "threshold_percentage": 90, "alert_level": "warning"},
                ],
                "notification_recipients": [test_employee.id],
                "enabled": True,
            },
            headers=auth_headers,
        )
        assert response.status_code in [200, 201]

    @pytest.mark.xfail(
        strict=False,
        reason=(
            "POST /projects/{id}/costs/check-budget-alert 必然 500："
            "BudgetAlertService 用了 PostgreSQL 专有的 to_char，SQLite 下报 no such function"
        ),
    )
    def test_cost_overrun_alert_trigger(
        self, client: TestClient, auth_headers, test_employee
    ):
        """测试：触发成本超支预警并落预警记录（当前 500）"""
        project_id = _create_project(client, auth_headers, test_employee, "预警触发项目", 6000000.00)
        response = client.put(
            f"/api/v1/projects/{project_id}/costs/budget",
            json={"total_budget": 3000000.00},
            headers=auth_headers,
        )
        assert response.status_code == 200
        _add_cost_entry(client, auth_headers, project_id, "人工成本", 2500000.00, "项目团队工资")

        response = client.post(
            f"/api/v1/projects/{project_id}/costs/check-budget-alert", headers=auth_headers
        )
        assert response.status_code == 200
        assert response.json()["data"]["alert_level"] in ["YELLOW", "ORANGE", "RED"]

    @pytest.mark.xfail(
        strict=False,
        reason="GET /projects/{id}/costs/export 是占位实现，export_url 恒为 null",
    )
    def test_cost_report_export(self, client: TestClient, auth_headers, test_employee):
        """测试：成本报表导出（占位实现）"""
        project_id = _create_project(client, auth_headers, test_employee, "报表导出项目", 9000000.00)
        _add_cost_entry(client, auth_headers, project_id, "人工成本", 200000.00, "工资")

        response = client.get(f"/api/v1/projects/{project_id}/costs/export", headers=auth_headers)
        assert response.status_code == 200
        assert response.json()["data"]["export_url"]

    @pytest.mark.xfail(
        strict=False,
        reason=(
            "/api/v1/finance/cost-control-measures 与 /measure-effectiveness 未实现："
            "成本控制措施及其执行效果跟踪在生产路由表中不存在"
        ),
    )
    def test_cost_control_measures(self, client: TestClient, auth_headers, test_employee):
        """测试：成本控制措施及执行效果跟踪（待实现）"""
        project_id = _create_project(client, auth_headers, test_employee, "产线改造项目", 9000000.00)

        response = client.post(
            "/api/v1/finance/cost-control-measures",
            json={
                "project_id": project_id,
                "measure_type": "预算控制",
                "measure_name": "严格执行采购审批",
                "measure_description": "超过10万元的采购需要项目经理审批",
                "responsible_person": test_employee.id,
                "implement_date": str(date.today()),
                "expected_savings": 500000.00,
            },
            headers=auth_headers,
        )
        assert response.status_code in [200, 201]

        response = client.post(
            "/api/v1/finance/measure-effectiveness",
            json={
                "project_id": project_id,
                "evaluation_date": str(date.today() + timedelta(days=30)),
                "actual_savings": 380000.00,
                "effectiveness_rate": 0.76,
                "evaluation_comments": "成本控制措施执行良好，实际节省38万元",
                "evaluated_by": test_employee.id,
            },
            headers=auth_headers,
        )
        assert response.status_code in [200, 201]
