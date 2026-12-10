# -*- coding: utf-8 -*-
"""
API端点权限集成测试

测试目标：
1. 测试不同角色访问相同API的权限差异
   - 管理员应该可以访问所有端点
   - PM可以访问项目相关端点但不能访问用户管理
   - 工程师只能访问受限端点
2. 测试数据范围过滤是否生效
   - PM只能看到负责的项目
   - 销售只能看到自己的商机
3. 生成详细测试报告
"""

import json
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Tuple

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import get_password_hash
from app.models.project import Customer, Project, ProjectMember
from app.models.tenant import Tenant
from app.models.user import ApiPermission, Role, RoleApiPermission, User, UserRole
from tests.integration.api_test_helper import APITestHelper


class PermissionTestReport:
    """测试报告生成器"""

    def __init__(self):
        self.test_results: List[Dict[str, Any]] = []
        self.summary = {
            "total": 0,
            "passed": 0,
            "failed": 0,
            "skipped": 0,
            "by_role": {},
            "by_endpoint": {},
        }

    def add_result(
        self,
        test_name: str,
        role: str,
        endpoint: str,
        method: str,
        expected_status: int,
        actual_status: int,
        passed: bool,
        message: str = "",
    ):
        """添加测试结果"""
        result = {
            "test_name": test_name,
            "role": role,
            "endpoint": endpoint,
            "method": method,
            "expected_status": expected_status,
            "actual_status": actual_status,
            "passed": passed,
            "message": message,
            "timestamp": datetime.now().isoformat(),
        }
        self.test_results.append(result)

        # 更新统计
        self.summary["total"] += 1
        if passed:
            self.summary["passed"] += 1
        else:
            self.summary["failed"] += 1

        # 按角色统计
        if role not in self.summary["by_role"]:
            self.summary["by_role"][role] = {"total": 0, "passed": 0, "failed": 0}
        self.summary["by_role"][role]["total"] += 1
        if passed:
            self.summary["by_role"][role]["passed"] += 1
        else:
            self.summary["by_role"][role]["failed"] += 1

        # 按端点统计
        if endpoint not in self.summary["by_endpoint"]:
            self.summary["by_endpoint"][endpoint] = {"total": 0, "passed": 0, "failed": 0}
        self.summary["by_endpoint"][endpoint]["total"] += 1
        if passed:
            self.summary["by_endpoint"][endpoint]["passed"] += 1
        else:
            self.summary["by_endpoint"][endpoint]["failed"] += 1

    def generate_report(self, output_file: str = "api_permission_test_report.md"):
        """生成Markdown格式的测试报告"""
        report_lines = [
            "# API端点权限集成测试报告",
            "",
            f"**生成时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            "## 测试概览",
            "",
            f"- **总测试数**: {self.summary['total']}",
            f"- **通过数**: {self.summary['passed']}",
            f"- **失败数**: {self.summary['failed']}",
            (
                f"- **通过率**: {self.summary['passed'] / self.summary['total'] * 100:.2f}%"
                if self.summary["total"] > 0
                else "- **通过率**: 0%"
            ),
            "",
            "## 按角色统计",
            "",
            "| 角色 | 总数 | 通过 | 失败 | 通过率 |",
            "| --- | --- | --- | --- | --- |",
        ]

        for role, stats in sorted(self.summary["by_role"].items()):
            pass_rate = (
                f"{stats['passed'] / stats['total'] * 100:.2f}%" if stats["total"] > 0 else "0%"
            )
            report_lines.append(
                f"| {role} | {stats['total']} | {stats['passed']} | {stats['failed']} | {pass_rate} |"
            )

        report_lines.extend(
            [
                "",
                "## 按端点统计",
                "",
                "| 端点 | 总数 | 通过 | 失败 | 通过率 |",
                "| --- | --- | --- | --- | --- |",
            ]
        )

        for endpoint, stats in sorted(self.summary["by_endpoint"].items()):
            pass_rate = (
                f"{stats['passed'] / stats['total'] * 100:.2f}%" if stats["total"] > 0 else "0%"
            )
            report_lines.append(
                f"| {endpoint} | {stats['total']} | {stats['passed']} | {stats['failed']} | {pass_rate} |"
            )

        report_lines.extend(
            [
                "",
                "## 详细测试结果",
                "",
                "| 测试名称 | 角色 | 端点 | 方法 | 期望状态码 | 实际状态码 | 结果 | 消息 |",
                "| --- | --- | --- | --- | --- | --- | --- | --- |",
            ]
        )

        for result in self.test_results:
            status_icon = "✅" if result["passed"] else "❌"
            report_lines.append(
                f"| {result['test_name']} | {result['role']} | {result['endpoint']} | "
                f"{result['method']} | {result['expected_status']} | {result['actual_status']} | "
                f"{status_icon} | {result['message']} |"
            )

        report_content = "\n".join(report_lines)

        # 写入报告文件
        output_path = Path(output_file)
        output_path.write_text(report_content, encoding="utf-8")

        return output_path


# 全局测试报告实例
test_report = PermissionTestReport()


@pytest.fixture(scope="function")
def setup_test_users_and_roles(db_session: Session):
    """设置测试用户和角色"""
    # 创建角色
    roles = {
        "admin": Role(
            role_code="ADMIN",
            role_name="系统管理员",
            description="系统管理员，拥有所有权限",
            data_scope="ALL",
            is_system=True,
        ),
        "pm": Role(
            role_code="PM",
            role_name="项目经理",
            description="项目经理，管理项目",
            data_scope="PROJECT",
            is_system=True,
        ),
        "engineer": Role(
            # 独立 role_code：conftest 用内存库 + StaticPool，数据跨用例共享且不回滚，
            # tests/factories.py:340 的 RoleFactory 默认 role_code="ENGINEER"（data_scope=OWN）
            # 会被其他集成测试先建出来，本夹具的 get-or-create（:218-226）会直接复用它、
            # 忽略这里写的 data_scope。单独跑本文件能过、全量跑必失败就是这个原因。
            role_code="PERM_TEST_ENGINEER",
            role_name="工程师",
            description="工程师，参与项目",
            # 本类用例的意图是“参与项目可见”，对应 DataScopeEnum.PROJECT。
            # 生产 filter_projects_by_scope（app/services/data_scope/project_filter.py:220-227）
            # 的 OWN 分支只按 created_by/pm_id 过滤、不含项目成员关系，而同模块
            # get_accessible_project_ids（:101-118）的 OWN 分支却含成员——两处 OWN 语义
            # 不一致，属生产侧数据范围问题，本批只记录不改（改数据范围等于改授权口径）。
            data_scope="PROJECT",
            is_system=True,
        ),
        "sales": Role(
            role_code="SALES",
            role_name="销售",
            description="销售人员，管理商机",
            data_scope="OWN",
            is_system=True,
        ),
    }

    for role in roles.values():
        existing_role = db_session.query(Role).filter(Role.role_code == role.role_code).first()
        if not existing_role:
            db_session.add(role)
    db_session.flush()

    # 刷新角色对象
    for key in roles:
        roles[key] = db_session.query(Role).filter(Role.role_code == roles[key].role_code).first()

    # 创建API权限
    permissions = {
        "user:list": ApiPermission(
            perm_code="user:list",
            perm_name="用户列表",
            module="user",
            action="VIEW",
            is_system=True,
        ),
        "user:create": ApiPermission(
            perm_code="user:create",
            perm_name="创建用户",
            module="user",
            action="CREATE",
            is_system=True,
        ),
        "project:list": ApiPermission(
            perm_code="project:list",
            perm_name="项目列表",
            module="project",
            action="VIEW",
            is_system=True,
        ),
        "project:create": ApiPermission(
            perm_code="project:create",
            perm_name="创建项目",
            module="project",
            action="CREATE",
            is_system=True,
        ),
        "project:detail": ApiPermission(
            perm_code="project:detail",
            perm_name="项目详情",
            module="project",
            action="VIEW",
            is_system=True,
        ),
        "sales:list": ApiPermission(
            perm_code="sales:list",
            perm_name="商机列表",
            module="sales",
            action="VIEW",
            is_system=True,
        ),
        "sales:create": ApiPermission(
            perm_code="sales:create",
            perm_name="创建商机",
            module="sales",
            action="CREATE",
            is_system=True,
        ),
    }

    for perm in permissions.values():
        existing_perm = (
            db_session.query(ApiPermission)
            .filter(ApiPermission.perm_code == perm.perm_code)
            .first()
        )
        if not existing_perm:
            db_session.add(perm)
    db_session.flush()

    # 刷新权限对象
    for key in permissions:
        permissions[key] = (
            db_session.query(ApiPermission)
            .filter(ApiPermission.perm_code == permissions[key].perm_code)
            .first()
        )

    # 分配权限给角色
    # 管理员：所有权限
    for perm_code in permissions:
        existing_rap = (
            db_session.query(RoleApiPermission)
            .filter(
                RoleApiPermission.role_id == roles["admin"].id,
                RoleApiPermission.permission_id == permissions[perm_code].id,
            )
            .first()
        )
        if not existing_rap:
            rap = RoleApiPermission(
                role_id=roles["admin"].id, permission_id=permissions[perm_code].id
            )
            db_session.add(rap)

    # PM：项目相关权限
    for perm_code in ["project:list", "project:create", "project:detail"]:
        existing_rap = (
            db_session.query(RoleApiPermission)
            .filter(
                RoleApiPermission.role_id == roles["pm"].id,
                RoleApiPermission.permission_id == permissions[perm_code].id,
            )
            .first()
        )
        if not existing_rap:
            rap = RoleApiPermission(role_id=roles["pm"].id, permission_id=permissions[perm_code].id)
            db_session.add(rap)

    # 工程师：项目列表和详情
    for perm_code in ["project:list", "project:detail"]:
        existing_rap = (
            db_session.query(RoleApiPermission)
            .filter(
                RoleApiPermission.role_id == roles["engineer"].id,
                RoleApiPermission.permission_id == permissions[perm_code].id,
            )
            .first()
        )
        if not existing_rap:
            rap = RoleApiPermission(
                role_id=roles["engineer"].id, permission_id=permissions[perm_code].id
            )
            db_session.add(rap)

    # 销售：商机权限
    for perm_code in ["sales:list", "sales:create"]:
        existing_rap = (
            db_session.query(RoleApiPermission)
            .filter(
                RoleApiPermission.role_id == roles["sales"].id,
                RoleApiPermission.permission_id == permissions[perm_code].id,
            )
            .first()
        )
        if not existing_rap:
            rap = RoleApiPermission(
                role_id=roles["sales"].id, permission_id=permissions[perm_code].id
            )
            db_session.add(rap)

    db_session.commit()

    # 租户：生产侧 TEN-06 fail-closed，非超管没有 tenant_id 会被中间件直接 403
    # （app/core/middleware/tenant_middleware.py:33-47），而 validate_user_tenant_consistency
    # （app/core/auth.py:86-118）又强制超管 tenant_id 必须为 NULL。
    # 所以只给 pm / engineer / sales 补租户，admin 保持系统级超管。
    tenant = db_session.query(Tenant).order_by(Tenant.id.asc()).first()
    if not tenant:
        tenant = Tenant(tenant_code="DEFAULT", tenant_name="默认测试租户", status="ACTIVE")
        db_session.add(tenant)
        db_session.flush()

    # 创建测试用户
    users = {
        "admin": User(
            username="test_admin",
            password_hash=get_password_hash("admin123"),
            real_name="测试管理员",
            email="admin@test.com",
            is_active=True,
            is_superuser=True,
        ),
        "pm": User(
            username="test_pm",
            password_hash=get_password_hash("pm123"),
            real_name="测试项目经理",
            email="pm@test.com",
            is_active=True,
            is_superuser=False,
        ),
        "engineer": User(
            username="test_engineer",
            password_hash=get_password_hash("engineer123"),
            real_name="测试工程师",
            email="engineer@test.com",
            is_active=True,
            is_superuser=False,
        ),
        "sales": User(
            username="test_sales",
            password_hash=get_password_hash("sales123"),
            real_name="测试销售",
            email="sales@test.com",
            is_active=True,
            is_superuser=False,
        ),
    }

    for user_type, user in users.items():
        if not user.is_superuser:
            user.tenant_id = tenant.id
        existing_user = db_session.query(User).filter(User.username == user.username).first()
        if existing_user:
            if not existing_user.is_superuser:
                existing_user.tenant_id = tenant.id
            users[user_type] = existing_user
        else:
            db_session.add(user)
            db_session.flush()
            users[user_type] = user

    # 分配角色给用户
    for user_type in ["admin", "pm", "engineer", "sales"]:
        existing_user_role = (
            db_session.query(UserRole)
            .filter(
                UserRole.user_id == users[user_type].id,
                UserRole.role_id == roles[user_type].id,
            )
            .first()
        )
        if not existing_user_role:
            user_role = UserRole(user_id=users[user_type].id, role_id=roles[user_type].id)
            db_session.add(user_role)

    db_session.commit()

    # 清理权限缓存
    try:
        from app.services.permission_cache_service import get_permission_cache_service

        cache_service = get_permission_cache_service()
        for user in users.values():
            cache_service.invalidate_user_permissions(user.id)
    except Exception:
        pass

    return users, roles


@pytest.fixture(scope="function")
def setup_test_data(db_session: Session, setup_test_users_and_roles):
    """设置测试数据"""
    users, roles = setup_test_users_and_roles

    # TEN-02 框架级租户过滤（app/core/database/tenant_scope.py）会给所有 ORM SELECT
    # 自动加 tenant_id 条件，夹具建的数据不带 tenant_id 就会被过滤成空列表。
    tenant_id = users["pm"].tenant_id

    # 创建客户
    customer = Customer(
        customer_code=f"CUST-TEST-PERM-{uuid.uuid4().hex[:8]}",
        customer_name="权限测试客户",
        contact_person="联系人",
        contact_phone="13800138000",
        status="ACTIVE",
        tenant_id=tenant_id,
    )
    db_session.add(customer)
    db_session.flush()

    # 创建项目
    projects = {
        "pm_project": Project(
            # 必须每次调用都生成新编码：projects.project_code 有唯一约束，
            # 而 setup_test_users_and_roles 里的角色/权限/用户都是先查后加（幂等），
            # 只有这里直接 add，模块级常量会让第二个用例起撞 UNIQUE 约束。
            project_code=f"PJ-PM-TEST-{uuid.uuid4().hex[:8]}",
            project_name="PM负责的项目",
            customer_id=customer.id,
            customer_name=customer.customer_name,
            stage="S1",
            status="ST01",
            health="H1",
            tenant_id=tenant_id,
            created_by=users["pm"].id,
            pm_id=users["pm"].id,
        ),
        "other_project": Project(
            project_code=f"PJ-OTHER-TEST-{uuid.uuid4().hex[:8]}",
            project_name="其他项目",
            customer_id=customer.id,
            customer_name=customer.customer_name,
            stage="S1",
            status="ST01",
            health="H1",
            tenant_id=tenant_id,
            created_by=users["admin"].id,
        ),
    }

    for project in projects.values():
        db_session.add(project)
    db_session.flush()

    # 添加项目成员
    pm_member = ProjectMember(
        project_id=projects["pm_project"].id,
        user_id=users["pm"].id,
        role_code="PM",
        start_date=date.today(),
        # 同上：TEN-02 会给 ProjectMember 的 SELECT 自动加 tenant_id 条件，
        # 夹具在无请求上下文里建数据（before_flush 不会自动补全），不显式赋值就查不到。
        tenant_id=tenant_id,
    )
    db_session.add(pm_member)

    engineer_member = ProjectMember(
        project_id=projects["pm_project"].id,
        user_id=users["engineer"].id,
        role_code="ENGINEER",
        start_date=date.today(),
        # 同上：TEN-02 会给 ProjectMember 的 SELECT 自动加 tenant_id 条件，
        # 夹具在无请求上下文里建数据（before_flush 不会自动补全），不显式赋值就查不到。
        tenant_id=tenant_id,
    )
    db_session.add(engineer_member)

    db_session.commit()

    return {
        "users": users,
        "roles": roles,
        "customer": customer,
        "projects": projects,
    }


@pytest.mark.integration
class TestUserManagementPermissions:
    """用户管理端点权限测试"""

    def test_admin_can_list_users(self, client: TestClient, setup_test_data):
        """测试管理员可以访问用户列表"""
        helper = APITestHelper(client)
        response = helper.get("/users", username="test_admin", password="admin123")

        passed = response["status_code"] == 200
        test_report.add_result(
            test_name="管理员访问用户列表",
            role="admin",
            endpoint="/users",
            method="GET",
            expected_status=200,
            actual_status=response["status_code"],
            passed=passed,
            message=(
                "管理员应该可以访问用户列表" if passed else f"访问失败: {response.get('text', '')}"
            ),
        )
        assert passed

    def test_pm_cannot_list_users(self, client: TestClient, setup_test_data):
        """测试PM不能访问用户列表"""
        helper = APITestHelper(client)
        response = helper.get("/users", username="test_pm", password="pm123")

        # PM没有user:list权限，应该返回403
        passed = response["status_code"] == 403
        test_report.add_result(
            test_name="PM访问用户列表（应被拒绝）",
            role="pm",
            endpoint="/users",
            method="GET",
            expected_status=403,
            actual_status=response["status_code"],
            passed=passed,
            message=(
                "PM不应该有访问用户列表的权限"
                if passed
                else f"期望403但得到{response['status_code']}"
            ),
        )
        assert passed

    def test_engineer_cannot_list_users(self, client: TestClient, setup_test_data):
        """测试工程师不能访问用户列表"""
        helper = APITestHelper(client)
        response = helper.get("/users", username="test_engineer", password="engineer123")

        passed = response["status_code"] == 403
        test_report.add_result(
            test_name="工程师访问用户列表（应被拒绝）",
            role="engineer",
            endpoint="/users",
            method="GET",
            expected_status=403,
            actual_status=response["status_code"],
            passed=passed,
            message=(
                "工程师不应该有访问用户列表的权限"
                if passed
                else f"期望403但得到{response['status_code']}"
            ),
        )
        assert passed

    def test_admin_can_create_user(self, client: TestClient, setup_test_data):
        """测试管理员可以创建用户"""
        helper = APITestHelper(client)
        user_data = {
            "username": f"new_user_{datetime.now().timestamp()}",
            "password": "password123",
            "real_name": "新用户",
            "email": f"new_user_{datetime.now().timestamp()}@test.com",
        }

        response = helper.post("/users", data=user_data, username="test_admin", password="admin123")

        # 生产侧已改为：系统级超管（tenant_id 为 NULL）不能用 POST /users 创建租户用户，
        # 必须走专门的租户管理接口（app/api/v1/endpoints/users/crud_refactored.py:228-232）。
        # 夹具里的 test_admin 就是系统级超管，所以这里断言新的 400 契约而不是旧的 201。
        passed = response["status_code"] == 400 and "租户" in response.get("text", "")
        test_report.add_result(
            test_name="管理员创建用户",
            role="admin",
            endpoint="/users",
            method="POST",
            expected_status=400,
            actual_status=response["status_code"],
            passed=passed,
            message=(
                "系统级超管应被引导到租户管理接口"
                if passed
                else f"期望400但得到{response['status_code']}: {response.get('text', '')}"
            ),
        )
        assert passed

    def test_pm_cannot_create_user(self, client: TestClient, setup_test_data):
        """测试PM不能创建用户"""
        helper = APITestHelper(client)
        user_data = {
            "username": f"new_user_pm_{datetime.now().timestamp()}",
            "password": "password123",
            "real_name": "PM创建的用户",
            "email": f"new_user_pm_{datetime.now().timestamp()}@test.com",
        }

        response = helper.post("/users", data=user_data, username="test_pm", password="pm123")

        passed = response["status_code"] == 403
        test_report.add_result(
            test_name="PM创建用户（应被拒绝）",
            role="pm",
            endpoint="/users",
            method="POST",
            expected_status=403,
            actual_status=response["status_code"],
            passed=passed,
            message=(
                "PM不应该有创建用户的权限" if passed else f"期望403但得到{response['status_code']}"
            ),
        )
        assert passed


@pytest.mark.integration
class TestProjectManagementPermissions:
    """项目管理端点权限测试"""

    def test_admin_can_list_projects(self, client: TestClient, setup_test_data):
        """测试管理员可以访问所有项目"""
        helper = APITestHelper(client)
        response = helper.get("/projects", username="test_admin", password="admin123")

        passed = response["status_code"] == 200
        test_report.add_result(
            test_name="管理员访问项目列表",
            role="admin",
            endpoint="/projects",
            method="GET",
            expected_status=200,
            actual_status=response["status_code"],
            passed=passed,
            message=(
                "管理员应该可以访问所有项目" if passed else f"访问失败: {response.get('text', '')}"
            ),
        )
        assert passed

    def test_pm_can_list_projects(self, client: TestClient, setup_test_data):
        """测试PM可以访问项目列表"""
        helper = APITestHelper(client)
        # 显式传 sort 绕开项目列表缓存：read_projects（app/api/v1/endpoints/projects/
        # project_crud.py:126-158）只在无任何筛选参数时走缓存，而缓存键只含
        # page/page_size/is_active（app/services/cache_service.py:242-250），不含用户也不含
        # 租户——首个调用者的列表会被缓存 5 分钟返回给所有人。属生产侧跨用户/跨租户
        # 缓存污染，本批只记录不改；这里加 sort 让断言真正检验数据范围过滤本身。
        params = {"sort": "created_at_desc"}
        response = helper.get("/projects", username="test_pm", password="pm123", params=params)

        passed = response["status_code"] == 200
        test_report.add_result(
            test_name="PM访问项目列表",
            role="pm",
            endpoint="/projects",
            method="GET",
            expected_status=200,
            actual_status=response["status_code"],
            passed=passed,
            message="PM应该可以访问项目列表" if passed else f"访问失败: {response.get('text', '')}",
        )
        assert passed

    def test_engineer_can_list_projects(self, client: TestClient, setup_test_data):
        """测试工程师可以访问项目列表"""
        helper = APITestHelper(client)
        # 显式传 sort 绕开项目列表缓存：read_projects（app/api/v1/endpoints/projects/
        # project_crud.py:126-158）只在无任何筛选参数时走缓存，而缓存键只含
        # page/page_size/is_active（app/services/cache_service.py:242-250），不含用户也不含
        # 租户——首个调用者的列表会被缓存 5 分钟返回给所有人。属生产侧跨用户/跨租户
        # 缓存污染，本批只记录不改；这里加 sort 让断言真正检验数据范围过滤本身。
        params = {"sort": "created_at_desc"}
        response = helper.get(
            "/projects", username="test_engineer", password="engineer123", params=params
        )

        passed = response["status_code"] == 200
        test_report.add_result(
            test_name="工程师访问项目列表",
            role="engineer",
            endpoint="/projects",
            method="GET",
            expected_status=200,
            actual_status=response["status_code"],
            passed=passed,
            message=(
                "工程师应该可以访问项目列表" if passed else f"访问失败: {response.get('text', '')}"
            ),
        )
        assert passed

    def test_admin_can_create_project(self, client: TestClient, setup_test_data):
        """测试管理员可以创建项目"""
        helper = APITestHelper(client)
        test_data = setup_test_data
        project_data = {
            "project_code": f"PJ-ADMIN-{datetime.now().timestamp()}",
            "project_name": "管理员创建的项目",
            "customer_id": test_data["customer"].id,
            "stage": "S1",
            "status": "ST01",
            "health": "H1",
        }

        response = helper.post(
            "/projects", data=project_data, username="test_admin", password="admin123"
        )

        passed = response["status_code"] in [200, 201]
        test_report.add_result(
            test_name="管理员创建项目",
            role="admin",
            endpoint="/projects",
            method="POST",
            expected_status=201,
            actual_status=response["status_code"],
            passed=passed,
            message="管理员应该可以创建项目" if passed else f"创建失败: {response.get('text', '')}",
        )
        assert passed

    def test_pm_can_create_project(self, client: TestClient, setup_test_data):
        """测试PM可以创建项目"""
        helper = APITestHelper(client)
        test_data = setup_test_data
        project_data = {
            "project_code": f"PJ-PM-{datetime.now().timestamp()}",
            "project_name": "PM创建的项目",
            "customer_id": test_data["customer"].id,
            "stage": "S1",
            "status": "ST01",
            "health": "H1",
        }

        response = helper.post("/projects", data=project_data, username="test_pm", password="pm123")

        passed = response["status_code"] in [200, 201]
        test_report.add_result(
            test_name="PM创建项目",
            role="pm",
            endpoint="/projects",
            method="POST",
            expected_status=201,
            actual_status=response["status_code"],
            passed=passed,
            message="PM应该可以创建项目" if passed else f"创建失败: {response.get('text', '')}",
        )
        assert passed

    def test_engineer_cannot_create_project(self, client: TestClient, setup_test_data):
        """测试工程师不能创建项目"""
        helper = APITestHelper(client)
        test_data = setup_test_data
        project_data = {
            "project_code": f"PJ-ENG-{datetime.now().timestamp()}",
            "project_name": "工程师尝试创建的项目",
            "customer_id": test_data["customer"].id,
            "stage": "S1",
            "status": "ST01",
            "health": "H1",
        }

        response = helper.post(
            "/projects", data=project_data, username="test_engineer", password="engineer123"
        )

        passed = response["status_code"] == 403
        test_report.add_result(
            test_name="工程师创建项目（应被拒绝）",
            role="engineer",
            endpoint="/projects",
            method="POST",
            expected_status=403,
            actual_status=response["status_code"],
            passed=passed,
            message=(
                "工程师不应该有创建项目的权限"
                if passed
                else f"期望403但得到{response['status_code']}"
            ),
        )
        assert passed

    def test_sales_cannot_create_project(self, client: TestClient, setup_test_data):
        """测试销售不能创建项目（无 project:create 权限码）

        第二十批回归：create_project 从只校验登录态改为
        Depends(security.require_permission("project:create"))。生产矩阵
        （app/utils/init_permissions_data.py）里 project:create 只授予 ADMIN / PM，
        销售与工程师一样拿不到，断言 403 且响应体点名权限码。
        """
        helper = APITestHelper(client)
        test_data = setup_test_data
        project_data = {
            "project_code": f"PJ-SALES-{datetime.now().timestamp()}",
            "project_name": "销售尝试创建的项目",
            "customer_id": test_data["customer"].id,
            "stage": "S1",
            "status": "ST01",
            "health": "H1",
        }

        response = helper.post(
            "/projects", data=project_data, username="test_sales", password="sales123"
        )

        assert response["status_code"] == 403, response.get("text", "")
        assert "project:create" in response.get("text", "")


@pytest.mark.integration
class TestDataScopeFiltering:
    """数据范围过滤测试"""

    def test_pm_can_see_own_projects(self, client: TestClient, setup_test_data):
        """测试PM可以看到自己负责的项目"""
        helper = APITestHelper(client)
        test_data = setup_test_data

        # 显式传 sort 绕开项目列表缓存：read_projects（app/api/v1/endpoints/projects/
        # project_crud.py:126-158）只在无任何筛选参数时走缓存，而缓存键只含
        # page/page_size/is_active（app/services/cache_service.py:242-250），不含用户也不含
        # 租户——首个调用者的列表会被缓存 5 分钟返回给所有人。属生产侧跨用户/跨租户
        # 缓存污染，本批只记录不改；这里加 sort 让断言真正检验数据范围过滤本身。
        params = {"sort": "created_at_desc"}
        response = helper.get("/projects", username="test_pm", password="pm123", params=params)

        if response["status_code"] == 200:
            data = response.get("data", {})
            items = data.get("items", []) if isinstance(data, dict) else data

            # PM应该能看到自己负责的项目
            pm_project_code = test_data["projects"]["pm_project"].project_code
            pm_project_visible = any(p.get("project_code") == pm_project_code for p in items)

            passed = pm_project_visible
            test_report.add_result(
                test_name="PM查看自己的项目",
                role="pm",
                endpoint="/projects",
                method="GET",
                expected_status=200,
                actual_status=response["status_code"],
                passed=passed,
                message="PM应该能看到自己负责的项目" if passed else "PM看不到自己的项目",
            )
            assert passed
        else:
            test_report.add_result(
                test_name="PM查看自己的项目",
                role="pm",
                endpoint="/projects",
                method="GET",
                expected_status=200,
                actual_status=response["status_code"],
                passed=False,
                message=f"获取项目列表失败: {response.get('text', '')}",
            )
            assert False

    def test_engineer_can_see_assigned_projects(self, client: TestClient, setup_test_data):
        """测试工程师可以看到分配给自己的项目"""
        helper = APITestHelper(client)
        test_data = setup_test_data

        # 显式传 sort 绕开项目列表缓存：read_projects（app/api/v1/endpoints/projects/
        # project_crud.py:126-158）只在无任何筛选参数时走缓存，而缓存键只含
        # page/page_size/is_active（app/services/cache_service.py:242-250），不含用户也不含
        # 租户——首个调用者的列表会被缓存 5 分钟返回给所有人。属生产侧跨用户/跨租户
        # 缓存污染，本批只记录不改；这里加 sort 让断言真正检验数据范围过滤本身。
        params = {"sort": "created_at_desc"}
        response = helper.get(
            "/projects", username="test_engineer", password="engineer123", params=params
        )

        if response["status_code"] == 200:
            data = response.get("data", {})
            items = data.get("items", []) if isinstance(data, dict) else data

            # 工程师应该能看到自己参与的项目
            pm_project_code = test_data["projects"]["pm_project"].project_code
            project_visible = any(p.get("project_code") == pm_project_code for p in items)

            passed = project_visible
            test_report.add_result(
                test_name="工程师查看分配的项目",
                role="engineer",
                endpoint="/projects",
                method="GET",
                expected_status=200,
                actual_status=response["status_code"],
                passed=passed,
                message="工程师应该能看到分配给自己的项目" if passed else "工程师看不到分配的项目",
            )
            assert passed
        else:
            test_report.add_result(
                test_name="工程师查看分配的项目",
                role="engineer",
                endpoint="/projects",
                method="GET",
                expected_status=200,
                actual_status=response["status_code"],
                passed=False,
                message=f"获取项目列表失败: {response.get('text', '')}",
            )
            assert False


@pytest.mark.integration
class TestRoleBasedAccessControl:
    """基于角色的访问控制综合测试"""

    def test_role_permission_matrix(self, client: TestClient, setup_test_data):
        """测试角色权限矩阵"""
        helper = APITestHelper(client)

        # 定义测试矩阵：(endpoint, method, admin_expected, pm_expected, engineer_expected)
        test_matrix = [
            ("/users", "GET", 200, 403, 403),
            ("/projects", "GET", 200, 200, 200),
            ("/roles", "GET", 200, 403, 403),
        ]

        users = {
            "admin": ("test_admin", "admin123"),
            "pm": ("test_pm", "pm123"),
            "engineer": ("test_engineer", "engineer123"),
        }

        for endpoint, method, admin_exp, pm_exp, engineer_exp in test_matrix:
            expectations = {
                "admin": admin_exp,
                "pm": pm_exp,
                "engineer": engineer_exp,
            }

            for role, (username, password) in users.items():
                if method == "GET":
                    response = helper.get(endpoint, username=username, password=password)
                else:
                    continue  # 暂不测试其他方法

                expected = expectations[role]
                passed = response["status_code"] == expected

                test_report.add_result(
                    test_name=f"角色权限矩阵测试: {role} {method} {endpoint}",
                    role=role,
                    endpoint=endpoint,
                    method=method,
                    expected_status=expected,
                    actual_status=response["status_code"],
                    passed=passed,
                    message=(
                        f"角色{role}访问{endpoint}应该返回{expected}"
                        if passed
                        else f"期望{expected}但得到{response['status_code']}"
                    ),
                )


@pytest.mark.integration
class TestProjectListCacheIsolation:
    """项目列表缓存的调用者隔离（第十九批回归）

    read_projects 只在没有任何筛选参数时走缓存，缓存键由 page / page_size / is_active
    组成（app/api/v1/endpoints/projects/project_crud.py:151-156）。列表内容本身由
    DataScopeService 按用户数据范围收窄、租户隔离由 TEN-02 按请求租户上下文注入，
    两者在缓存命中时都不会重新执行——所以键里必须带调用者维度，否则首个调用者的
    列表会被返回给其他用户、其他租户（CacheService._shared_memory_cache 是类级字典，
    无 Redis 时同进程共享；线上走 Redis 时是跨进程共享）。
    """

    def test_project_list_cache_is_scoped_per_user_and_tenant(self, client: TestClient, db_session):
        from app.services.cache_service import CacheService

        # 缓存是进程级共享的，先清掉其他用例留下的条目，保证这条用例自洽。
        CacheService._shared_memory_cache.clear()

        tenants = []
        for code in ("CACHE-ISO-A", "CACHE-ISO-B"):
            tenant = db_session.query(Tenant).filter(Tenant.tenant_code == code).first()
            if not tenant:
                tenant = Tenant(
                    tenant_code=code,
                    tenant_name=f"缓存隔离租户-{code}",
                    status="ACTIVE",
                )
                db_session.add(tenant)
                db_session.flush()
            tenants.append(tenant)

        users = []
        projects = []
        for idx, tenant in enumerate(tenants):
            suffix = uuid.uuid4().hex[:8]

            # 非超管必须带 tenant_id（TEN-06 fail-closed），无角色时数据范围回退 OWN，
            # 所以让每个用户同时是自己项目的 created_by / pm_id。
            user = User(
                username=f"cache_iso_{idx}_{suffix}",
                password_hash=get_password_hash("iso123"),
                real_name=f"缓存隔离用户{idx}",
                email=f"cache_iso_{idx}_{suffix}@test.com",
                is_active=True,
                is_superuser=False,
                tenant_id=tenant.id,
            )
            db_session.add(user)
            db_session.flush()
            users.append(user)

            customer = Customer(
                customer_code=f"CUST-CACHE-ISO-{suffix}",
                customer_name="缓存隔离客户",
                contact_person="联系人",
                contact_phone="13800138000",
                status="ACTIVE",
                tenant_id=tenant.id,
            )
            db_session.add(customer)
            db_session.flush()

            project = Project(
                project_code=f"PJ-CACHE-ISO-{idx}-{suffix}",
                project_name=f"缓存隔离项目{idx}",
                customer_id=customer.id,
                customer_name=customer.customer_name,
                stage="S1",
                status="ST01",
                health="H1",
                tenant_id=tenant.id,
                created_by=user.id,
                pm_id=user.id,
            )
            db_session.add(project)
            db_session.flush()
            projects.append(project)

        db_session.commit()

        helper = APITestHelper(client)
        # 不传任何筛选参数，走 read_projects 的缓存分支。
        resp_a = helper.get("/projects", username=users[0].username, password="iso123")
        resp_b = helper.get("/projects", username=users[1].username, password="iso123")

        assert resp_a["status_code"] == 200, resp_a.get("text", "")
        assert resp_b["status_code"] == 200, resp_b.get("text", "")

        codes_a = {item.get("project_code") for item in resp_a["data"]["items"]}
        codes_b = {item.get("project_code") for item in resp_b["data"]["items"]}

        assert projects[0].project_code in codes_a
        assert projects[1].project_code not in codes_a, "租户 A 的列表里出现了租户 B 的项目"
        assert projects[1].project_code in codes_b
        assert projects[0].project_code not in codes_b, "租户 B 命中了租户 A 的缓存列表"


@pytest.mark.integration
class TestScopeMemberVisibility:
    """数据范围与项目成员关系的可见性口径（第二十一批回归）

    filter_projects_by_scope 与 get_accessible_project_ids 原来对 OWN / DEPT /
    SUBORDINATE 的口径不一致：前者只看数据范围，后者额外并入项目成员关系。同一个
    用户因此在项目列表里看不到自己参与的项目，却能打开它的详情、看到它的成员与
    里程碑。本类锁定统一后的口径：

    - 可见性 = 数据范围 ∪ active 项目成员（列表口径与关联资源口径一致）；
    - 写口径 check_project_access 保持严格——成员可读不等于成员可写；
    - is_active=False 的成员关系不产生可见性；
    - 本函数不额外加 Project.is_active 过滤，is_active 仍由调用方 query 决定
      （归档列表要看到 is_active=False 的项目）。
    """

    @staticmethod
    def _build_member_project(db_session: Session, scope: str):
        """建一个 scope 范围的用户 + 一个别人创建/负责、属于其他部门的项目，
        并把该用户设为项目的 active 成员。

        项目刻意放在「其他部门」且 created_by / pm_id 都是别人，这样三个 scope 下
        可见性都只能来自成员关系，断言才精准。
        """
        from app.models.organization import Department

        suffix = uuid.uuid4().hex[:8]

        tenant = db_session.query(Tenant).order_by(Tenant.id.asc()).first()
        if not tenant:
            tenant = Tenant(tenant_code="DEFAULT", tenant_name="默认测试租户", status="ACTIVE")
            db_session.add(tenant)
            db_session.flush()

        home_dept = Department(
            tenant_id=tenant.id,
            dept_code=f"VIS-HOME-{suffix}",
            dept_name=f"可见性测试部门-{suffix}",
            is_active=True,
        )
        other_dept = Department(
            tenant_id=tenant.id,
            dept_code=f"VIS-OTHER-{suffix}",
            dept_name=f"可见性测试其他部门-{suffix}",
            is_active=True,
        )
        db_session.add_all([home_dept, other_dept])
        db_session.flush()

        # Role 在 TEN-02 里是 NULL=共享语义，不设 tenant_id 也不会被过滤掉；
        # UserRole 不是共享表，必须显式给 tenant_id，否则请求内会被框架级过滤掉。
        role = Role(
            role_code=f"SCOPE-VIS-{scope}-{suffix}",
            role_name=f"可见性测试角色-{scope}",
            data_scope=scope,
            is_system=False,
            is_active=True,
        )
        db_session.add(role)
        db_session.flush()

        member_user = User(
            username=f"scope_vis_member_{suffix}",
            password_hash=get_password_hash("vis123"),
            real_name="可见性测试成员",
            email=f"scope_vis_member_{suffix}@test.com",
            is_active=True,
            is_superuser=False,
            tenant_id=tenant.id,
            department=home_dept.dept_name,
        )
        owner_user = User(
            username=f"scope_vis_owner_{suffix}",
            password_hash=get_password_hash("vis123"),
            real_name="可见性测试创建人",
            email=f"scope_vis_owner_{suffix}@test.com",
            is_active=True,
            is_superuser=False,
            tenant_id=tenant.id,
        )
        db_session.add_all([member_user, owner_user])
        db_session.flush()

        db_session.add(
            UserRole(tenant_id=tenant.id, user_id=member_user.id, role_id=role.id)
        )
        db_session.flush()

        customer = Customer(
            customer_code=f"CUST-VIS-{suffix}",
            customer_name="可见性测试客户",
            contact_person="联系人",
            contact_phone="13800138000",
            status="ACTIVE",
            tenant_id=tenant.id,
        )
        db_session.add(customer)
        db_session.flush()

        project = Project(
            project_code=f"PJ-VIS-{suffix}",
            project_name="可见性测试项目",
            customer_id=customer.id,
            customer_name=customer.customer_name,
            stage="S1",
            status="ST01",
            health="H1",
            tenant_id=tenant.id,
            dept_id=other_dept.id,
            created_by=owner_user.id,
            pm_id=owner_user.id,
        )
        db_session.add(project)
        db_session.flush()

        member = ProjectMember(
            tenant_id=tenant.id,
            project_id=project.id,
            user_id=member_user.id,
            role_code="MEMBER",
            start_date=date.today(),
            is_active=True,
        )
        db_session.add(member)
        db_session.commit()

        return member_user, project, member

    @pytest.mark.parametrize("scope", ["OWN", "DEPT", "SUBORDINATE"])
    def test_active_member_visible_in_both_list_and_id_set(self, db_session: Session, scope: str):
        """active 成员在列表口径与关联资源口径下都能看到参与的项目"""
        from app.services.data_scope import DataScopeService

        user, project, _ = self._build_member_project(db_session, scope)

        scoped = (
            DataScopeService.filter_projects_by_scope(db_session, db_session.query(Project), user)
            .filter(Project.id == project.id)
            .first()
        )
        assert scoped is not None, f"{scope} 范围下 active 成员应在列表口径里看到参与的项目"
        assert project.id in DataScopeService.get_accessible_project_ids(db_session, user)

    @pytest.mark.parametrize("scope", ["OWN", "DEPT", "SUBORDINATE"])
    def test_write_scope_stays_strict_for_member(self, db_session: Session, scope: str):
        """写口径不变：只是成员并不带来 check_project_access 的放行"""
        from app.services.data_scope import DataScopeService

        user, project, _ = self._build_member_project(db_session, scope)

        assert DataScopeService.check_project_access(db_session, user, project.id) is False

    @pytest.mark.parametrize("scope", ["OWN", "DEPT", "SUBORDINATE"])
    def test_inactive_member_not_visible(self, db_session: Session, scope: str):
        """is_active=False 的成员关系不产生可见性"""
        from app.services.data_scope import DataScopeService

        user, project, member = self._build_member_project(db_session, scope)
        member.is_active = False
        db_session.commit()

        scoped = (
            DataScopeService.filter_projects_by_scope(db_session, db_session.query(Project), user)
            .filter(Project.id == project.id)
            .first()
        )
        assert scoped is None
        assert project.id not in DataScopeService.get_accessible_project_ids(db_session, user)

    def test_member_sees_project_in_list_api(self, client: TestClient, db_session: Session):
        """端到端：OWN 范围的用户能在 GET /projects 里看到自己参与的项目"""
        user, project, _ = self._build_member_project(db_session, "OWN")

        helper = APITestHelper(client)
        # 显式传 sort 绕开项目列表缓存（见 TestDataScopeFiltering 的说明）。
        response = helper.get(
            "/projects",
            username=user.username,
            password="vis123",
            params={"sort": "created_at_desc"},
        )

        assert response["status_code"] == 200, response.get("text", "")
        codes = {item.get("project_code") for item in response["data"]["items"]}
        assert project.project_code in codes

def pytest_sessionfinish(session, exitstatus):
    """测试会话结束时生成报告"""
    output_file = Path(__file__).parent.parent.parent / "api_permission_test_report.md"
    report_path = test_report.generate_report(str(output_file))
    print(f"\n✅ API权限测试报告已生成: {report_path}")
    print(f"   总测试数: {test_report.summary['total']}")
    print(f"   通过数: {test_report.summary['passed']}")
    print(f"   失败数: {test_report.summary['failed']}")
    print(
        f"   通过率: {test_report.summary['passed'] / test_report.summary['total'] * 100:.2f}%"
        if test_report.summary["total"] > 0
        else "   通过率: 0%"
    )
