# -*- coding: utf-8 -*-
"""共用设备机时登记。"""

from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.equipment_calibration_depreciation import (
    CalibrationAsset,
    EquipmentMachineHour,
)
from app.services.equipment_calibration_depreciation.constants import (
    HOUR_QUANT,
    OWNERSHIP_SHARED,
    TARGET_TYPES,
)


def _hours(value: Any) -> Decimal:
    hours = Decimal(str(value)).quantize(HOUR_QUANT)
    if hours <= 0:
        raise ValueError("机时须大于 0")
    return hours


class MachineHourService:
    """设备机时登记服务。"""

    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id

    def _get_asset(self, asset_id: int) -> CalibrationAsset:
        asset = (
            self.db.query(CalibrationAsset)
            .filter(
                CalibrationAsset.tenant_id == self.tenant_id,
                CalibrationAsset.id == asset_id,
                CalibrationAsset.is_active.is_(True),
            )
            .first()
        )
        if not asset:
            raise ValueError("设备台账不存在")
        return asset

    def register(self, data: Dict[str, Any], actor_id: int) -> EquipmentMachineHour:
        asset = self._get_asset(int(data["asset_id"]))
        target_type = data["target_type"]
        if target_type not in TARGET_TYPES:
            raise ValueError(f"无效对象类型: {target_type}")
        period = data["period"]
        if len(period) != 7 or period[4] != "-":
            raise ValueError("period 须为 YYYY-MM")

        if asset.ownership_type != OWNERSHIP_SHARED:
            # 非共用设备也可登记机时，但折旧仍按归属 100% 归集
            pass

        row = EquipmentMachineHour(
            tenant_id=self.tenant_id,
            asset_id=asset.id,
            period=period,
            target_type=target_type,
            target_id=data.get("target_id"),
            target_code=data["target_code"],
            target_name=data.get("target_name"),
            hours=_hours(data["hours"]),
            recorded_by=actor_id,
            note=data.get("note"),
        )
        self.db.add(row)
        self.db.flush()
        return row

    def list_hours(
        self,
        *,
        period: Optional[str] = None,
        asset_id: Optional[int] = None,
    ) -> List[EquipmentMachineHour]:
        q = self.db.query(EquipmentMachineHour).filter(
            EquipmentMachineHour.tenant_id == self.tenant_id
        )
        if period:
            q = q.filter(EquipmentMachineHour.period == period)
        if asset_id is not None:
            q = q.filter(EquipmentMachineHour.asset_id == asset_id)
        return q.order_by(
            EquipmentMachineHour.period.desc(),
            EquipmentMachineHour.asset_id.asc(),
            EquipmentMachineHour.id.asc(),
        ).all()
