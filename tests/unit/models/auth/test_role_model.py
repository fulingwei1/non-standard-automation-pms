# -*- coding: utf-8 -*-
"""Role Model 测试"""

import pytest
from sqlalchemy.exc import IntegrityError

from app.models.user import Role


class TestRoleModel:
    """角色模型测试"""

    def test_create_role(self, db_session):
        role = Role(role_code="ROLE001", role_name="测试角色", description="这是一个测试角色")
        db_session.add(role)
        db_session.commit()
        assert role.id is not None
        assert role.role_code == "ROLE001"
        assert role.role_name == "测试角色"

    def test_role_code_unique(self, db_session):
        db_session.add(Role(role_code="ROLE001", role_name="角色1"))
        db_session.commit()
        db_session.add(Role(role_code="ROLE001", role_name="角色2"))
        with pytest.raises(IntegrityError):
            db_session.commit()

    def test_role_type(self, db_session):
        types = ["SYSTEM", "BUSINESS", "CUSTOM"]
        for i, role_type in enumerate(types):
            db_session.add(
                Role(role_code=f"ROLE_TYPE_{i}", role_name=f"{role_type}测试", role_type=role_type)
            )
        db_session.commit()
        assert db_session.query(Role).filter(Role.role_type.in_(types)).count() == len(types)

    def test_role_is_active(self, db_session, sample_role):
        assert sample_role.is_active is True
        sample_role.is_active = False
        db_session.commit()
        db_session.refresh(sample_role)
        assert sample_role.is_active is False

    def test_role_data_scope(self, db_session):
        role = Role(role_code="ROLE002", role_name="范围测试", data_scope="DEPT")
        db_session.add(role)
        db_session.commit()
        assert role.data_scope == "DEPT"

    def test_role_description(self, db_session):
        desc = "拥有系统全部权限的管理员角色"
        role = Role(role_code="ADMIN", role_name="系统管理员", description=desc)
        db_session.add(role)
        db_session.commit()
        assert role.description == desc

    def test_role_update(self, db_session, sample_role):
        sample_role.role_name = "更新后的角色"
        sample_role.description = "新的描述"
        db_session.commit()
        db_session.refresh(sample_role)
        assert sample_role.role_name == "更新后的角色"

    def test_role_delete(self, db_session):
        role = Role(role_code="ROLE_DEL", role_name="待删除")
        db_session.add(role)
        db_session.commit()
        rid = role.id
        db_session.delete(role)
        db_session.commit()
        assert db_session.query(Role).filter_by(id=rid).first() is None

    def test_role_is_system(self, db_session):
        role = Role(role_code="SYS_ROLE", role_name="系统角色", is_system=True)
        db_session.add(role)
        db_session.commit()
        assert role.is_system is True

    def test_multiple_roles(self, db_session):
        db_session.add_all(
            [Role(role_code=f"ROLE{i:03d}", role_name=f"角色{i}") for i in range(1, 6)]
        )
        db_session.commit()
        assert db_session.query(Role).count() >= 5

    def test_role_hierarchy(self, db_session):
        parent = Role(role_code="PARENT_ROLE", role_name="父角色")
        db_session.add(parent)
        db_session.commit()
        child = Role(role_code="CHILD_ROLE", role_name="子角色", parent_id=parent.id)
        db_session.add(child)
        db_session.commit()
        assert child.parent_id == parent.id
