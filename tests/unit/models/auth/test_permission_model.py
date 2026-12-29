# -*- coding: utf-8 -*-
"""ApiPermission（原 Permission）Model 测试"""

import pytest
from sqlalchemy.exc import IntegrityError

from app.models.tenant import Tenant
from app.models.user import ApiPermission


class TestPermissionModel:
    """权限模型测试，现行模型为 ApiPermission"""

    def _make_perm(self, code, name="测试权限", action="VIEW", tenant_id=None):
        return ApiPermission(
            perm_code=code,
            perm_name=name,
            module="project",
            action=action,
            tenant_id=tenant_id,
        )

    def test_create_permission(self, db_session):
        perm = self._make_perm("project:read", "项目查看")
        db_session.add(perm)
        db_session.commit()
        assert perm.id is not None
        assert perm.perm_code == "project:read"
        assert perm.perm_name == "项目查看"

    def test_permission_code_unique(self, db_session):
        tenant = Tenant(tenant_code="TN-PERM", tenant_name="权限租户")
        db_session.add(tenant)
        db_session.commit()

        db_session.add(self._make_perm("project:read", "权限1", tenant_id=tenant.id))
        db_session.commit()
        db_session.add(self._make_perm("project:read", "权限2", tenant_id=tenant.id))
        with pytest.raises(IntegrityError):
            db_session.commit()

    def test_permission_module_action(self, db_session):
        perm = self._make_perm("project:create", "项目创建", action="CREATE")
        db_session.add(perm)
        db_session.commit()
        assert perm.module == "project"
        assert perm.action == "CREATE"

    def test_permission_actions(self, db_session):
        actions = ["CREATE", "VIEW", "EDIT", "DELETE", "APPROVE"]
        for i, action in enumerate(actions):
            db_session.add(
                self._make_perm(f"test:{action.lower()}", f"{action}权限", action=action)
            )
        db_session.commit()
        count = db_session.query(ApiPermission).filter(ApiPermission.action.in_(actions)).count()
        assert count == len(actions)

    def test_permission_description(self, db_session):
        perm = self._make_perm("project:view", "项目查看")
        perm.description = "允许用户查看项目详情信息"
        db_session.add(perm)
        db_session.commit()
        assert perm.description == "允许用户查看项目详情信息"

    def test_permission_update(self, db_session, sample_permission):
        sample_permission.perm_name = "更新后的权限"
        sample_permission.description = "新的描述"
        db_session.commit()
        db_session.refresh(sample_permission)
        assert sample_permission.perm_name == "更新后的权限"

    def test_permission_delete(self, db_session):
        perm = self._make_perm("perm:del", "待删除")
        db_session.add(perm)
        db_session.commit()
        pid = perm.id
        db_session.delete(perm)
        db_session.commit()
        assert db_session.query(ApiPermission).filter_by(id=pid).first() is None

    def test_permission_is_active(self, db_session):
        perm = self._make_perm("perm:active", "激活测试")
        perm.is_active = True
        db_session.add(perm)
        db_session.commit()
        assert perm.is_active is True

    def test_multiple_permissions(self, db_session):
        db_session.add_all(
            [self._make_perm(f"perm:{i:03d}", f"权限{i}") for i in range(1, 6)]
        )
        db_session.commit()
        assert db_session.query(ApiPermission).count() >= 5

    def test_permission_type_default(self, db_session):
        perm = self._make_perm("perm:type", "类型测试")
        db_session.add(perm)
        db_session.commit()
        assert perm.permission_type == "API"
