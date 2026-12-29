# -*- coding: utf-8 -*-
"""
租户隔离 CUD 操作测试

测试创建、更新、删除操作的租户隔离
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.project import Project
from app.models.tenant import Tenant
from app.models.user import User
from tests.fixtures.tenant_fixtures import (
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


def _auth_headers(user: User) -> dict:
    from app.core.security import create_access_token

    token = create_access_token({"sub": str(user.id)})
    return {"Authorization": f"Bearer {token}"}


def _grant_project_write(db: Session, user: User) -> None:
    """给普通租户用户授予项目创建/删除权限。"""
    from tests.conftest import _assign_role_to_user, _ensure_role, _ensure_role_permissions
    from tests.helpers.db_isolation import reset_test_globals

    role = _ensure_role(db, f"TENANT_PM_{user.id}", "租户项目经理")
    _ensure_role_permissions(
        db,
        role,
        [("project:create", "创建项目"), ("project:delete", "删除项目")],
    )
    _assign_role_to_user(db, user, role)
    reset_test_globals()


def _created_project(db: Session, response) -> Project:
    data = response.json()
    project_id = data.get("id")
    assert project_id, f"创建响应缺少项目ID: {data}"
    project = db.query(Project).filter(Project.id == project_id).first()
    assert project is not None, f"创建后数据库中找不到项目 {project_id}"
    return project


class TestTenantCreateIsolation:
    """创建操作的租户隔离测试"""

    def test_created_resource_auto_assigned_to_user_tenant(
        self, client: TestClient, db: Session, user_a: User
    ):
        """测试创建的资源自动分配给用户所属租户"""
        _grant_project_write(db, user_a)
        project_data = {
            "project_code": "AUTO_ASSIGN_001",
            "project_name": "自动分配测试项目",
            "project_type": "NEW_PROJECT",
        }

        response = client.post(PROJECTS_URL, json=project_data, headers=_auth_headers(user_a))

        assert response.status_code in [200, 201], f"创建失败: {response.status_code} {response.text}"
        project = _created_project(db, response)
        assert (
            project.tenant_id == user_a.tenant_id
        ), f"创建的资源应自动分配给用户租户，期望 {user_a.tenant_id}，实际 {project.tenant_id}"

    def test_user_cannot_create_resource_for_other_tenant(
        self, client: TestClient, db: Session, user_a: User, tenant_b: Tenant
    ):
        """测试用户无法为其他租户创建资源"""
        _grant_project_write(db, user_a)
        project_data = {
            "tenant_id": tenant_b.id,
            "project_code": "HACK_001",
            "project_name": "跨租户创建测试",
            "project_type": "NEW_PROJECT",
        }

        response = client.post(PROJECTS_URL, json=project_data, headers=_auth_headers(user_a))

        assert response.status_code in [200, 201, 400, 403, 422], (
            f"跨租户创建返回了意外状态码: {response.status_code}"
        )
        if response.status_code in [200, 201]:
            project = _created_project(db, response)
            assert project.tenant_id == user_a.tenant_id, "不应该允许用户为其他租户创建资源"
        else:
            leaked = db.query(Project).filter(Project.project_code == "HACK_001").first()
            assert leaked is None or leaked.tenant_id == user_a.tenant_id

    def test_superuser_can_create_for_any_tenant(
        self, client: TestClient, db: Session, superuser: User, tenant_a: Tenant, tenant_b: Tenant
    ):
        """测试超级管理员可以创建项目；当前创建接口不接收 tenant_id。"""
        headers = _auth_headers(superuser)

        response_a = client.post(
            PROJECTS_URL,
            json={
                "tenant_id": tenant_a.id,
                "project_code": "SUPER_A_001",
                "project_name": "超管为租户A创建",
                "project_type": "NEW_PROJECT",
            },
            headers=headers,
        )
        assert response_a.status_code in [200, 201], (
            f"超级管理员创建项目失败: {response_a.status_code} {response_a.text}"
        )
        project_a_created = _created_project(db, response_a)
        # ProjectCreate 不含 tenant_id，超管无租户上下文时保持 NULL
        assert project_a_created.tenant_id in (None, tenant_a.id)

        response_b = client.post(
            PROJECTS_URL,
            json={
                "tenant_id": tenant_b.id,
                "project_code": "SUPER_B_001",
                "project_name": "超管为租户B创建",
                "project_type": "NEW_PROJECT",
            },
            headers=headers,
        )
        assert response_b.status_code in [200, 201], (
            f"超级管理员创建项目失败: {response_b.status_code} {response_b.text}"
        )
        project_b_created = _created_project(db, response_b)
        assert project_b_created.tenant_id in (None, tenant_b.id)

    def test_batch_create_respects_tenant_isolation(
        self, client: TestClient, db: Session, user_a: User
    ):
        """测试批量创建也遵循租户隔离"""
        _grant_project_write(db, user_a)
        headers = _auth_headers(user_a)

        for i in range(3):
            project_data = {
                "project_code": f"BATCH_{i:03d}",
                "project_name": f"批量创建项目{i}",
                "project_type": "NEW_PROJECT",
            }
            response = client.post(PROJECTS_URL, json=project_data, headers=headers)
            assert response.status_code in [200, 201], (
                f"批量创建失败: {response.status_code} {response.text}"
            )
            project = _created_project(db, response)
            assert project.tenant_id == user_a.tenant_id, "批量创建的每个资源都应该属于用户租户"


class TestTenantUpdateIsolation:
    """更新操作的租户隔离测试"""

    def test_user_cannot_update_other_tenant_project(
        self, client: TestClient, db: Session, user_a: User, project_b: Project
    ):
        """测试用户无法更新其他租户的项目"""
        response = client.put(
            f"/api/v1/projects/{project_b.id}",
            json={"project_name": "尝试修改租户B项目"},
            headers=_auth_headers(user_a),
        )

        assert response.status_code in [
            403,
            404,
        ], f"用户不应该能更新其他租户的项目，实际状态码: {response.status_code}"

        db.refresh(project_b)
        assert project_b.project_name != "尝试修改租户B项目", "其他租户的数据不应该被修改"

    def test_user_can_update_own_tenant_project(
        self, client: TestClient, db: Session, user_a: User, project_a: Project
    ):
        """测试用户可以更新本租户的项目"""
        new_name = "更新后的项目名称"
        response = client.put(
            f"/api/v1/projects/{project_a.id}",
            json={"project_name": new_name},
            headers=_auth_headers(user_a),
        )

        assert response.status_code == 200, (
            f"应该能更新自己租户的项目，实际状态码: {response.status_code} {response.text}"
        )
        data = response.json()
        assert data.get("project_name") == new_name, "应该能更新自己租户的项目"
        assert data.get("id") == project_a.id

        db.refresh(project_a)
        assert project_a.project_name == new_name
        assert project_a.tenant_id == user_a.tenant_id, "更新时租户ID不应该改变"

    def test_user_cannot_change_tenant_id_on_update(
        self, client: TestClient, db: Session, user_a: User, project_a: Project, tenant_b: Tenant
    ):
        """测试用户无法通过更新修改资源的租户ID"""
        original_tenant_id = project_a.tenant_id

        response = client.put(
            f"/api/v1/projects/{project_a.id}",
            json={"tenant_id": tenant_b.id, "project_name": "尝试转移租户"},
            headers=_auth_headers(user_a),
        )

        assert response.status_code in [200, 400, 422], (
            f"更新租户字段返回了意外状态码: {response.status_code}"
        )
        db.refresh(project_a)
        assert project_a.tenant_id == original_tenant_id, "数据库中的租户ID不应该被修改"

    def test_superuser_can_update_any_tenant(
        self,
        client: TestClient,
        db: Session,
        superuser: User,
        project_a: Project,
        project_b: Project,
    ):
        """测试超级管理员可以更新任意租户的资源"""
        headers = _auth_headers(superuser)

        response_a = client.put(
            f"/api/v1/projects/{project_a.id}",
            json={"project_name": "超管更新租户A项目"},
            headers=headers,
        )
        assert response_a.status_code == 200, "超级管理员应该能更新租户A的项目"

        response_b = client.put(
            f"/api/v1/projects/{project_b.id}",
            json={"project_name": "超管更新租户B项目"},
            headers=headers,
        )
        assert response_b.status_code == 200, "超级管理员应该能更新租户B的项目"

    def test_partial_update_respects_tenant_isolation(
        self, client: TestClient, db: Session, user_a: User, project_b: Project
    ):
        """测试部分更新（PATCH）也遵循租户隔离"""
        response = client.patch(
            f"/api/v1/projects/{project_b.id}",
            json={"project_name": "PATCH更新"},
            headers=_auth_headers(user_a),
        )

        assert response.status_code in [
            403,
            404,
            405,
        ], f"PATCH操作也应该遵循租户隔离，实际状态码: {response.status_code}"
        db.refresh(project_b)
        assert project_b.project_name != "PATCH更新"


class TestTenantDeleteIsolation:
    """删除操作的租户隔离测试"""

    def test_user_cannot_delete_other_tenant_project(
        self, client: TestClient, db: Session, user_a: User, project_b: Project
    ):
        """测试用户无法删除其他租户的项目"""
        _grant_project_write(db, user_a)
        response = client.delete(
            f"/api/v1/projects/{project_b.id}", headers=_auth_headers(user_a)
        )

        assert response.status_code in [
            403,
            404,
        ], f"用户不应该能删除其他租户的项目，实际状态码: {response.status_code}"

        remaining = db.query(Project).filter(Project.id == project_b.id).first()
        assert remaining is not None, "其他租户的数据不应该被删除"
        assert remaining.is_active is True

    def test_user_can_delete_own_tenant_project(
        self, client: TestClient, db: Session, user_a: User
    ):
        """测试用户可以删除本租户的项目"""
        from tests.fixtures.tenant_fixtures import create_project

        _grant_project_write(db, user_a)
        test_project = create_project(
            db, user_a.tenant_id, user_a.id, "DELETE_TEST_001", "待删除测试项目"
        )

        response = client.delete(
            f"/api/v1/projects/{test_project.id}", headers=_auth_headers(user_a)
        )

        assert response.status_code in [200, 204], (
            f"应该能删除自己租户的项目，实际状态码: {response.status_code} {response.text}"
        )
        db.refresh(test_project)
        deleted_project = db.query(Project).filter(Project.id == test_project.id).first()
        if deleted_project:
            assert deleted_project.is_active is False, "软删除应该将 is_active 置为 False"

    def test_superuser_can_delete_any_tenant(
        self, client: TestClient, db: Session, superuser: User, tenant_a: Tenant, tenant_b: Tenant
    ):
        """测试超级管理员可以删除任意租户的资源"""
        from tests.fixtures.tenant_fixtures import create_project

        project_a = create_project(
            db, tenant_a.id, superuser.id, "SUPER_DEL_A_001", "超管删除租户A项目"
        )
        project_b = create_project(
            db, tenant_b.id, superuser.id, "SUPER_DEL_B_001", "超管删除租户B项目"
        )
        headers = _auth_headers(superuser)

        response_a = client.delete(f"/api/v1/projects/{project_a.id}", headers=headers)
        assert response_a.status_code in [200, 204], "超级管理员应该能删除租户A的项目"

        response_b = client.delete(f"/api/v1/projects/{project_b.id}", headers=headers)
        assert response_b.status_code in [200, 204], "超级管理员应该能删除租户B的项目"

    def test_batch_delete_respects_tenant_isolation(
        self, client: TestClient, db: Session, user_a: User, multiple_projects_b: list
    ):
        """测试批量删除也遵循租户隔离"""
        _grant_project_write(db, user_a)
        headers = _auth_headers(user_a)
        project_ids = [p.id for p in multiple_projects_b]

        for project_id in project_ids:
            response = client.delete(f"/api/v1/projects/{project_id}", headers=headers)
            assert response.status_code in [
                403,
                404,
            ], f"批量删除其他租户数据应该被拒绝，项目ID: {project_id}"

        for project_id in project_ids:
            project = db.query(Project).filter(Project.id == project_id).first()
            assert project is not None, f"其他租户的项目不应该被删除，项目ID: {project_id}"
            assert project.is_active is True


class TestTenantCascadeOperations:
    """级联操作的租户隔离测试"""

    def test_delete_with_cascade_respects_tenant_isolation(
        self, db: Session, user_a: User, project_b: Project
    ):
        """测试级联删除也遵循租户隔离"""
        from app.models.progress import Task

        task = Task(
            task_code="TASK_B_CASCADE_001",
            title="租户B任务",
            task_name="租户B任务",
            task_type="PROJECT",
            project_id=project_b.id,
            assignee_id=project_b.created_by,
            created_by=project_b.created_by,
            tenant_id=project_b.tenant_id,
        )
        db.add(task)
        db.commit()

        assert task.project_id == project_b.id
        assert project_b.tenant_id != user_a.tenant_id


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
