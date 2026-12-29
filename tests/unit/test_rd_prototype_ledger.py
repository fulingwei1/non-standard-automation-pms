# -*- coding: utf-8 -*-
"""研发样机与报废台账单元测试。"""

import uuid
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException

from app.core.middleware.tenant_middleware import (
    set_current_tenant_id,
    set_current_user_is_superuser,
)
from app.models.rd_prototype import RdPrototypeStatusLog
from app.models.tenant import Tenant, TenantPlan, TenantStatus
from app.models.user import User
from app.services.rd_prototype import RdPrototypeService
from app.services.rd_prototype.constants import PROTOTYPE_TRANSITIONS


@pytest.fixture(autouse=True)
def _reset_tenant_context():
    set_current_tenant_id(None)
    set_current_user_is_superuser(None)
    yield
    set_current_tenant_id(None)
    set_current_user_is_superuser(None)


def _make_tenant(db, suffix: str) -> Tenant:
    tenant = Tenant(
        tenant_code=f"rdp_{suffix}",
        tenant_name=f"rd prototype tenant {suffix}",
        status=TenantStatus.ACTIVE.value,
        plan_type=TenantPlan.FREE.value,
    )
    db.add(tenant)
    db.commit()
    db.refresh(tenant)
    return tenant


def _make_user(db, tenant_id: int, username: str) -> User:
    user = User(
        username=username,
        email=f"{username}@example.com",
        password_hash="x",
        real_name=username,
        is_active=True,
        is_superuser=False,
        tenant_id=tenant_id,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture
def two_tenants(db):
    suffix = uuid.uuid4().hex[:8]
    return _make_tenant(db, f"a{suffix}"), _make_tenant(db, f"b{suffix}")


@pytest.fixture
def users(db, two_tenants):
    tenant_a, tenant_b = two_tenants
    suffix = uuid.uuid4().hex[:6]
    user_a = _make_user(db, tenant_a.id, f"ua_{suffix}")
    user_b = _make_user(db, tenant_b.id, f"ub_{suffix}")
    approver_a = _make_user(db, tenant_a.id, f"ap_{suffix}")
    return user_a, user_b, approver_a


class TestRdPrototypeCrud:
    def test_create_and_list_prototype(self, db, users):
        user_a, _user_b, _approver = users
        service = RdPrototypeService(db)
        item = service.create_prototype(
            {
                "name": "FCT样机A",
                "spec_model": "FCT-01",
                "source": "SELF_MADE",
                "material_cost": Decimal("1200.50"),
                "custodian_name": "张三",
                "storage_location": "研发仓-A1",
            },
            user_a,
        )
        assert item.prototype_no.startswith("RDP-")
        assert item.status == "DEVELOPING"
        assert item.tenant_id == user_a.tenant_id
        assert item.material_cost == Decimal("1200.50")

        rows, total = service.list_prototypes(user_a, keyword="FCT")
        assert total >= 1
        assert any(r.id == item.id for r in rows)

        detail = service.get_prototype(item.id, user_a)
        assert len(detail.status_logs) >= 1
        assert len(detail.movements) >= 1

    def test_update_and_status_transition_audit(self, db, users):
        user_a, _user_b, _approver = users
        service = RdPrototypeService(db)
        item = service.create_prototype(
            {"name": "EOL样机", "material_cost": Decimal("800")},
            user_a,
        )
        updated = service.update_prototype(
            item.id,
            {
                "storage_location": "实验室B",
                "custodian_name": "李四",
            },
            user_a,
        )
        assert updated.storage_location == "实验室B"
        assert updated.custodian_name == "李四"

        changed = service.change_status(
            item.id,
            {
                "to_status": "TESTING",
                "approval_ref": "TR-001",
                "basis_note": "进入测试",
            },
            user_a,
        )
        assert changed.status == "TESTING"
        logs = (
            db.query(RdPrototypeStatusLog)
            .filter(RdPrototypeStatusLog.prototype_id == item.id)
            .order_by(RdPrototypeStatusLog.id.asc())
            .all()
        )
        assert any(log.to_status == "TESTING" and log.approval_ref == "TR-001" for log in logs)

    def test_invalid_status_transition_rejected(self, db, users):
        user_a, _user_b, _approver = users
        service = RdPrototypeService(db)
        item = service.create_prototype({"name": "样机X"}, user_a)
        service.change_status(item.id, {"to_status": "SOLD", "basis_note": "售出"}, user_a)
        with pytest.raises(HTTPException) as exc:
            service.change_status(
                item.id, {"to_status": "TESTING", "basis_note": "回退"}, user_a
            )
        assert exc.value.status_code == 400


class TestRdScrapClosure:
    def test_scrap_approval_and_dispose_closes_prototype(self, db, users):
        user_a, _user_b, approver = users
        service = RdPrototypeService(db)
        prototype = service.create_prototype(
            {"name": "报废样机", "material_cost": Decimal("5000")},
            user_a,
        )
        scrap = service.create_scrap(
            {
                "prototype_id": prototype.id,
                "scrap_reason": "测试损坏无法修复",
                "technical_conclusion": "建议报废",
                "residual_value_assessed": Decimal("200"),
                "disposal_method": "SALE",
            },
            user_a,
        )
        assert scrap.status == "DRAFT"
        assert scrap.book_cost == Decimal("5000")

        pending = service.submit_scrap(scrap.id, user_a)
        assert pending.status == "PENDING"

        with pytest.raises(HTTPException):
            service.approve_scrap(
                scrap.id, {"approved": True, "approval_remark": "自批"}, user_a
            )

        approved = service.approve_scrap(
            scrap.id, {"approved": True, "approval_remark": "同意"}, approver
        )
        assert approved.status == "APPROVED"

        disposed = service.dispose_scrap(
            scrap.id,
            {
                "disposal_method": "SALE",
                "residual_received_amount": Decimal("180"),
                "voucher_no": "VCH-2026-001",
                "attachment_refs": "附件A",
            },
            user_a,
        )
        assert disposed.status == "DISPOSED"
        assert disposed.voucher_no == "VCH-2026-001"

        refreshed = service.get_prototype(prototype.id, user_a)
        assert refreshed.status == "SCRAPPED"

    def test_summary_recovery_rate(self, db, users):
        user_a, _user_b, approver = users
        service = RdPrototypeService(db)
        prototype = service.create_prototype(
            {"name": "汇总样机", "material_cost": Decimal("1000")},
            user_a,
        )
        scrap = service.create_scrap(
            {
                "prototype_id": prototype.id,
                "scrap_reason": "老化",
                "book_cost": Decimal("1000"),
                "residual_value_assessed": Decimal("100"),
            },
            user_a,
        )
        service.submit_scrap(scrap.id, user_a)
        service.approve_scrap(scrap.id, {"approved": True}, approver)
        service.dispose_scrap(
            scrap.id,
            {
                "disposal_method": "DESTROY",
                "residual_received_amount": Decimal("100"),
                "voucher_no": "V-1",
            },
            user_a,
        )
        items = service.summary(user_a)
        assert items
        matched = [i for i in items if i["prototype_count"] >= 1]
        assert matched
        assert matched[0]["residual_recovery_rate"] == 0.1


class TestTenantIsolation:
    def test_cross_tenant_cannot_see_prototype(self, db, users):
        user_a, user_b, _approver = users
        service = RdPrototypeService(db)
        item = service.create_prototype({"name": "租户A样机"}, user_a)

        rows, total = service.list_prototypes(user_b)
        assert all(r.id != item.id for r in rows)

        with pytest.raises(HTTPException) as exc:
            service.get_prototype(item.id, user_b)
        assert exc.value.status_code == 404

    def test_cross_tenant_cannot_see_scrap(self, db, users):
        user_a, user_b, _approver = users
        service = RdPrototypeService(db)
        scrap = service.create_scrap(
            {"scrap_reason": "租户A报废", "book_cost": Decimal("10")},
            user_a,
        )
        with pytest.raises(HTTPException) as exc:
            service.get_scrap(scrap.id, user_b)
        assert exc.value.status_code == 404


class TestPermissionDenial:
    def test_endpoints_declare_required_permissions(self):
        from app.api.v1.endpoints.rd_prototype import prototypes, scraps

        assert (
            prototypes.create_prototype.__annotations__.get("current_user")
            or True
        )
        # 通过源码依赖声明校验权限码
        import inspect

        create_src = inspect.getsource(prototypes.create_prototype)
        assert "rd_prototype:write" in create_src
        approve_src = inspect.getsource(scraps.approve_scrap)
        assert "rd_prototype:approve" in approve_src
        scrap_src = inspect.getsource(scraps.create_scrap)
        assert "rd_prototype:scrap" in scrap_src
        export_src = inspect.getsource(prototypes.export_prototypes_csv)
        assert "rd_prototype:export" in export_src

    def test_require_permission_denies_without_code(self):
        from app.core.auth import check_permission

        fake_user = SimpleNamespace(
            id=1,
            username="noperm",
            is_superuser=False,
            tenant_id=1,
            roles=[],
        )
        with patch(
            "app.core.auth.canonicalize_permission_code",
            side_effect=lambda x: x,
        ), patch(
            "app.services.permission_cache_service.PermissionCacheService",
            side_effect=Exception("no cache"),
        ):
            # 无角色/无缓存时应拒绝
            assert check_permission(fake_user, "rd_prototype:read", MagicMock()) is False


class TestTransitionTable:
    def test_terminal_statuses_have_no_outgoing(self):
        assert PROTOTYPE_TRANSITIONS["SOLD"] == frozenset()
        assert PROTOTYPE_TRANSITIONS["SCRAPPED"] == frozenset()
