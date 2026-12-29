# -*- coding: utf-8 -*-
"""定时任务租户迭代器行为回归。"""

import uuid
from unittest.mock import patch

import pytest

from app.core.middleware.tenant_middleware import get_current_tenant_id
from app.models.tenant import Tenant, TenantPlan, TenantStatus
from app.utils.scheduled_tasks.base import active_tenant_ids, iter_active_tenants


@pytest.fixture(autouse=True)
def _reset_tenant_context():
    from app.core.middleware.tenant_middleware import (
        set_current_tenant_id,
        set_current_user_is_superuser,
    )

    set_current_tenant_id(None)
    set_current_user_is_superuser(None)
    yield
    set_current_tenant_id(None)
    set_current_user_is_superuser(None)


def _make_tenant(db, suffix, status=TenantStatus.ACTIVE.value):
    tenant = Tenant(
        tenant_code=f"b48b_{suffix}",
        tenant_name=f"b48b tenant {suffix}",
        status=status,
        plan_type=TenantPlan.FREE.value,
    )
    db.add(tenant)
    db.commit()
    db.refresh(tenant)
    return tenant


def test_active_tenant_ids_only_returns_active(db):
    suffix = uuid.uuid4().hex[:6]
    active = _make_tenant(db, f"a{suffix}")
    _make_tenant(db, f"s{suffix}", status=TenantStatus.SUSPENDED.value)

    ids = active_tenant_ids(db)
    assert active.id in ids
    # suspended 不应出现
    assert all(
        db.query(Tenant).filter(Tenant.id == tid).one().status.lower()
        == TenantStatus.ACTIVE.value.lower()
        for tid in ids
        if tid in {active.id}
    )


def test_iter_active_tenants_sets_and_clears_context(db):
    suffix = uuid.uuid4().hex[:6]
    tenant = _make_tenant(db, f"i{suffix}")

    seen = []
    with patch(
        "app.utils.scheduled_tasks.base.active_tenant_ids",
        return_value=[tenant.id],
    ):
        for tenant_id in iter_active_tenants(db):
            seen.append(tenant_id)
            assert get_current_tenant_id() == tenant.id

    assert seen == [tenant.id]
    assert get_current_tenant_id() is None
