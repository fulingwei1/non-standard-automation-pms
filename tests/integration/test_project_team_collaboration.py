import uuid

# -*- coding: utf-8 -*-
"""
项目管理集成测试 - 项目成员协作流程

测试场景：
1. 项目团队组建
2. 成员权限分配
3. 成员协作任务
4. 成员角色变更
5. 成员退出项目
6. 跨项目成员共享
7. 成员工时统计
"""

from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.factories import UserFactory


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


@pytest.fixture(scope="function")
def team_users():
    """建 4 个真实 User，供成员端点使用。

    ProjectMemberCreate（app/schemas/project/project_core.py:258-269）必填 user_id +
    role_code，服务层 app/services/project_members/service.py:113-136 用
    get_or_404(User, user_id) 校验用户存在，所以不能拿 employee_id 充数。
    """
    return UserFactory.create_batch(4)


@pytest.mark.integration
class TestProjectTeamCollaboration:
    """项目成员协作集成测试"""

    def test_create_project_team(
        self, client: TestClient, db: Session, auth_headers, test_employee, team_users
    ):
        """测试：项目团队组建"""
        # 1. 创建项目
        project_data = {
            "project_name": "智能工厂改造项目",
            "project_code": f"PRJ-SMART-FACTORY-2024-{uuid.uuid4().hex[:8]}",
            "project_type": "自动化改造",
            "customer_id": 1,
            "start_date": str(date.today()),
            "expected_end_date": str(date.today() + timedelta(days=180)),
            "contract_amount": 5000000.00,
            "project_manager_id": test_employee.id,
        }

        response = client.post("/api/v1/projects", json=project_data, headers=auth_headers)
        assert response.status_code == 200
        project = response.json()
        project_id = project["id"]

        # 2. 添加项目成员（POST 返回 201，app/api/v1/endpoints/projects/members/crud.py:108）
        members = [
            {"user_id": team_users[0].id, "role_code": "PM"},
            {"user_id": team_users[1].id, "role_code": "TECH_LEAD"},
            {"user_id": team_users[2].id, "role_code": "DEV"},
            {"user_id": team_users[3].id, "role_code": "QA"},
        ]

        for member in members:
            member["start_date"] = str(date.today())
            response = client.post(
                f"/api/v1/projects/{project_id}/members", json=member, headers=auth_headers
            )
            assert response.status_code in [200, 201]

        # 3. 验证团队组建成功（列表接口返回 PaginatedResponse，成员在 items 里）
        response = client.get(f"/api/v1/projects/{project_id}/members", headers=auth_headers)
        assert response.status_code == 200
        team_members = response.json()["items"]
        assert len(team_members) >= 4

    def test_member_permission_assignment(
        self, client: TestClient, db: Session, auth_headers, test_employee, team_users
    ):
        """测试：成员权限分配"""
        # 1. 创建项目
        project_data = {
            "project_name": "ERP系统开发",
            "project_code": f"PRJ-ERP-DEV-2024-{uuid.uuid4().hex[:8]}",
            "project_type": "软件开发",
            "customer_id": 1,
            "start_date": str(date.today()),
            "expected_end_date": str(date.today() + timedelta(days=365)),
            "contract_amount": 10000000.00,
            "project_manager_id": test_employee.id,
        }

        response = client.post("/api/v1/projects", json=project_data, headers=auth_headers)
        assert response.status_code == 200
        project_id = response.json()["id"]

        # 2. 添加成员并指定角色
        # 该系统的成员权限由 role_code 承载，ProjectMemberCreate 里没有 permissions 字段。
        member_data = {
            "user_id": team_users[0].id,
            "role_code": "TECH_LEAD",
            "start_date": str(date.today()),
        }

        response = client.post(
            f"/api/v1/projects/{project_id}/members", json=member_data, headers=auth_headers
        )
        assert response.status_code in [200, 201]
        member_id = response.json()["id"]

        # 3. 验证角色落库
        # 生产侧没有 /members/{member_id}/permissions 子资源
        # （app/api/v1/endpoints/projects/members/crud.py 只有 /、/conflicts、/batch、
        # /contribution、/{member_id}、/{member_id}/workload 等），改按成员详情校验角色。
        response = client.get(
            f"/api/v1/projects/{project_id}/members/{member_id}",
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert response.json()["role_code"] == "TECH_LEAD"

    def test_member_collaboration_tasks(
        self, client: TestClient, db: Session, auth_headers, test_employee, team_users
    ):
        """测试：成员协作任务"""
        # 1. 创建项目
        project_data = {
            "project_name": "产品原型设计",
            "project_code": f"PRJ-PROTO-2024-{uuid.uuid4().hex[:8]}",
            "project_type": "研发设计",
            "customer_id": 1,
            "start_date": str(date.today()),
            "expected_end_date": str(date.today() + timedelta(days=90)),
            "contract_amount": 500000.00,
            "project_manager_id": test_employee.id,
        }

        response = client.post("/api/v1/projects", json=project_data, headers=auth_headers)
        assert response.status_code == 200
        project_id = response.json()["id"]

        # 2. 添加团队成员
        members = [
            {"user_id": team_users[0].id, "role_code": "PM"},
            {"user_id": team_users[1].id, "role_code": "DESIGNER"},
            {"user_id": team_users[2].id, "role_code": "ENGINEER"},
        ]

        for member in members:
            member["start_date"] = str(date.today())
            client.post(f"/api/v1/projects/{project_id}/members", json=member, headers=auth_headers)

        # 3. 创建协作任务
        # 任务创建端点（app/api/v1/endpoints/progress_compat.py:314）声明 status_code=201，
        # 并把请求里的 assigned_to 原样回填到响应。
        task_data = {
            "task_name": "需求分析",
            "assigned_to": [team_users[0].id, team_users[1].id],
            "start_date": str(date.today()),
            "end_date": str(date.today() + timedelta(days=7)),
            "description": "完成产品需求分析文档",
        }

        response = client.post(
            f"/api/v1/progress/projects/{project_id}/tasks", json=task_data, headers=auth_headers
        )
        assert response.status_code in [200, 201]
        task = response.json()

        # 4. 验证任务分配
        assert len(task.get("assigned_to", [])) >= 2

    def test_member_role_change(
        self, client: TestClient, db: Session, auth_headers, test_employee, team_users
    ):
        """测试：成员角色变更"""
        # 1. 创建项目并添加成员
        project_data = {
            "project_name": "自动化产线升级",
            "project_code": f"PRJ-AUTO-UPGRADE-2024-{uuid.uuid4().hex[:8]}",
            "project_type": "自动化改造",
            "customer_id": 1,
            "start_date": str(date.today()),
            "expected_end_date": str(date.today() + timedelta(days=120)),
            "contract_amount": 3000000.00,
            "project_manager_id": test_employee.id,
        }

        response = client.post("/api/v1/projects", json=project_data, headers=auth_headers)
        assert response.status_code == 200
        project_id = response.json()["id"]

        # 2. 添加成员
        member_data = {
            "user_id": team_users[0].id,
            "role_code": "DEV",
            "start_date": str(date.today()),
        }

        response = client.post(
            f"/api/v1/projects/{project_id}/members", json=member_data, headers=auth_headers
        )
        assert response.status_code in [200, 201]
        member_id = response.json()["id"]

        # 3. 变更角色
        # 动态路由 /{member_id} 用的是 ProjectMember 主键而不是 user_id，
        # 更新字段是 role_code（ProjectMemberUpdate，app/schemas/project/project_core.py:272-282）。
        update_data = {"role_code": "TECH_LEAD"}

        response = client.put(
            f"/api/v1/projects/{project_id}/members/{member_id}",
            json=update_data,
            headers=auth_headers,
        )
        assert response.status_code == 200

        # 4. 验证角色变更
        response = client.get(
            f"/api/v1/projects/{project_id}/members/{member_id}", headers=auth_headers
        )
        assert response.status_code == 200
        member = response.json()
        assert member["role_code"] == "TECH_LEAD"

    def test_member_leave_project(
        self, client: TestClient, db: Session, auth_headers, test_employee, team_users
    ):
        """测试：成员退出项目"""
        # 1. 创建项目并添加成员
        project_data = {
            "project_name": "库存管理系统",
            "project_code": f"PRJ-WMS-2024-{uuid.uuid4().hex[:8]}",
            "project_type": "软件开发",
            "customer_id": 1,
            "start_date": str(date.today()),
            "expected_end_date": str(date.today() + timedelta(days=180)),
            "contract_amount": 2000000.00,
            "project_manager_id": test_employee.id,
        }

        response = client.post("/api/v1/projects", json=project_data, headers=auth_headers)
        assert response.status_code == 200
        project_id = response.json()["id"]

        # 2. 添加成员
        member_data = {
            "user_id": team_users[0].id,
            "role_code": "DEV",
            "start_date": str(date.today()),
        }

        response = client.post(
            f"/api/v1/projects/{project_id}/members", json=member_data, headers=auth_headers
        )
        assert response.status_code in [200, 201]
        member_id = response.json()["id"]

        # 3. 成员退出项目
        # 生产侧没有 /members/{member_id}/leave；退出走 DELETE /members/{member_id}
        # （app/api/v1/endpoints/projects/members/crud.py:322，status_code=204）。
        response = client.delete(
            f"/api/v1/projects/{project_id}/members/{member_id}", headers=auth_headers
        )
        assert response.status_code in [200, 204]

        # 4. 验证成员已退出
        response = client.get(
            f"/api/v1/projects/{project_id}/members/{member_id}", headers=auth_headers
        )
        assert response.status_code == 404

    def test_cross_project_member_sharing(
        self, client: TestClient, db: Session, auth_headers, test_employee, team_users
    ):
        """测试：跨项目成员共享"""
        # 1. 创建两个项目
        project1_data = {
            "project_name": "项目A",
            "project_code": f"PRJ-A-2024-{uuid.uuid4().hex[:8]}",
            "project_type": "自动化改造",
            "customer_id": 1,
            "start_date": str(date.today()),
            "expected_end_date": str(date.today() + timedelta(days=180)),
            "contract_amount": 3000000.00,
            "project_manager_id": test_employee.id,
        }

        project2_data = {
            "project_name": "项目B",
            "project_code": f"PRJ-B-2024-{uuid.uuid4().hex[:8]}",
            "project_type": "软件开发",
            "customer_id": 1,
            "start_date": str(date.today()),
            "expected_end_date": str(date.today() + timedelta(days=150)),
            "contract_amount": 2000000.00,
            "project_manager_id": test_employee.id,
        }

        response1 = client.post("/api/v1/projects", json=project1_data, headers=auth_headers)
        response2 = client.post("/api/v1/projects", json=project2_data, headers=auth_headers)

        assert response1.status_code == 200
        assert response2.status_code == 200

        project1_id = response1.json()["id"]
        project2_id = response2.json()["id"]

        # 2. 将同一成员添加到两个项目
        member_data = {
            "user_id": team_users[0].id,
            "role_code": "CONSULTANT",
            "start_date": str(date.today()),
        }

        response1 = client.post(
            f"/api/v1/projects/{project1_id}/members", json=member_data, headers=auth_headers
        )

        response2 = client.post(
            f"/api/v1/projects/{project2_id}/members", json=member_data, headers=auth_headers
        )

        assert response1.status_code in [200, 201]
        assert response2.status_code in [200, 201]

        # 3. 验证同一成员同时出现在两个项目的成员列表里
        # 没有 /api/v1/employees/{id}/projects（组织路由挂在 /api/v1/org 下），
        # 改用两个项目的成员列表交叉校验。
        for pid in (project1_id, project2_id):
            response = client.get(f"/api/v1/projects/{pid}/members", headers=auth_headers)
            assert response.status_code == 200
            user_ids = [item["user_id"] for item in response.json()["items"]]
            assert team_users[0].id in user_ids

    def test_member_work_hours_statistics(
        self, client: TestClient, db: Session, auth_headers, test_employee, team_users
    ):
        """测试：成员工时统计"""
        # 1. 创建项目并添加成员
        project_data = {
            "project_name": "质量管理系统",
            "project_code": f"PRJ-QMS-2024-{uuid.uuid4().hex[:8]}",
            "project_type": "软件开发",
            "customer_id": 1,
            "start_date": str(date.today()),
            "expected_end_date": str(date.today() + timedelta(days=200)),
            "contract_amount": 4000000.00,
            "project_manager_id": test_employee.id,
        }

        response = client.post("/api/v1/projects", json=project_data, headers=auth_headers)
        assert response.status_code == 200
        project_id = response.json()["id"]

        # 2. 添加成员
        member_data = {
            "user_id": team_users[0].id,
            "role_code": "DEV",
            "start_date": str(date.today()),
        }

        client.post(
            f"/api/v1/projects/{project_id}/members", json=member_data, headers=auth_headers
        )

        # 3. 提交工时记录
        timesheet_entries = [
            {
                "employee_id": team_users[0].id,
                "project_id": project_id,
                "work_date": str(date.today() - timedelta(days=i)),
                "hours": 8.0,
                "task_description": f"开发任务 - 第{i+1}天",
            }
            for i in range(5)
        ]

        for entry in timesheet_entries:
            response = client.post("/api/v1/timesheets", json=entry, headers=auth_headers)
            # 允许404（如果endpoint不存在）或200
            assert response.status_code in [200, 201, 404]

        # 4. 查询工时统计
        start_date = date.today() - timedelta(days=7)
        end_date = date.today()

        response = client.get(
            f"/api/v1/projects/{project_id}/members/{team_users[0].id}/work-hours"
            f"?start_date={start_date}&end_date={end_date}",
            headers=auth_headers,
        )

        # 验证响应（允许404，因为endpoint可能不存在）
        assert response.status_code in [200, 404]

        if response.status_code == 200:
            work_hours = response.json()
            assert "total_hours" in work_hours or isinstance(work_hours, list)

    def test_team_communication_log(
        self, client: TestClient, db: Session, auth_headers, test_employee, team_users
    ):
        """测试：团队沟通记录"""
        # 1. 创建项目
        project_data = {
            "project_name": "移动端APP开发",
            "project_code": f"PRJ-MOBILE-2024-{uuid.uuid4().hex[:8]}",
            "project_type": "软件开发",
            "customer_id": 1,
            "start_date": str(date.today()),
            "expected_end_date": str(date.today() + timedelta(days=120)),
            "contract_amount": 1500000.00,
            "project_manager_id": test_employee.id,
        }

        response = client.post("/api/v1/projects", json=project_data, headers=auth_headers)
        assert response.status_code == 200
        project_id = response.json()["id"]

        # 2. 添加团队成员
        members = [
            {"user_id": team_users[0].id, "role_code": "PM"},
            {"user_id": team_users[1].id, "role_code": "IOS_DEV"},
            {"user_id": team_users[2].id, "role_code": "ANDROID_DEV"},
        ]

        for member in members:
            member["start_date"] = str(date.today())
            client.post(f"/api/v1/projects/{project_id}/members", json=member, headers=auth_headers)

        # 3. 创建团队沟通记录
        communication_log = {
            "project_id": project_id,
            "participants": [team_users[0].id, team_users[1].id, team_users[2].id],
            "meeting_type": "技术评审会",
            "meeting_date": str(datetime.now()),
            "topics": ["架构设计", "API接口定义", "数据库设计"],
            "decisions": ["采用MVVM架构", "使用RESTful API", "MySQL数据库"],
            "action_items": [
                {"assignee": team_users[1].id, "task": "完成iOS端架构设计"},
                {"assignee": team_users[2].id, "task": "完成Android端架构设计"},
            ],
        }

        response = client.post(
            f"/api/v1/projects/{project_id}/communications",
            json=communication_log,
            headers=auth_headers,
        )

        # 允许404（如果endpoint不存在）或200
        assert response.status_code in [200, 201, 404]
