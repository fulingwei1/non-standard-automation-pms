# -*- coding: utf-8 -*-
"""设备校准到期拦截与研发/生产折旧分摊单元测试。"""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models.base import Base
from app.models.equipment_calibration_depreciation import (
    CalibrationAsset,
    CalibrationAuditLog,
    CalibrationCertificate,
    DepreciationAllocation,
    DepreciationAllocationLine,
    EquipmentMachineHour,
)
from app.models.tenant import Tenant, TenantPlan, TenantStatus
from app.models.user import User
from app.services.equipment_calibration_depreciation.calibration import (
    CalibrationService,
)
from app.services.equipment_calibration_depreciation.constants import (
    STATUS_AVAILABLE,
    STATUS_EXPIRED,
    STATUS_WARNING,
)
from app.services.equipment_calibration_depreciation.depreciation import (
    DepreciationService,
    allocate_by_hours,
    monthly_straight_line,
)
from app.services.equipment_calibration_depreciation.machine_hours import (
    MachineHourService,
)


@pytest.fixture()
def session():
    engine = create_engine("sqlite:///:memory:")
    # 仅建本模块相关表 + 租户/用户最小依赖
    tables = [
        Tenant.__table__,
        User.__table__,
        CalibrationAsset.__table__,
        CalibrationCertificate.__table__,
        CalibrationAuditLog.__table__,
        EquipmentMachineHour.__table__,
        DepreciationAllocation.__table__,
        DepreciationAllocationLine.__table__,
    ]
    Base.metadata.create_all(bind=engine, tables=tables)
    Session = sessionmaker(bind=engine)
    db = Session()
    try:
        yield db
    finally:
        db.close()
        engine.dispose()


def _seed_tenant_user(db, code="ecd_t1"):
    tenant = Tenant(
        tenant_code=code,
        tenant_name=f"tenant {code}",
        status=TenantStatus.ACTIVE.value,
        plan_type=TenantPlan.FREE.value,
    )
    db.add(tenant)
    db.flush()
    user = User(
        username=f"u_{code}",
        email=f"{code}@example.com",
        password_hash="x",
        tenant_id=tenant.id,
        is_active=True,
    )
    db.add(user)
    db.flush()
    return tenant, user


class TestCalibrationLockAndRestore:
    def test_expire_auto_lock_and_pre_use_block(self, session):
        tenant, user = _seed_tenant_user(session)
        svc = CalibrationService(session, tenant.id)
        asset = svc.create_asset(
            {
                "asset_no": "EQ-EXP-1",
                "name": "过期万用表",
                "ownership_type": "RD_ONLY",
                "original_value": "10000",
                "residual_rate": "0.05",
                "depreciation_years": 5,
                "calibration_cycle_days": 365,
                "calibration_valid_until": date.today() - timedelta(days=1),
            },
            actor_id=user.id,
        )
        session.commit()

        assert asset.status == STATUS_EXPIRED
        assert asset.is_locked is True

        result = svc.pre_use_check(asset.id, actor_id=user.id, purpose="debug")
        assert result["allowed"] is False
        assert result["status"] == STATUS_EXPIRED

        logs = svc.list_audit_logs(asset.id)
        assert any(log.action == "PRE_USE_BLOCK" for log in logs)

    def test_warning_within_30_days(self, session):
        tenant, user = _seed_tenant_user(session, "ecd_warn")
        svc = CalibrationService(session, tenant.id)
        asset = svc.create_asset(
            {
                "asset_no": "EQ-WARN-1",
                "name": "临期仪器",
                "ownership_type": "PRODUCTION_ONLY",
                "original_value": "8000",
                "residual_rate": "0",
                "depreciation_years": 8,
                "calibration_valid_until": date.today() + timedelta(days=10),
            },
            actor_id=user.id,
        )
        assert asset.status == STATUS_WARNING
        assert asset.is_locked is False

    def test_certificate_upload_restores_available(self, session):
        tenant, user = _seed_tenant_user(session, "ecd_restore")
        svc = CalibrationService(session, tenant.id)
        asset = svc.create_asset(
            {
                "asset_no": "EQ-RST-1",
                "name": "复检仪器",
                "ownership_type": "SHARED",
                "original_value": "50000",
                "residual_rate": "0.05",
                "depreciation_years": 10,
                "calibration_cycle_days": 365,
                "calibration_valid_until": date.today() - timedelta(days=5),
            },
            actor_id=user.id,
        )
        assert asset.status == STATUS_EXPIRED

        restored = svc.upload_certificate(
            asset.id,
            {
                "certificate_no": "CERT-001",
                "calibrated_at": date.today(),
                "valid_until": date.today() + timedelta(days=365),
            },
            actor_id=user.id,
        )
        session.commit()
        assert restored.status == STATUS_AVAILABLE
        assert restored.is_locked is False
        assert any(log.action == "UNLOCK" for log in svc.list_audit_logs(asset.id))


class TestStraightLineDepreciation:
    def test_monthly_decimal_precision(self):
        # 120000 * (1-0.05) / (10*12) = 114000 / 120 = 950.00
        monthly = monthly_straight_line("120000", "0.05", 10)
        assert monthly == Decimal("950.00")
        assert str(monthly) == "950.00"

    def test_allocate_by_hours_remainder_on_last(self):
        monthly = Decimal("100.00")
        amounts = allocate_by_hours(
            monthly,
            [("A", Decimal("1")), ("B", Decimal("1")), ("C", Decimal("1"))],
        )
        assert sum(amounts, Decimal("0")) == monthly
        # 33.33 + 33.33 + 33.34
        assert amounts[0] == Decimal("33.33")
        assert amounts[1] == Decimal("33.33")
        assert amounts[2] == Decimal("33.34")


class TestSharedAllocationAndTenantIsolation:
    def test_shared_hours_split_and_sum(self, session):
        tenant, user = _seed_tenant_user(session, "ecd_share")
        cal = CalibrationService(session, tenant.id)
        hours = MachineHourService(session, tenant.id)
        depr = DepreciationService(session, tenant.id)

        asset = cal.create_asset(
            {
                "asset_no": "EQ-SHARE-1",
                "name": "三坐标",
                "ownership_type": "SHARED",
                "original_value": "120000",
                "residual_rate": "0.05",
                "depreciation_years": 10,
                "calibration_valid_until": date.today() + timedelta(days=100),
            },
            actor_id=user.id,
        )
        hours.register(
            {
                "asset_id": asset.id,
                "period": "2026-12",
                "target_type": "RD_PROJECT",
                "target_code": "RD-001",
                "target_name": "课题A",
                "hours": "30",
            },
            actor_id=user.id,
        )
        hours.register(
            {
                "asset_id": asset.id,
                "period": "2026-12",
                "target_type": "PRODUCTION_PROJECT",
                "target_code": "PJ-001",
                "target_name": "项目B",
                "hours": "70",
            },
            actor_id=user.id,
        )
        session.commit()

        headers = depr.generate_period("2026-12", actor_id=user.id)
        session.commit()
        assert len(headers) == 1
        header = headers[0]
        assert header.monthly_depreciation == Decimal("950.00")
        assert header.rd_amount + header.production_amount == header.monthly_depreciation
        # 30% / 70%
        assert header.rd_amount == Decimal("285.00")
        assert header.production_amount == Decimal("665.00")

        lines = (
            session.query(DepreciationAllocationLine)
            .filter(DepreciationAllocationLine.allocation_id == header.id)
            .all()
        )
        assert sum((Decimal(str(x.amount)) for x in lines), Decimal("0")) == Decimal(
            "950.00"
        )

    def test_rd_only_full_allocation(self, session):
        tenant, user = _seed_tenant_user(session, "ecd_rd")
        cal = CalibrationService(session, tenant.id)
        depr = DepreciationService(session, tenant.id)
        asset = cal.create_asset(
            {
                "asset_no": "EQ-RD-1",
                "name": "纯研发设备",
                "ownership_type": "RD_ONLY",
                "original_value": "120000",
                "residual_rate": "0.05",
                "depreciation_years": 10,
                "calibration_valid_until": date.today() + timedelta(days=200),
            },
            actor_id=user.id,
        )
        headers = depr.generate_period("2026-12", actor_id=user.id, asset_ids=[asset.id])
        assert headers[0].rd_amount == Decimal("950.00")
        assert headers[0].production_amount == Decimal("0.00")

    def test_tenant_isolation(self, session):
        t1, u1 = _seed_tenant_user(session, "ecd_iso_a")
        t2, u2 = _seed_tenant_user(session, "ecd_iso_b")
        svc1 = CalibrationService(session, t1.id)
        svc2 = CalibrationService(session, t2.id)
        a1 = svc1.create_asset(
            {
                "asset_no": "EQ-ISO",
                "name": "租户A设备",
                "ownership_type": "SHARED",
                "original_value": "10000",
                "residual_rate": "0",
                "depreciation_years": 5,
                "calibration_valid_until": date.today() + timedelta(days=40),
            },
            actor_id=u1.id,
        )
        a2 = svc2.create_asset(
            {
                "asset_no": "EQ-ISO",
                "name": "租户B设备",
                "ownership_type": "SHARED",
                "original_value": "20000",
                "residual_rate": "0",
                "depreciation_years": 5,
                "calibration_valid_until": date.today() + timedelta(days=40),
            },
            actor_id=u2.id,
        )
        session.commit()

        listed1 = svc1.list_assets()
        listed2 = svc2.list_assets()
        assert [x.id for x in listed1] == [a1.id]
        assert [x.id for x in listed2] == [a2.id]

        with pytest.raises(ValueError):
            svc1.get_asset(a2.id)
