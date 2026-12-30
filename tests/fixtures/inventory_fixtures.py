"""Tenant fixture shared by the inventory and stock-count service tests."""

import pytest
from sqlalchemy.orm import Session

from app.models.tenant import Tenant


@pytest.fixture
def test_tenant(db: Session) -> Tenant:
    tenant = Tenant(tenant_code="TEST-INVENTORY", tenant_name="库存测试租户")
    db.add(tenant)
    db.flush()
    return tenant
