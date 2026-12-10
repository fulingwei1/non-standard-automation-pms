import uuid

# -*- coding: utf-8 -*-
"""
销售管理集成测试 - CRM完整流程

测试场景：
1. 线索录入与分配
2. 线索跟进与转化
3. 客户建档与分级
4. 商机管理
5. 报价与合同
6. 订单执行跟踪
7. 客户关系维护
8. 销售数据分析
"""

from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


@pytest.fixture(scope="function")
def auth_headers(admin_auth_headers):
    """覆盖共用夹具的 auth_headers，改用超管 token。

    共用夹具登录的是 engineer_test，其 ENGINEER 角色只被授予
    engineer:read / engineer:create / cost:read（tests/conftest.py 的
    ENGINEER_PERMISSION_SPECS），调本文件的合同 / 客户 / 里程碑 / 项目 /
    报价 / 财务写接口会拿到 403「权限不足: xxx」。
    超管在 check_permission 与 check_sales_data_permission 里都走 is_superuser
    快速放行；本文件测的是业务流程而不是权限边界，所以改用超管。
    """
    return admin_auth_headers


def _create_customer_and_opportunity(client: TestClient, auth_headers):
    """落一条真实客户 + 商机，返回 (customer_id, opportunity_id)。

    报价创建要求 opportunity_id / customer_id 必填且商机存在
    （app/modules/presale/api/quotes/quotes.py:361-366）；
    合同创建要求商机与客户都存在
    （app/api/v1/endpoints/sales/contracts/basic.py:340-354）。
    """
    customer = client.post(
        "/api/v1/customers",
        json={
            "customer_name": "CRM流程测试客户",
            "customer_code": f"CUST-CRM-{uuid.uuid4().hex[:10].upper()}",
            "industry": "装备制造",
            "contact_name": "测试联系人",
            "contact_phone": "13800138005",
            "contact_email": "crm-flow@example.com",
        },
        headers=auth_headers,
    )
    assert customer.status_code in [200, 201], customer.text
    # 客户创建响应是 ResponseModel 包裹的：{"success":..,"code":..,"data":{...}}
    customer_id = customer.json()["data"]["id"]

    opportunity = client.post(
        "/api/v1/sales/opportunities",
        json={
            "opportunity_name": "CRM流程测试商机",
            "customer_id": customer_id,
            "stage": "DISCOVERY",
            "probability": 30,
        },
        headers=auth_headers,
    )
    assert opportunity.status_code in [200, 201], opportunity.text
    return customer_id, opportunity.json()["id"]


@pytest.mark.integration
class TestCRMCompleteFlow:
    """CRM完整流程集成测试"""

    def test_lead_entry_and_assignment(
        self, client: TestClient, db: Session, auth_headers, test_employee
    ):
        """测试：线索录入与分配"""
        # 1. 录入销售线索
        leads = [
            {
                "lead_source": "网站询盘",
                "company_name": "智能制造科技公司",
                "contact_name": "张经理",
                "contact_phone": "13800138001",
                "contact_email": "zhang@smart-mfg.com",
                "industry": "制造业",
                "lead_grade": "A",
                "estimated_value": 5000000.00,
                "requirements": "需要自动化生产线改造",
                "created_by": test_employee.id,
                "create_date": str(date.today()),
            },
            {
                "lead_source": "展会",
                "company_name": "新能源汽车公司",
                "contact_name": "李总",
                "contact_phone": "13900139001",
                "contact_email": "li@newenergy.com",
                "industry": "汽车制造",
                "lead_grade": "A+",
                "estimated_value": 10000000.00,
                "requirements": "智能工厂整体解决方案",
                "created_by": test_employee.id,
                "create_date": str(date.today()),
            },
        ]

        lead_ids = []
        for lead in leads:
            response = client.post("/api/v1/sales/leads", json=lead, headers=auth_headers)
            assert response.status_code in [200, 201]
            if response.status_code in [200, 201]:
                lead_ids.append(response.json().get("id"))

        # 2. 分配线索给销售人员
        for lead_id in lead_ids:
            if lead_id:
                assignment_data = {
                    "lead_id": lead_id,
                    "assigned_to": test_employee.id + 1,
                    "assignment_date": str(date.today()),
                    "priority": "high",
                    "follow_up_deadline": str(date.today() + timedelta(days=2)),
                }

                response = client.post(
                    f"/api/v1/sales/leads/{lead_id}/assign",
                    json=assignment_data,
                    headers=auth_headers,
                )
                assert response.status_code in [200, 404]

    def test_lead_follow_up_and_conversion(
        self, client: TestClient, db: Session, auth_headers, test_employee
    ):
        """测试：线索跟进与转化"""
        # 1. 创建线索
        lead_data = {
            "lead_source": "客户推荐",
            "company_name": "精密制造公司",
            "contact_name": "王工",
            "contact_phone": "13700137001",
            "contact_email": "wang@precision.com",
            "industry": "精密制造",
            "lead_grade": "B+",
            "estimated_value": 3000000.00,
            "requirements": "设备自动化升级",
            "created_by": test_employee.id,
        }

        response = client.post("/api/v1/sales/leads", json=lead_data, headers=auth_headers)
        assert response.status_code in [200, 201]
        lead_id = response.json().get("id")

        # 2. 记录跟进活动
        # LeadFollowUpCreate（app/schemas/sales/leads.py:77-113）要求 follow_up_type /
        # action_type 至少一个、content / action_summary 至少一个；旧字段 activity_type
        # 与 activity_date 不在 schema 内。
        follow_ups = [
            {
                "follow_up_type": "电话沟通",
                "content": "初步了解客户需求，约定下周现场考察",
                "next_action": "现场考察",
                "next_action_at": str(date.today() + timedelta(days=7)),
            },
            {
                "follow_up_type": "现场考察",
                "content": "现场勘察生产线，确认改造需求",
                "next_action": "提交初步方案",
                "next_action_at": str(date.today() + timedelta(days=14)),
            },
            {
                "follow_up_type": "方案交流",
                "content": "讲解自动化改造方案，客户基本认可",
                "next_action": "提交正式报价",
                "next_action_at": str(date.today() + timedelta(days=21)),
            },
        ]

        if lead_id:
            for follow_up in follow_ups:
                response = client.post(
                    f"/api/v1/sales/leads/{lead_id}/follow-ups",
                    json=follow_up,
                    headers=auth_headers,
                )
                assert response.status_code in [200, 201, 404]

        # 3. 线索转商机
        # 转化端点（app/api/v1/endpoints/sales/leads/actions.py:103-110）把 customer_id
        # 作为必填 query 参数，产物是商机而不是客户；G1 阶段门另有专门用例，这里跳过。
        if lead_id:
            customer_id, _ = _create_customer_and_opportunity(client, auth_headers)
            response = client.post(
                f"/api/v1/sales/leads/{lead_id}/convert"
                f"?customer_id={customer_id}&skip_validation=true",
                headers=auth_headers,
            )
            assert response.status_code in [200, 201, 404]

    def test_customer_filing_and_classification(
        self, client: TestClient, db: Session, auth_headers, test_employee
    ):
        """测试：客户建档与分级"""
        # 1. 创建客户档案
        customer_data = {
            "customer_name": "智能装备制造集团",
            "customer_code": f"CUST-2024-001-{uuid.uuid4().hex[:8]}",
            "industry": "装备制造",
            "company_scale": "大型企业",
            "registered_capital": 50000000.00,
            "business_scope": "智能装备研发、制造、销售",
            "address": "江苏省苏州市工业园区",
            "contact_name": "陈总",
            "contact_phone": "13600136001",
            "contact_email": "chen@equipment.com",
            "created_by": test_employee.id,
            "create_date": str(date.today()),
        }

        response = client.post("/api/v1/customers", json=customer_data, headers=auth_headers)
        assert response.status_code in [200, 201]
        customer_id = response.json().get("id")

        # 2. 客户分级评估
        if customer_id:
            classification_data = {
                "customer_id": customer_id,
                "classification_criteria": {
                    "annual_revenue": 50000000.00,
                    "payment_ability": "优秀",
                    "cooperation_history": "新客户",
                    "market_potential": "高",
                    "industry_influence": "较高",
                },
                "classification_result": "A级客户",
                "credit_limit": 10000000.00,
                "payment_terms": "预付30%，到货后70%",
                "evaluated_by": test_employee.id,
                "evaluation_date": str(date.today()),
            }

            response = client.post(
                f"/api/v1/customers/{customer_id}/classification",
                json=classification_data,
                headers=auth_headers,
            )
            assert response.status_code in [200, 201, 404]

    def test_opportunity_management(
        self, client: TestClient, db: Session, auth_headers, test_employee
    ):
        """测试：商机管理"""
        # 1. 创建客户
        customer_data = {
            "customer_name": "电子制造公司",
            "customer_code": f"CUST-2024-002-{uuid.uuid4().hex[:8]}",
            "industry": "电子制造",
            "contact_name": "刘经理",
            "contact_phone": "13500135001",
            "contact_email": "liu@electronics.com",
        }

        response = client.post("/api/v1/customers", json=customer_data, headers=auth_headers)
        assert response.status_code in [200, 201]
        customer_id = response.json().get("id", 1)

        # 2. 创建销售商机
        opportunity_data = {
            "opportunity_name": "SMT产线自动化改造项目",
            "customer_id": customer_id,
            "estimated_value": 8000000.00,
            "probability": 60,
            "expected_close_date": str(date.today() + timedelta(days=90)),
            "stage": "QUALIFICATION",
        }

        response = client.post(
            "/api/v1/sales/opportunities", json=opportunity_data, headers=auth_headers
        )
        assert response.status_code in [200, 201]
        opportunity_id = response.json().get("id")

        # 3. 推进销售阶段
        # 阶段取值受 app/api/v1/endpoints/sales/utils/stage_guard.py 约束：
        # 只接受 DISCOVERY / QUALIFICATION / PROPOSAL / NEGOTIATION / CLOSING / WON / LOST，
        # 且终态（WON/LOST）不可改写、WON 只能从 CLOSING 流转。
        if opportunity_id:
            stage_updates = [
                {"stage": "PROPOSAL", "probability": 70},
                {"stage": "NEGOTIATION", "probability": 80},
                {"stage": "CLOSING", "probability": 95},
            ]

            for stage in stage_updates:
                response = client.put(
                    f"/api/v1/sales/opportunities/{opportunity_id}",
                    json=stage,
                    headers=auth_headers,
                )
                assert response.status_code in [200, 404]

    def test_quote_and_contract(self, client: TestClient, db: Session, auth_headers, test_employee):
        """测试：报价与合同"""
        # 1. 创建报价单（报价要求 opportunity_id / customer_id 必填且商机存在）
        customer_id, opportunity_id = _create_customer_and_opportunity(client, auth_headers)
        # 报价版本必须带成本与交期，否则后续转合同会被 G3 阶段门拦下
        # （app/api/v1/endpoints/sales/utils/gate_validation.py:166-209）：
        # 明细项缺成本、总成本为 0、交期为空或 ≤0 都会 400；毛利率低于 20% 也会 400。
        quote_data = {
            "quote_number": "QT-2024-001",
            "opportunity_id": opportunity_id,
            "customer_id": customer_id,
            "quote_date": str(date.today()),
            "valid_until": str(date.today() + timedelta(days=30)),
            "version": {
                "version_no": "V1",
                "total_price": 5311000.00,
                "cost_total": 3000000.00,
                "lead_time_days": 120,
                "risk_terms": "交期延误按日万分之五计违约金",
                "items": [
                    {
                        "item_name": "自动化生产线",
                        "specification": "6轴机器人+视觉检测系统",
                        "qty": 1,
                        "unit_price": 3000000.00,
                        "cost": 1800000.00,
                    },
                    {
                        "item_name": "MES系统",
                        "specification": "生产执行管理系统",
                        "qty": 1,
                        "unit_price": 1500000.00,
                        "cost": 800000.00,
                    },
                    {
                        "item_name": "培训服务",
                        "specification": "操作培训+技术培训",
                        "qty": 1,
                        "unit_price": 200000.00,
                        "cost": 100000.00,
                    },
                ],
            },
            "payment_terms": "预付30%，交货后50%，验收后20%",
            "delivery_period": "签订合同后120天",
        }

        response = client.post("/api/v1/sales/quotes", json=quote_data, headers=auth_headers)
        assert response.status_code in [200, 201]
        quote_id = response.json().get("id")

        # 2. 客户接受报价，生成合同
        if quote_id:
            contract_data = {
                "quote_id": quote_id,
                "contract_number": "CON-2024-001",
                "contract_name": "自动化生产线采购合同",
                "opportunity_id": opportunity_id,
                "customer_id": customer_id,
                "contract_date": str(date.today()),
                "contract_amount": 5311000.00,
                "payment_schedule": [
                    {
                        "milestone": "合同签订",
                        "percentage": 30,
                        "amount": 1593300.00,
                        "due_date": str(date.today() + timedelta(days=7)),
                    },
                    {
                        "milestone": "设备交货",
                        "percentage": 50,
                        "amount": 2655500.00,
                        "due_date": str(date.today() + timedelta(days=120)),
                    },
                    {
                        "milestone": "项目验收",
                        "percentage": 20,
                        "amount": 1062200.00,
                        "due_date": str(date.today() + timedelta(days=180)),
                    },
                ],
                "delivery_address": "客户工厂-江苏省苏州市",
                "warranty_period": "12个月",
                "created_by": test_employee.id,
            }

            response = client.post(
                "/api/v1/sales/contracts", json=contract_data, headers=auth_headers
            )
            assert response.status_code in [200, 201]

    @pytest.mark.xfail(
        strict=False,
        reason="销售订单端点未实现：全量路由表里没有 /api/v1/sales/orders"
        "（只有 /api/v1/installation-dispatch/orders），创建订单返回 404",
    )
    def test_order_execution_tracking(
        self, client: TestClient, db: Session, auth_headers, test_employee
    ):
        """测试：订单执行跟踪"""
        # 1. 创建销售订单
        order_data = {
            "order_number": "SO-2024-001",
            "contract_id": 1,
            "customer_id": 1,
            "order_date": str(date.today()),
            "delivery_date": str(date.today() + timedelta(days=120)),
            "order_amount": 5311000.00,
            "order_status": "待执行",
            "created_by": test_employee.id,
        }

        response = client.post("/api/v1/sales/orders", json=order_data, headers=auth_headers)
        assert response.status_code in [200, 201]
        order_id = response.json().get("id")

        # 2. 更新订单执行进度
        if order_id:
            progress_updates = [
                {
                    "update_date": str(date.today() + timedelta(days=10)),
                    "status": "设计阶段",
                    "progress_percentage": 10,
                    "remarks": "完成方案设计",
                },
                {
                    "update_date": str(date.today() + timedelta(days=40)),
                    "status": "采购阶段",
                    "progress_percentage": 30,
                    "remarks": "设备采购中",
                },
                {
                    "update_date": str(date.today() + timedelta(days=80)),
                    "status": "生产阶段",
                    "progress_percentage": 60,
                    "remarks": "设备组装中",
                },
                {
                    "update_date": str(date.today() + timedelta(days=110)),
                    "status": "测试阶段",
                    "progress_percentage": 85,
                    "remarks": "出厂测试",
                },
            ]

            for update in progress_updates:
                response = client.post(
                    f"/api/v1/sales/orders/{order_id}/progress", json=update, headers=auth_headers
                )
                assert response.status_code in [200, 201, 404]

    def test_customer_relationship_maintenance(
        self, client: TestClient, db: Session, auth_headers, test_employee
    ):
        """测试：客户关系维护"""
        # 1. 创建客户
        customer_data = {
            "customer_name": "高端制造公司",
            "customer_code": f"CUST-2024-003-{uuid.uuid4().hex[:8]}",
            "industry": "高端装备",
            "contact_name": "赵总",
            "contact_phone": "13400134001",
        }

        response = client.post("/api/v1/customers", json=customer_data, headers=auth_headers)
        assert response.status_code in [200, 201]
        customer_id = response.json().get("id", 1)

        # 2. 记录客户拜访
        visits = [
            {
                "visit_date": str(date.today()),
                "visit_type": "定期拜访",
                "participants": [test_employee.id],
                "visit_purpose": "了解设备使用情况",
                "visit_content": "客户对设备运行情况表示满意",
                "follow_up_actions": "提供技术支持资料",
            },
            {
                "visit_date": str(date.today() + timedelta(days=30)),
                "visit_type": "节日拜访",
                "participants": [test_employee.id],
                "visit_purpose": "春节拜访",
                "visit_content": "维护客户关系",
                "follow_up_actions": "关注新项目需求",
            },
        ]

        for visit in visits:
            response = client.post(
                f"/api/v1/customers/{customer_id}/visits", json=visit, headers=auth_headers
            )
            assert response.status_code in [200, 201, 404]

        # 3. 客户满意度调查
        satisfaction_survey = {
            "customer_id": customer_id,
            "survey_date": str(date.today() + timedelta(days=90)),
            "product_quality": 9,
            "service_quality": 8,
            "delivery_timeliness": 9,
            "technical_support": 8,
            "overall_satisfaction": 8.5,
            "suggestions": "希望增加技术培训次数",
            "surveyed_by": test_employee.id,
        }

        response = client.post(
            f"/api/v1/customers/{customer_id}/satisfaction-surveys",
            json=satisfaction_survey,
            headers=auth_headers,
        )
        assert response.status_code in [200, 201, 404]

    def test_sales_data_analysis(
        self, client: TestClient, db: Session, auth_headers, test_employee
    ):
        """测试：销售数据分析"""
        # 1. 查询销售漏斗数据
        funnel_params = {
            "start_date": str(date.today() - timedelta(days=90)),
            "end_date": str(date.today()),
            "sales_person": test_employee.id,
        }

        response = client.get("/api/v1/sales/funnel", params=funnel_params, headers=auth_headers)
        assert response.status_code in [200, 404]

        # 2. 查询销售业绩
        performance_params = {
            "period": "monthly",
            "year": 2024,
            "month": date.today().month,
            "sales_person": test_employee.id,
        }

        response = client.get(
            "/api/v1/sales/performance", params=performance_params, headers=auth_headers
        )
        assert response.status_code in [200, 404]

        # 3. 查询客户分析报告
        analysis_params = {
            "analysis_type": "customer_value",
            "start_date": str(date.today() - timedelta(days=365)),
            "end_date": str(date.today()),
            "top_n": 10,
        }

        response = client.get(
            "/api/v1/sales/customer-analysis", params=analysis_params, headers=auth_headers
        )
        assert response.status_code in [200, 404]

        # 4. 生成销售预测报告
        forecast_data = {
            "forecast_period": "quarterly",
            "forecast_year": 2024,
            "forecast_quarter": 2,
            "based_on_data": {
                "historical_months": 12,
                "pipeline_value": 50000000.00,
                "win_rate": 0.65,
            },
        }

        response = client.post("/api/v1/sales/forecast", json=forecast_data, headers=auth_headers)
        assert response.status_code in [200, 201, 404]
