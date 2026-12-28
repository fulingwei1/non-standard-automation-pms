# -*- coding: utf-8 -*-
"""仪器台账维护、校准到期预警与使用前硬拦截。"""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.equipment_calibration_depreciation import (
    CalibrationAsset,
    CalibrationAuditLog,
    CalibrationCertificate,
)
from app.services.equipment_calibration_depreciation.constants import (
    ACTION_CERT_UPLOAD,
    ACTION_CREATE,
    ACTION_PRE_USE_ALLOW,
    ACTION_PRE_USE_BLOCK,
    ACTION_STATUS_REFRESH,
    ACTION_UNLOCK,
    ACTION_UPDATE,
    CATEGORIES,
    MONEY_QUANT,
    OWNERSHIP_TYPES,
    STATUS_AVAILABLE,
    STATUS_EXPIRED,
    STATUS_RETIRED,
    STATUS_WARNING,
    WARNING_DAYS,
)


def _money(value: Any) -> Decimal:
    return Decimal(str(value)).quantize(MONEY_QUANT)


def _rate(value: Any) -> Decimal:
    return Decimal(str(value))


class CalibrationService:
    """设备/仪器台账与计量校准拦截。"""

    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id

    def _base_query(self):
        return self.db.query(CalibrationAsset).filter(
            CalibrationAsset.tenant_id == self.tenant_id,
            CalibrationAsset.is_active.is_(True),
        )

    def _audit(
        self,
        asset_id: int,
        action: str,
        actor_id: Optional[int],
        detail: str,
    ) -> CalibrationAuditLog:
        log = CalibrationAuditLog(
            tenant_id=self.tenant_id,
            asset_id=asset_id,
            actor_id=actor_id,
            action=action,
            detail=detail,
            created_at=datetime.now(timezone.utc),
        )
        self.db.add(log)
        return log

    @staticmethod
    def resolve_status(
        valid_until: Optional[date],
        today: Optional[date] = None,
        retired: bool = False,
    ) -> Dict[str, Any]:
        """根据有效期计算状态与锁定标记。"""
        if retired:
            return {"status": STATUS_RETIRED, "is_locked": False}
        today = today or date.today()
        if valid_until is None:
            return {"status": STATUS_WARNING, "is_locked": False}
        if valid_until < today:
            return {"status": STATUS_EXPIRED, "is_locked": True}
        if valid_until <= today + timedelta(days=WARNING_DAYS):
            return {"status": STATUS_WARNING, "is_locked": False}
        return {"status": STATUS_AVAILABLE, "is_locked": False}

    def refresh_status(
        self,
        asset: CalibrationAsset,
        actor_id: Optional[int] = None,
        today: Optional[date] = None,
        write_audit: bool = True,
    ) -> CalibrationAsset:
        resolved = self.resolve_status(
            asset.calibration_valid_until,
            today=today,
            retired=asset.status == STATUS_RETIRED,
        )
        if asset.status == STATUS_RETIRED:
            return asset
        old = asset.status
        asset.status = resolved["status"]
        asset.is_locked = resolved["is_locked"]
        if write_audit and old != asset.status:
            self._audit(
                asset.id,
                ACTION_STATUS_REFRESH,
                actor_id,
                f"status {old} -> {asset.status}, locked={asset.is_locked}",
            )
        return asset

    def refresh_all(self, actor_id: Optional[int] = None, today: Optional[date] = None) -> int:
        count = 0
        for asset in self._base_query().all():
            before = (asset.status, asset.is_locked)
            self.refresh_status(asset, actor_id=actor_id, today=today)
            if (asset.status, asset.is_locked) != before:
                count += 1
        self.db.flush()
        return count

    def create_asset(self, data: Dict[str, Any], actor_id: int) -> CalibrationAsset:
        ownership = data["ownership_type"]
        category = data.get("category", "INSTRUMENT")
        if ownership not in OWNERSHIP_TYPES:
            raise ValueError(f"无效归属类型: {ownership}")
        if category not in CATEGORIES:
            raise ValueError(f"无效设备类别: {category}")
        residual = _rate(data.get("residual_rate", 0))
        if residual < 0 or residual >= 1:
            raise ValueError("残值率须满足 0 <= rate < 1")
        years = int(data["depreciation_years"])
        if years <= 0:
            raise ValueError("折旧年限须大于 0")

        exists = (
            self.db.query(CalibrationAsset)
            .filter(
                CalibrationAsset.tenant_id == self.tenant_id,
                CalibrationAsset.asset_no == data["asset_no"],
            )
            .first()
        )
        if exists:
            raise ValueError(f"资产编号已存在: {data['asset_no']}")

        asset = CalibrationAsset(
            tenant_id=self.tenant_id,
            asset_no=data["asset_no"],
            name=data["name"],
            category=category,
            ownership_type=ownership,
            original_value=_money(data["original_value"]),
            residual_rate=residual,
            depreciation_years=years,
            calibration_cycle_days=int(data.get("calibration_cycle_days", 365)),
            last_calibration_date=data.get("last_calibration_date"),
            calibration_valid_until=data.get("calibration_valid_until"),
            remark=data.get("remark"),
            is_active=True,
        )
        resolved = self.resolve_status(asset.calibration_valid_until)
        asset.status = resolved["status"]
        asset.is_locked = resolved["is_locked"]
        self.db.add(asset)
        self.db.flush()
        self._audit(asset.id, ACTION_CREATE, actor_id, f"created asset {asset.asset_no}")
        self.db.flush()
        return asset

    def update_asset(
        self, asset_id: int, data: Dict[str, Any], actor_id: int
    ) -> CalibrationAsset:
        asset = self.get_asset(asset_id)
        for key in (
            "name",
            "category",
            "ownership_type",
            "calibration_cycle_days",
            "remark",
        ):
            if key in data and data[key] is not None:
                setattr(asset, key, data[key])
        if "original_value" in data and data["original_value"] is not None:
            asset.original_value = _money(data["original_value"])
        if "residual_rate" in data and data["residual_rate"] is not None:
            residual = _rate(data["residual_rate"])
            if residual < 0 or residual >= 1:
                raise ValueError("残值率须满足 0 <= rate < 1")
            asset.residual_rate = residual
        if "depreciation_years" in data and data["depreciation_years"] is not None:
            years = int(data["depreciation_years"])
            if years <= 0:
                raise ValueError("折旧年限须大于 0")
            asset.depreciation_years = years
        if asset.ownership_type not in OWNERSHIP_TYPES:
            raise ValueError(f"无效归属类型: {asset.ownership_type}")
        if asset.category not in CATEGORIES:
            raise ValueError(f"无效设备类别: {asset.category}")
        self.refresh_status(asset, actor_id=actor_id, write_audit=False)
        self._audit(asset.id, ACTION_UPDATE, actor_id, "updated asset fields")
        self.db.flush()
        return asset

    def get_asset(self, asset_id: int) -> CalibrationAsset:
        asset = self._base_query().filter(CalibrationAsset.id == asset_id).first()
        if not asset:
            raise ValueError("设备台账不存在")
        return asset

    def list_assets(
        self,
        *,
        keyword: Optional[str] = None,
        status: Optional[str] = None,
        ownership_type: Optional[str] = None,
    ) -> List[CalibrationAsset]:
        self.refresh_all()
        q = self._base_query()
        if status:
            q = q.filter(CalibrationAsset.status == status)
        if ownership_type:
            q = q.filter(CalibrationAsset.ownership_type == ownership_type)
        if keyword:
            like = f"%{keyword}%"
            q = q.filter(
                (CalibrationAsset.asset_no.ilike(like))
                | (CalibrationAsset.name.ilike(like))
            )
        return q.order_by(CalibrationAsset.asset_no.asc()).all()

    def pre_use_check(
        self,
        asset_id: int,
        actor_id: Optional[int] = None,
        purpose: str = "inspection",
        today: Optional[date] = None,
    ) -> Dict[str, Any]:
        """使用前校验：过期仪器硬拦截。"""
        asset = self.get_asset(asset_id)
        self.refresh_status(asset, actor_id=actor_id, today=today)
        allowed = asset.status != STATUS_EXPIRED and not asset.is_locked
        if allowed:
            self._audit(
                asset.id,
                ACTION_PRE_USE_ALLOW,
                actor_id,
                f"pre-use allowed for {purpose}",
            )
            self.db.flush()
            return {
                "allowed": True,
                "asset_id": asset.id,
                "asset_no": asset.asset_no,
                "status": asset.status,
                "is_locked": asset.is_locked,
                "message": "校准有效，允许用于检验/调试",
            }
        self._audit(
            asset.id,
            ACTION_PRE_USE_BLOCK,
            actor_id,
            f"pre-use blocked for {purpose}: CALIBRATION_EXPIRED",
        )
        self.db.flush()
        return {
            "allowed": False,
            "asset_id": asset.id,
            "asset_no": asset.asset_no,
            "status": asset.status,
            "is_locked": True,
            "message": "校准已过期，禁止用于检验或调试，请上传校准证书后复检恢复",
        }

    def upload_certificate(
        self,
        asset_id: int,
        data: Dict[str, Any],
        actor_id: int,
    ) -> CalibrationAsset:
        """上传校准证书并恢复可用。"""
        asset = self.get_asset(asset_id)
        calibrated_at = data["calibrated_at"]
        if isinstance(calibrated_at, str):
            calibrated_at = date.fromisoformat(calibrated_at)
        valid_until = data.get("valid_until")
        if valid_until is None:
            valid_until = calibrated_at + timedelta(days=asset.calibration_cycle_days)
        elif isinstance(valid_until, str):
            valid_until = date.fromisoformat(valid_until)
        if valid_until < calibrated_at:
            raise ValueError("校准有效期不得早于校准日期")

        cert = CalibrationCertificate(
            tenant_id=self.tenant_id,
            asset_id=asset.id,
            certificate_no=data["certificate_no"],
            file_url=data.get("file_url"),
            calibrated_at=calibrated_at,
            valid_until=valid_until,
            uploaded_by=actor_id,
            note=data.get("note"),
        )
        self.db.add(cert)

        asset.last_calibration_date = calibrated_at
        asset.calibration_valid_until = valid_until
        self.refresh_status(asset, actor_id=actor_id, write_audit=False)
        asset.is_locked = asset.status == STATUS_EXPIRED
        self._audit(
            asset.id,
            ACTION_CERT_UPLOAD,
            actor_id,
            f"certificate {cert.certificate_no}, valid_until={valid_until}",
        )
        if not asset.is_locked:
            self._audit(
                asset.id,
                ACTION_UNLOCK,
                actor_id,
                f"restored to {asset.status}",
            )
        self.db.flush()
        return asset

    def list_audit_logs(self, asset_id: int) -> List[CalibrationAuditLog]:
        self.get_asset(asset_id)
        return (
            self.db.query(CalibrationAuditLog)
            .filter(
                CalibrationAuditLog.tenant_id == self.tenant_id,
                CalibrationAuditLog.asset_id == asset_id,
            )
            .order_by(CalibrationAuditLog.created_at.desc(), CalibrationAuditLog.id.desc())
            .all()
        )
