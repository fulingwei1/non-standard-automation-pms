# -*- coding: utf-8 -*-
"""
销售管理集成测试 - 销售漏斗转化

历史版本的问题：
- `test_opportunity_creation_and_progress` / `test_win_loss_analysis` 硬编码 `customer_id: 1`，
  而测试库客户表为空，`POST /api/v1/sales/opportunities` 走到
  `app/api/v1/endpoints/sales/opportunity_crud.py` 的「客户不存在」分支返 404；
- 载荷里的 `estimated_value` / `sales_stage` / `result` / `win_reason` 都不是
  `OpportunityCreate` 的字段（真实字段是 `est_amount` / `stage`），会被静默忽略；
- 其余 4 条用例断言容忍 404（`in [200, 404]`）而长期假绿，打的
  `/sales/leads/{id}/score`、`/sales/leads/{id}/nurturing`、`/sales/win-loss-analysis`、
  `/sales/conversion-rates`、`/sales/funnel-data` 在生产路由表中都不存在；
- `POST /api/v1/sales/leads` 的 `company_name` / `estimated_value` / `lead_source`
  同样不是 `LeadCreate` 的字段（真实字段是 `customer_name` / `source`），
  建出来的线索几乎是空的。

本文件改为对齐真实实现：
- 线索评分      -> POST /api/v1/sales/leads/{lead_id}/calculate-priority
- 线索培育      -> POST /api/v1/sales/leads/{lead_id}/follow-ups/quick + GET .../follow-ups
- 商机创建与推进 -> POST /api/v1/sales/opportunities + PUT /{opp_id} + PUT /{opp_id}/stage
- 赢单/输单     -> PUT /{opp_id}/win、PUT /{opp_id}/lose + GET /api/v1/sales/reports/win-loss
- 转化率统计    -> GET /api/v1/sales/funnel/conversion-rates + GET /api/v1/sales/statistics/funnel
- 漏斗可视化    -> GET /api/v1/sales/opportunities/funnel

生产中确实缺失的旧端点单独拆成用例并标 `xfail(strict=False)`，保留契约意图，不删除。

注意：`reports/win-loss`、`opportunities/funnel`、`statistics/funnel` 都是**全局聚合**端点，
全量跑时其他测试文件也会造商机，所以断言一律用「先取基线、再比对增量」的方式，
不断言绝对值。
"""

import uuid
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


def _create_customer(client: TestClient, auth_headers, name: str = "漏斗客户") -> int:
    """建一个客户，返回 customer_id。

    `CustomerCreate` 的 `status` 只接受 potential/prospect/customer/lost，
    `customer_type` 只接受 enterprise/individual；`customer_code` 留空由服务端生成。
    """
    response = client.post(
        "/api/v1/sales/customers",
        json={
            "customer_name": f"{name}-{uuid.uuid4().hex[:6]}",
            "customer_type": "enterprise",
            "industry": "制造业",
            "status": "customer",
        },
        headers=auth_headers,
    )
    assert response.status_code == 201
    return response.json()["id"]


def _create_lead(client: TestClient, auth_headers) -> dict:
    """建一条线索，返回响应体。"""
    response = client.post(
        "/api/v1/sales/leads",
        json={
            "customer_name": f"线索客户-{uuid.uuid4().hex[:6]}",
            "source": "网站",
            "industry": "制造业",
            "contact_name": "张经理",
            "contact_phone": "13800138000",
            "demand_summary": "产线改造需求",
        },
        headers=auth_headers,
    )
    assert response.status_code == 201
    return response.json()


def _create_opportunity(
    client: TestClient,
    auth_headers,
    customer_id: int,
    name: str,
    amount: float,
    probability: int,
    stage: str,
) -> dict:
    """建一个商机，返回响应体。"""
    response = client.post(
        "/api/v1/sales/opportunities",
        json={
            "opp_name": name,
            "customer_id": customer_id,
            "est_amount": amount,
            "probability": probability,
            "stage": stage,
        },
        headers=auth_headers,
    )
    assert response.status_code == 201
    return response.json()


@pytest.mark.integration
class TestSalesFunnelConversion:
    """销售漏斗转化集成测试"""

    def test_lead_scoring(self, client: TestClient, db: Session, auth_headers, test_employee):
        """测试：线索质量评分（优先级计算）"""
        lead = _create_lead(client, auth_headers)
        assert lead["customer_name"].startswith("线索客户-")
        assert lead["source"] == "网站"
        assert lead["status"] == "NEW"
        assert lead["lead_code"]

        response = client.post(
            f"/api/v1/sales/leads/{lead['id']}/calculate-priority", headers=auth_headers
        )
        assert response.status_code == 200
        data = response.json()["data"]
        assert data["lead_id"] == lead["id"]
        assert data["lead_code"] == lead["lead_code"]
        assert data["max_score"] > 0
        assert 0 <= data["total_score"] <= data["max_score"]
        assert {"customer_importance", "contract_amount", "win_rate"} <= set(data["scores"])
        for item in data["scores"].values():
            assert {"score", "max"} <= set(item)
            assert 0 <= item["score"] <= item["max"]

    def test_lead_nurturing(self, client: TestClient, db: Session, auth_headers, test_employee):
        """测试：线索培育流程（快捷跟进记录）"""
        lead = _create_lead(client, auth_headers)

        template_keys = [
            "contacted_waiting_quote",
            "quote_sent_waiting_feedback",
            "onsite_visit_planned",
        ]
        for template_key in template_keys:
            response = client.post(
                f"/api/v1/sales/leads/{lead['id']}/follow-ups/quick",
                json={"template_key": template_key},
                headers=auth_headers,
            )
            assert response.status_code == 201
            body = response.json()
            assert body["lead_id"] == lead["id"]
            assert body["follow_up_type"] in {"CALL", "EMAIL", "MEETING", "VISIT", "OTHER"}
            assert body["content"]

        response = client.get(f"/api/v1/sales/leads/{lead['id']}/follow-ups", headers=auth_headers)
        assert response.status_code == 200
        follow_ups = response.json()
        assert len(follow_ups) == len(template_keys)
        assert {item["follow_up_type"] for item in follow_ups} == {"CALL", "EMAIL", "VISIT"}

    def test_opportunity_creation_and_progress(
        self, client: TestClient, db: Session, auth_headers, test_employee
    ):
        """测试：商机创建与推进"""
        customer_id = _create_customer(client, auth_headers)
        opportunity = _create_opportunity(
            client, auth_headers, customer_id, "智能制造项目", 8000000.00, 40, "QUALIFICATION"
        )
        opp_id = opportunity["id"]
        assert opportunity["customer_id"] == customer_id
        assert opportunity["stage"] == "QUALIFICATION"
        assert opportunity["probability"] == 40
        assert float(opportunity["est_amount"]) == 8000000.00
        # opp_code 由服务端生成
        assert opportunity["opp_code"]

        # 阶段推进：PROPOSAL(60) -> NEGOTIATION(75) -> CLOSING(90)
        for stage, probability in (("PROPOSAL", 60), ("NEGOTIATION", 75), ("CLOSING", 90)):
            response = client.put(
                f"/api/v1/sales/opportunities/{opp_id}",
                json={"stage": stage, "probability": probability},
                headers=auth_headers,
            )
            assert response.status_code == 200
            body = response.json()
            assert body["stage"] == stage
            assert body["probability"] == probability

        # 非法阶段被拒
        response = client.put(
            f"/api/v1/sales/opportunities/{opp_id}/stage?stage=需求分析", headers=auth_headers
        )
        assert response.status_code == 400
        assert "无效的商机阶段" in response.json()["message"]

        # CLOSING 是最后阶段，只能走赢单/输单
        response = client.post(
            f"/api/v1/sales/opportunities/{opp_id}/advance", json={}, headers=auth_headers
        )
        assert response.status_code == 400
        assert "已在最后阶段" in response.json()["message"]

        # 赢单收口
        response = client.put(f"/api/v1/sales/opportunities/{opp_id}/win", headers=auth_headers)
        assert response.status_code == 200
        assert response.json()["stage"] == "WON"

        response = client.get(f"/api/v1/sales/opportunities/{opp_id}", headers=auth_headers)
        assert response.status_code == 200
        assert response.json()["stage"] == "WON"

    def test_win_loss_analysis(self, client: TestClient, db: Session, auth_headers, test_employee):
        """测试：赢单/输单分析"""
        customer_id = _create_customer(client, auth_headers)

        before = client.get("/api/v1/sales/reports/win-loss", headers=auth_headers)
        assert before.status_code == 200
        baseline = before.json()["data"]

        won_opportunity = _create_opportunity(
            client, auth_headers, customer_id, "成功项目", 6000000.00, 100, "CLOSING"
        )
        response = client.put(
            f"/api/v1/sales/opportunities/{won_opportunity['id']}/win", headers=auth_headers
        )
        assert response.status_code == 200
        assert response.json()["stage"] == "WON"

        lost_opportunity = _create_opportunity(
            client, auth_headers, customer_id, "失败项目", 3000000.00, 20, "DISCOVERY"
        )
        response = client.put(
            f"/api/v1/sales/opportunities/{lost_opportunity['id']}/lose?lose_reason=价格过高",
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert response.json()["stage"] == "LOST"

        after = client.get("/api/v1/sales/reports/win-loss", headers=auth_headers).json()["data"]
        assert after["won"]["count"] - baseline["won"]["count"] == 1
        assert after["lost"]["count"] - baseline["lost"]["count"] == 1
        assert after["won"]["amount"] - baseline["won"]["amount"] == 6000000.00
        assert after["lost"]["amount"] - baseline["lost"]["amount"] == 3000000.00
        assert after["total_count"] == after["won"]["count"] + after["lost"]["count"]
        # statistics_reports.py 的 win_rate 保留 2 位小数
        assert after["win_rate"] == round(after["won"]["count"] / after["total_count"] * 100, 2)

        # 终态商机不能通过通用阶段更新改写
        response = client.put(
            f"/api/v1/sales/opportunities/{lost_opportunity['id']}/stage?stage=PROPOSAL",
            headers=auth_headers,
        )
        assert response.status_code == 400
        assert "终态商机" in response.json()["message"]

    def test_conversion_rate_statistics(
        self, client: TestClient, db: Session, auth_headers, test_employee
    ):
        """测试：转化率统计"""
        response = client.get("/api/v1/sales/funnel/conversion-rates", headers=auth_headers)
        assert response.status_code == 200
        body = response.json()
        assert {"start", "end"} <= set(body["period"])
        stages = body["stages"]
        assert {"DISCOVERY", "QUALIFICATION", "PROPOSAL", "NEGOTIATION", "CLOSING"} <= {
            item["stage"] for item in stages
        }
        for item in stages:
            assert {
                "stage",
                "stage_name",
                "count",
                "conversion_to_next",
                "avg_days_in_stage",
                "trend",
            } <= set(item)

        response = client.get("/api/v1/sales/statistics/funnel", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()["data"]
        assert {
            "leads",
            "opportunities",
            "quotes",
            "contracts",
            "total_opportunity_amount",
            "total_contract_amount",
            "conversion_rates",
        } <= set(data)
        assert {"lead_to_opp", "opp_to_quote", "quote_to_contract"} <= set(
            data["conversion_rates"]
        )

    def test_funnel_visualization(
        self, client: TestClient, db: Session, auth_headers, test_employee
    ):
        """测试：漏斗可视化"""
        customer_id = _create_customer(client, auth_headers)

        response = client.get("/api/v1/sales/opportunities/funnel", headers=auth_headers)
        assert response.status_code == 200
        baseline = response.json()["data"]["funnel"]

        won_opportunity = _create_opportunity(
            client, auth_headers, customer_id, "漏斗赢单", 5000000.00, 100, "CLOSING"
        )
        response = client.put(
            f"/api/v1/sales/opportunities/{won_opportunity['id']}/win", headers=auth_headers
        )
        assert response.status_code == 200

        lost_opportunity = _create_opportunity(
            client, auth_headers, customer_id, "漏斗输单", 2000000.00, 20, "DISCOVERY"
        )
        response = client.put(
            f"/api/v1/sales/opportunities/{lost_opportunity['id']}/lose?lose_reason=预算取消",
            headers=auth_headers,
        )
        assert response.status_code == 200

        funnel = client.get("/api/v1/sales/opportunities/funnel", headers=auth_headers).json()[
            "data"
        ]["funnel"]
        assert {
            "DISCOVERY",
            "QUALIFICATION",
            "PROPOSAL",
            "NEGOTIATION",
            "CLOSING",
            "WON",
            "LOST",
        } <= set(funnel)
        for stage_data in funnel.values():
            assert {"count", "total_amount", "avg_amount"} <= set(stage_data)

        assert funnel["WON"]["count"] - baseline["WON"]["count"] == 1
        assert funnel["WON"]["total_amount"] - baseline["WON"]["total_amount"] == 5000000.00
        assert funnel["LOST"]["count"] - baseline["LOST"]["count"] == 1
        assert funnel["LOST"]["total_amount"] - baseline["LOST"]["total_amount"] == 2000000.00

    # ------------------------------------------------------------------
    # 以下旧端点生产中不存在，保留契约意图并标 xfail(strict=False)
    # ------------------------------------------------------------------

    @pytest.mark.xfail(
        strict=False,
        reason="POST /api/v1/sales/leads/{lead_id}/score 未实现：线索评分走 calculate-priority",
    )
    def test_lead_score_endpoint(self, client: TestClient, auth_headers):
        """测试：线索评分旧端点（待实现）"""
        lead = _create_lead(client, auth_headers)
        response = client.post(
            f"/api/v1/sales/leads/{lead['id']}/score",
            json={
                "lead_id": lead["id"],
                "scoring_criteria": {"budget": 9, "authority": 8, "need": 9, "timeline": 7},
                "total_score": 82,
            },
            headers=auth_headers,
        )
        assert response.status_code in [200, 201]

    @pytest.mark.xfail(
        strict=False,
        reason=(
            "POST /api/v1/sales/leads/{lead_id}/nurturing 未实现："
            "线索培育走 follow-ups / follow-ups/quick"
        ),
    )
    def test_lead_nurturing_endpoint(self, client: TestClient, auth_headers):
        """测试：线索培育旧端点（待实现）"""
        lead = _create_lead(client, auth_headers)
        response = client.post(
            f"/api/v1/sales/leads/{lead['id']}/nurturing",
            json={
                "type": "email",
                "content": "发送产品介绍",
                "date": str(date.today() + timedelta(days=3)),
            },
            headers=auth_headers,
        )
        assert response.status_code in [200, 201]

    @pytest.mark.xfail(
        strict=False,
        reason="/api/v1/sales/win-loss-analysis 未实现：赢输单分析走 /sales/reports/win-loss",
    )
    def test_legacy_win_loss_analysis_endpoint(self, client: TestClient, auth_headers):
        """测试：赢输单分析旧端点（待实现）"""
        response = client.get("/api/v1/sales/win-loss-analysis", headers=auth_headers)
        assert response.status_code == 200

    @pytest.mark.xfail(
        strict=False,
        reason=(
            "/api/v1/sales/conversion-rates 未实现："
            "转化率走 /sales/funnel/conversion-rates 与 /sales/statistics/funnel"
        ),
    )
    def test_legacy_conversion_rates_endpoint(self, client: TestClient, auth_headers):
        """测试：转化率旧端点（待实现）"""
        response = client.get(
            f"/api/v1/sales/conversion-rates?start_date={date.today() - timedelta(days=90)}"
            f"&end_date={date.today()}",
            headers=auth_headers,
        )
        assert response.status_code == 200

    @pytest.mark.xfail(
        strict=False,
        reason="/api/v1/sales/funnel-data 未实现：漏斗数据走 /sales/opportunities/funnel",
    )
    def test_legacy_funnel_data_endpoint(self, client: TestClient, auth_headers):
        """测试：漏斗可视化旧端点（待实现）"""
        response = client.get("/api/v1/sales/funnel-data", headers=auth_headers)
        assert response.status_code == 200
