# -*- coding: utf-8 -*-
"""样机台账 CRUD 与状态流转。"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException
from sqlalchemy.orm import joinedload

from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.models.rd_prototype import (
    RdPrototype,
    RdPrototypeMovement,
    RdPrototypeStatusLog,
)
from app.models.user import User
from app.utils.number_generator import generate_sequential_no

from .base import RdPrototypeBaseService
from .constants import MOVEMENT_TYPES, PROTOTYPE_SOURCES, PROTOTYPE_STATUSES, PROTOTYPE_TRANSITIONS


class PrototypeOpsMixin(RdPrototypeBaseService):
    """样机台账操作。"""

    def create_prototype(self, data: Dict[str, Any], user: User) -> RdPrototype:
        tenant_id = self._require_tenant(user)
        if tenant_id is None:
            raise HTTPException(status_code=403, detail="超管需指定租户后操作")
        source = data.get("source") or "SELF_MADE"
        if source not in PROTOTYPE_SOURCES:
            raise HTTPException(status_code=422, detail="无效的样机来源")
        self._validate_rd_project(data.get("rd_project_id"), user)

        prototype_no = generate_sequential_no(
            self.db, RdPrototype, "prototype_no", "RDP", separator="-"
        )
        now = datetime.now()
        inbound_date = data.get("inbound_date") or date.today()
        item = RdPrototype(
            tenant_id=tenant_id,
            prototype_no=prototype_no,
            name=data["name"],
            spec_model=data.get("spec_model"),
            source=source,
            rd_project_id=data.get("rd_project_id"),
            material_cost=data.get("material_cost") or Decimal("0"),
            status="DEVELOPING",
            custodian_id=data.get("custodian_id"),
            custodian_name=data.get("custodian_name"),
            storage_location=data.get("storage_location"),
            inbound_date=inbound_date,
            remark=data.get("remark"),
            created_by=user.id,
        )
        self.db.add(item)
        self.db.flush()
        self.db.add(
            RdPrototypeStatusLog(
                tenant_id=tenant_id,
                prototype_id=item.id,
                from_status=None,
                to_status="DEVELOPING",
                changed_by=user.id,
                changed_at=now,
                basis_note="创建样机台账",
            )
        )
        self.db.add(
            RdPrototypeMovement(
                tenant_id=tenant_id,
                prototype_id=item.id,
                movement_type="INBOUND",
                to_location=item.storage_location,
                to_custodian=item.custodian_name,
                note="样机入库登记",
                recorded_by=user.id,
                recorded_at=now,
            )
        )
        self.db.commit()
        self.db.refresh(item)
        return item

    def update_prototype(
        self, prototype_id: int, data: Dict[str, Any], user: User
    ) -> RdPrototype:
        item = self._get_prototype(prototype_id, user)
        if item.status in {"SOLD", "SCRAPPED"}:
            raise HTTPException(status_code=400, detail="终态样机不可修改基础信息")
        if data.get("source") and data["source"] not in PROTOTYPE_SOURCES:
            raise HTTPException(status_code=422, detail="无效的样机来源")
        if "rd_project_id" in data:
            self._validate_rd_project(data.get("rd_project_id"), user)

        now = datetime.now()
        old_location = item.storage_location
        old_custodian = item.custodian_name
        for field in (
            "name",
            "spec_model",
            "source",
            "rd_project_id",
            "material_cost",
            "custodian_id",
            "custodian_name",
            "storage_location",
            "inbound_date",
            "remark",
        ):
            if field in data and data[field] is not None:
                setattr(item, field, data[field])

        if data.get("storage_location") and data["storage_location"] != old_location:
            self.db.add(
                RdPrototypeMovement(
                    tenant_id=item.tenant_id,
                    prototype_id=item.id,
                    movement_type="LOCATION_CHANGE",
                    from_location=old_location,
                    to_location=data["storage_location"],
                    from_custodian=old_custodian,
                    to_custodian=item.custodian_name,
                    note="存放位置变更",
                    recorded_by=user.id,
                    recorded_at=now,
                )
            )
        if data.get("custodian_name") and data["custodian_name"] != old_custodian:
            self.db.add(
                RdPrototypeMovement(
                    tenant_id=item.tenant_id,
                    prototype_id=item.id,
                    movement_type="CUSTODIAN_CHANGE",
                    from_location=item.storage_location,
                    to_location=item.storage_location,
                    from_custodian=old_custodian,
                    to_custodian=data["custodian_name"],
                    note="保管人变更",
                    recorded_by=user.id,
                    recorded_at=now,
                )
            )
        self.db.commit()
        self.db.refresh(item)
        return item

    def change_status(
        self, prototype_id: int, data: Dict[str, Any], user: User
    ) -> RdPrototype:
        item = self._get_prototype(prototype_id, user)
        to_status = data.get("to_status")
        if to_status not in PROTOTYPE_STATUSES:
            raise HTTPException(status_code=422, detail="无效的目标状态")
        allowed = PROTOTYPE_TRANSITIONS.get(item.status, frozenset())
        if to_status not in allowed:
            raise HTTPException(
                status_code=400,
                detail=f"不允许从 {item.status} 变更为 {to_status}",
            )
        now = datetime.now()
        from_status = item.status
        item.status = to_status
        self.db.add(
            RdPrototypeStatusLog(
                tenant_id=item.tenant_id,
                prototype_id=item.id,
                from_status=from_status,
                to_status=to_status,
                changed_by=user.id,
                changed_at=now,
                approval_ref=data.get("approval_ref"),
                basis_note=data.get("basis_note") or "状态变更",
            )
        )
        self.db.add(
            RdPrototypeMovement(
                tenant_id=item.tenant_id,
                prototype_id=item.id,
                movement_type="DISPOSITION",
                from_location=item.storage_location,
                to_location=item.storage_location,
                from_custodian=item.custodian_name,
                to_custodian=item.custodian_name,
                note=f"状态 {from_status} → {to_status}",
                recorded_by=user.id,
                recorded_at=now,
            )
        )
        self.db.commit()
        self.db.refresh(item)
        return item

    def add_movement(
        self, prototype_id: int, data: Dict[str, Any], user: User
    ) -> RdPrototypeMovement:
        item = self._get_prototype(prototype_id, user)
        movement_type = data.get("movement_type")
        if movement_type not in MOVEMENT_TYPES:
            raise HTTPException(status_code=422, detail="无效的变更类型")
        now = datetime.now()
        movement = RdPrototypeMovement(
            tenant_id=item.tenant_id,
            prototype_id=item.id,
            movement_type=movement_type,
            from_location=item.storage_location,
            to_location=data.get("to_location") or item.storage_location,
            from_custodian=item.custodian_name,
            to_custodian=data.get("to_custodian") or item.custodian_name,
            note=data.get("note"),
            recorded_by=user.id,
            recorded_at=now,
        )
        if data.get("to_location"):
            item.storage_location = data["to_location"]
        if data.get("to_custodian"):
            item.custodian_name = data["to_custodian"]
        self.db.add(movement)
        self.db.commit()
        self.db.refresh(movement)
        return movement

    def get_prototype(self, prototype_id: int, user: User) -> RdPrototype:
        query = (
            self.db.query(RdPrototype)
            .options(
                joinedload(RdPrototype.status_logs),
                joinedload(RdPrototype.movements),
            )
            .filter(RdPrototype.id == prototype_id, RdPrototype.is_active.is_(True))
        )
        query = self._tenant_filter(query, RdPrototype, user)
        item = query.first()
        if not item:
            raise HTTPException(status_code=404, detail="样机不存在")
        return item

    def list_prototypes(
        self,
        user: User,
        *,
        keyword: Optional[str] = None,
        status_filter: Optional[str] = None,
        rd_project_id: Optional[int] = None,
        offset: int = 0,
        limit: int = 20,
    ) -> Tuple[List[RdPrototype], int]:
        query = self.db.query(RdPrototype).filter(RdPrototype.is_active.is_(True))
        query = self._tenant_filter(query, RdPrototype, user)
        if status_filter:
            query = query.filter(RdPrototype.status == status_filter)
        if rd_project_id:
            query = query.filter(RdPrototype.rd_project_id == rd_project_id)
        query = apply_keyword_filter(
            query,
            RdPrototype,
            keyword or "",
            ["prototype_no", "name", "spec_model", "custodian_name", "storage_location"],
        )
        total = query.count()
        rows = apply_pagination(
            query.order_by(RdPrototype.id.desc()), offset, limit
        ).all()
        return rows, total
