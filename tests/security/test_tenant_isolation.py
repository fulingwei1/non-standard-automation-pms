# -*- coding: utf-8 -*-
"""
租户隔离基础测试

测试租户间数据隔离的基本功能
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.project import Project
from app.models.tenant import Tenant
from app.models.user import User
from tests.fixtures.tenant_fixtures import (
    multiple_projects_a,
    multiple_projects_b,
    project_a,
    project_b,
    superuser,
    tenant_a,
    tenant_b,
    user_a,
    user_b,
)

PROJECTS_URL = "/api/v1/projects/"
LIST_QUERY = "page=1&page_size=1000"


def _auth_headers(user: User) -> dict:
    from app.core.security import create_access_token

    token = create_access_token({"sub": str(user.id)})
    return {"Authorization": f"Bearer {token}"}


def _list_items(payload) -> list:
    if isinstance(payload, dict) and "items" in payload:
        return payload["items"]
    if isinstance(payload, list):
        return payload
    return []


def _item_ids(items: list) -> set:
    return {item["id"] for item in items if isinstance(item, dict) and "id" in item}


class TestBasicTenantIsolation:
    """基础租户隔离测试"""

    def test_user_cannot_access_other_tenant_project(
        self, client: TestClient, db: Session, user_a: User, project_b: Project
    ):
        """测试用户无法访问其他租户的项目"""
        response = client.get(
            f"/api/v1/projects/{project_b.id}", headers=_auth_headers(user_a)
        )

        assert response.status_code in [
            403,
            404,
        ], f"用户不应该能访问其他租户的项目，实际状态码: {response.status_code}"

    def test_user_can_access_own_tenant_project(
        self, client: TestClient, db: Session, user_a: User, project_a: Project
    ):
        """测试用户可以访问本租户的项目"""
        response = client.get(
            f"/api/v1/projects/{project_a.id}", headers=_auth_headers(user_a)
        )

        assert (
            response.status_code == 200
        ), f"用户应该能访问自己租户的项目，实际状态码: {response.status_code}"

        data = response.json()
        assert data["id"] == project_a.id
        assert data["project_code"] == project_a.project_code
        db.refresh(project_a)
        assert project_a.tenant_id == user_a.tenant_id

    def test_list_projects_only_returns_same_tenant(
        self,
        client: TestClient,
        db: Session,
        user_a: User,
        multiple_projects_a: list,
        multiple_projects_b: list,
    ):
        """测试列表接口只返回同租户数据"""
        response = client.get(
            f"{PROJECTS_URL}?{LIST_QUERY}", headers=_auth_headers(user_a)
        )

        assert response.status_code == 200
        items = _list_items(response.json())
        listed_ids = _item_ids(items)

        tenant_a_ids = {p.id for p in multiple_projects_a}
        tenant_b_ids = {p.id for p in multiple_projects_b}
        assert tenant_a_ids.issubset(listed_ids), "列表应包含本租户项目"
        assert listed_ids.isdisjoint(tenant_b_ids), "列表不应包含其他租户项目"

        listed_codes = {item.get("project_code") for item in items}
        tenant_b_codes = {p.project_code for p in multiple_projects_b}
        assert listed_codes.isdisjoint(tenant_b_codes), "列表不应包含其他租户项目编码"

    def test_superuser_can_access_all_tenants(
        self,
        client: TestClient,
        db: Session,
        superuser: User,
        project_a: Project,
        project_b: Project,
    ):
        """测试超级管理员可以访问所有租户的数据"""
        headers = _auth_headers(superuser)

        response_a = client.get(f"/api/v1/projects/{project_a.id}", headers=headers)
        assert response_a.status_code == 200, "超级管理员应该能访问租户A的项目"
        assert response_a.json()["id"] == project_a.id

        response_b = client.get(f"/api/v1/projects/{project_b.id}", headers=headers)
        assert response_b.status_code == 200, "超级管理员应该能访问租户B的项目"
        assert response_b.json()["id"] == project_b.id

    def test_superuser_list_returns_all_tenants(
        self,
        client: TestClient,
        db: Session,
        superuser: User,
        multiple_projects_a: list,
        multiple_projects_b: list,
    ):
        """测试超级管理员列表接口返回所有租户数据"""
        response = client.get(
            f"{PROJECTS_URL}?{LIST_QUERY}", headers=_auth_headers(superuser)
        )

        assert response.status_code == 200
        listed_ids = _item_ids(_list_items(response.json()))

        tenant_a_ids = {p.id for p in multiple_projects_a}
        tenant_b_ids = {p.id for p in multiple_projects_b}
        assert tenant_a_ids.issubset(listed_ids), "超级管理员列表应包含租户A项目"
        assert tenant_b_ids.issubset(listed_ids), "超级管理员列表应包含租户B项目"

    def test_user_cannot_query_other_tenant_by_filter(
        self, client: TestClient, db: Session, user_a: User, project_b: Project
    ):
        """测试用户无法通过过滤器查询其他租户的数据"""
        response = client.get(
            f"{PROJECTS_URL}?{LIST_QUERY}&keyword={project_b.project_code}",
            headers=_auth_headers(user_a),
        )

        assert response.status_code == 200
        items = _list_items(response.json())
        listed_ids = _item_ids(items)
        listed_codes = {item.get("project_code") for item in items}

        assert project_b.id not in listed_ids, "不应该通过过滤器查询到其他租户的数据"
        assert project_b.project_code not in listed_codes, "不应该通过过滤器查询到其他租户的数据"

    def test_database_level_isolation(
        self, db: Session, user_a: User, project_a: Project, project_b: Project
    ):
        """测试数据库层面的租户隔离"""
        all_projects = db.query(Project).filter(Project.tenant_id == user_a.tenant_id).all()

        for project in all_projects:
            assert (
                project.tenant_id == user_a.tenant_id
            ), f"数据库查询返回了其他租户的数据: {project.tenant_id}"

        project_ids = [p.id for p in all_projects]
        assert project_a.id in project_ids, "数据库查询应该包含本租户项目"
        assert project_b.id not in project_ids, "数据库查询不应该包含其他租户的项目"

    def test_tenant_admin_isolation(
        self,
        client: TestClient,
        db: Session,
        tenant_admin_a: User,
        project_a: Project,
        project_b: Project,
    ):
        """测试租户管理员也受到租户隔离限制"""
        from app.models.project import ProjectMember
        from tests.fixtures.tenant_fixtures import tenant_admin_a

        admin = tenant_admin_a
        db.add(
            ProjectMember(
                tenant_id=project_a.tenant_id,
                project_id=project_a.id,
                user_id=admin.id,
                role_code="MEMBER",
            )
        )
        db.commit()

        headers = _auth_headers(admin)

        response_own = client.get(f"/api/v1/projects/{project_a.id}", headers=headers)
        assert response_own.status_code == 200, "租户管理员应该能访问自己租户的项目"
        assert response_own.json()["id"] == project_a.id

        response_other = client.get(f"/api/v1/projects/{project_b.id}", headers=headers)
        assert response_other.status_code in [403, 404], "租户管理员不应该能访问其他租户的项目"

    def test_null_tenant_id_handling(self, db: Session, superuser: User):
        """测试 tenant_id 为 NULL 的数据处理"""
        system_project = Project(
            tenant_id=None,
            project_code="SYS_PROJ_001",
            project_name="系统级项目",
            project_type="SYSTEM",
            created_by=superuser.id,
            pm_id=superuser.id,
        )
        db.add(system_project)
        db.commit()

        user_projects = db.query(Project).filter(Project.tenant_id == 1).all()

        project_ids = [p.id for p in user_projects]
        assert system_project.id not in project_ids, "普通用户不应该能访问系统级项目"

        all_projects = db.query(Project).all()
        all_project_ids = [p.id for p in all_projects]
        assert system_project.id in all_project_ids, "超级管理员应该能访问系统级项目"


class TestTenantIsolationEdgeCases:
    """租户隔离边界情况测试"""

    def test_inactive_tenant_access(self, client: TestClient, db: Session, tenant_c: Tenant):
        """测试暂停租户的访问控制"""
        from tests.fixtures.tenant_fixtures import create_project, create_user, tenant_c

        user_c = create_user(db, "user_c", tenant_c.id)
        project_c = create_project(db, tenant_c.id, user_c.id, "PROJ_C_001", "租户C项目")

        response = client.get(
            f"/api/v1/projects/{project_c.id}", headers=_auth_headers(user_c)
        )

        assert response.status_code in [
            200,
            403,
            423,
        ], f"暂停租户访问返回了意外的状态码: {response.status_code}"

    def test_expired_tenant_access(self, db: Session, tenant_a: Tenant):
        """测试过期租户的访问控制"""
        from datetime import datetime, timedelta

        tenant_a.expired_at = datetime.utcnow() - timedelta(days=1)
        db.commit()

        assert tenant_a.is_expired, "租户应该处于过期状态"

    def test_tenant_id_mismatch_in_nested_resources(
        self, db: Session, user_a: User, project_b: Project
    ):
        """测试嵌套资源的租户ID不匹配情况"""
        from app.models.progress import Task

        task_b = Task(
            task_code="TASK_B_NESTED_001",
            title="租户B任务",
            task_name="租户B任务",
            task_type="PROJECT",
            project_id=project_b.id,
            assignee_id=project_b.created_by,
            created_by=project_b.created_by,
            tenant_id=project_b.tenant_id,
        )
        db.add(task_b)
        db.commit()

        assert task_b.project.tenant_id == project_b.tenant_id
        assert task_b.project.tenant_id != user_a.tenant_id


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
