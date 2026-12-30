# -*- coding: utf-8 -*-
"""装箱发运与客户签收闭环服务。"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional, Tuple

from sqlalchemy.orm import Session

from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.models.assembly_shipping import ShipmentOrder, ShipmentPackingItem
from app.models.project import Machine, Project
from app.schemas.assembly_shipping import (
    FinanceOverrideRequest,
    PackingItemCreate,
    ShipmentArriveRequest,
    ShipmentCreate,
    ShipmentShipRequest,
    ShipmentSignRequest,
)
from app.services.assembly_shipping.constants import (
    PACKING_CATEGORIES,
    SHIPMENT_STATUSES,
    SHIPMENT_TRANSITIONS,
)
from app.services.assembly_shipping.gate_service import ShipmentDualGateService
from app.utils.number_generator import generate_sequential_no


class ShipmentOrderService:
    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id
        self.gate = ShipmentDualGateService(db, tenant_id)

    def list_shipments(
        self,
        *,
        project_id: Optional[int] = None,
        machine_id: Optional[int] = None,
        status: Optional[str] = None,
        keyword: Optional[str] = None,
        offset: int = 0,
        limit: int = 20,
    ) -> Tuple[List[ShipmentOrder], int]:
        query = self.db.query(ShipmentOrder).filter(
            ShipmentOrder.tenant_id == self.tenant_id
        )
        if project_id:
            query = query.filter(ShipmentOrder.project_id == project_id)
        if machine_id:
            query = query.filter(ShipmentOrder.machine_id == machine_id)
        if status:
            query = query.filter(ShipmentOrder.status == status)
        query = apply_keyword_filter(
            query,
            ShipmentOrder,
            keyword,
            ["shipment_no", "carrier_name", "tracking_no", "signed_by_name", "remark"],
        )
        query = query.order_by(ShipmentOrder.id.desc())
        total = query.count()
        rows = apply_pagination(query, offset, limit).all()
        return rows, total

    def get_shipment(self, shipment_id: int) -> ShipmentOrder:
        row = (
            self.db.query(ShipmentOrder)
            .filter(
                ShipmentOrder.id == shipment_id,
                ShipmentOrder.tenant_id == self.tenant_id,
            )
            .first()
        )
        if not row:
            raise ValueError("发运单不存在")
        return row

    def create_shipment(
        self, data: ShipmentCreate, created_by: int
    ) -> ShipmentOrder:
        project = (
            self.db.query(Project)
            .filter(Project.id == data.project_id, Project.tenant_id == self.tenant_id)
            .first()
        )
        if not project:
            raise ValueError("项目不存在或不属于当前租户")
        if data.machine_id:
            machine = (
                self.db.query(Machine)
                .filter(
                    Machine.id == data.machine_id,
                    Machine.project_id == data.project_id,
                    (Machine.tenant_id == self.tenant_id) | (Machine.tenant_id.is_(None)),
                )
                .first()
            )
            if not machine:
                raise ValueError("机台不存在或不属于该项目")

        shipment_no = generate_sequential_no(
            self.db,
            ShipmentOrder,
            "shipment_no",
            "SHP",
            date_format="%y%m%d",
            seq_length=3,
            separator="-",
            tenant_id=self.tenant_id,
        )
        shipment = ShipmentOrder(
            tenant_id=self.tenant_id,
            shipment_no=shipment_no,
            project_id=data.project_id,
            machine_id=data.machine_id,
            status="DRAFT",
            remark=data.remark,
            created_by=created_by,
            finance_arrears_amount=Decimal("0"),
        )
        self._apply_gate_snapshot(shipment)
        self.db.add(shipment)
        self.db.flush()

        for idx, item in enumerate(data.packing_items or []):
            self._add_packing_item(shipment, item, sort_order=item.sort_order or idx)

        self.db.commit()
        self.db.refresh(shipment)
        return shipment

    def pass_gate(self, shipment_id: int) -> ShipmentOrder:
        """DRAFT → GATE_PASSED：强制双门禁。"""
        shipment = self.get_shipment(shipment_id)
        self._assert_transition(shipment.status, "GATE_PASSED")
        result = self._apply_gate_snapshot(shipment)
        if not result["allowed"]:
            raise ValueError(result["message"])
        shipment.status = "GATE_PASSED"
        self.db.commit()
        self.db.refresh(shipment)
        return shipment

    def mark_packed(self, shipment_id: int) -> ShipmentOrder:
        shipment = self.get_shipment(shipment_id)
        self._assert_transition(shipment.status, "PACKED")
        if not shipment.packing_items:
            raise ValueError("装箱明细为空，无法标记已装箱")
        shipment.status = "PACKED"
        self.db.commit()
        self.db.refresh(shipment)
        return shipment

    def ship(self, shipment_id: int, data: ShipmentShipRequest) -> ShipmentOrder:
        shipment = self.get_shipment(shipment_id)
        self._assert_transition(shipment.status, "SHIPPED")
        # 发运前再次校验双门禁
        result = self._apply_gate_snapshot(shipment)
        if not result["allowed"]:
            raise ValueError(result["message"])
        shipment.carrier_name = data.carrier_name
        shipment.tracking_no = data.tracking_no
        shipment.ship_date = data.ship_date or date.today()
        shipment.eta_date = data.eta_date
        shipment.status = "SHIPPED"
        self.db.commit()
        self.db.refresh(shipment)
        return shipment

    def mark_arrived(
        self, shipment_id: int, data: Optional[ShipmentArriveRequest] = None
    ) -> ShipmentOrder:
        shipment = self.get_shipment(shipment_id)
        self._assert_transition(shipment.status, "ARRIVED")
        shipment.arrived_at = (data.arrived_at if data and data.arrived_at else datetime.now())
        shipment.status = "ARRIVED"
        self.db.commit()
        self.db.refresh(shipment)
        return shipment

    def customer_sign(
        self, shipment_id: int, data: ShipmentSignRequest, actor_id: int
    ) -> ShipmentOrder:
        shipment = self.get_shipment(shipment_id)
        self._assert_transition(shipment.status, "CUSTOMER_SIGNED")
        shipment.signed_by_name = data.signed_by_name
        shipment.signed_at = data.signed_at or datetime.now()
        shipment.damage_note = data.damage_note
        shipment.status = "CUSTOMER_SIGNED"
        shipment.field_ready = True

        if data.create_field_task:
            field_task_id = self._ensure_field_task(shipment, actor_id)
            shipment.field_task_id = field_task_id

        self.db.commit()
        self.db.refresh(shipment)
        return shipment

    def approve_finance_override(
        self, shipment_id: int, data: FinanceOverrideRequest, approver_id: int
    ) -> ShipmentOrder:
        shipment = self.get_shipment(shipment_id)
        if shipment.status not in ("DRAFT", "GATE_PASSED"):
            raise ValueError("仅草稿或已过门禁状态可登记特批")
        shipment.finance_override_active = True
        shipment.finance_override_reason = data.reason
        shipment.finance_override_by = approver_id
        shipment.finance_override_at = datetime.now()
        if data.tech_override:
            shipment.tech_override_active = True
        self._apply_gate_snapshot(shipment)
        self.db.commit()
        self.db.refresh(shipment)
        return shipment

    def add_packing_item(
        self, shipment_id: int, data: PackingItemCreate
    ) -> ShipmentPackingItem:
        shipment = self.get_shipment(shipment_id)
        if shipment.status not in ("DRAFT", "GATE_PASSED", "PACKED"):
            raise ValueError("当前状态不可再编辑装箱明细")
        item = self._add_packing_item(shipment, data, sort_order=data.sort_order)
        self.db.commit()
        self.db.refresh(item)
        return item

    def export_packing_list(
        self, shipment_id: int, fmt: str = "markdown"
    ) -> dict:
        shipment = self.get_shipment(shipment_id)
        items = sorted(shipment.packing_items or [], key=lambda x: x.sort_order)
        if fmt == "csv":
            lines = [
                "box_no,category,item_name,quantity,unit,gross_weight_kg,net_weight_kg,"
                "length_cm,width_cm,height_cm,checked_by_name"
            ]
            for it in items:
                lines.append(
                    ",".join(
                        [
                            str(it.box_no or ""),
                            it.category,
                            f'"{it.item_name}"',
                            str(it.quantity),
                            str(it.unit or ""),
                            str(it.gross_weight_kg or ""),
                            str(it.net_weight_kg or ""),
                            str(it.length_cm or ""),
                            str(it.width_cm or ""),
                            str(it.height_cm or ""),
                            str(it.checked_by_name or ""),
                        ]
                    )
                )
            content = "\n".join(lines)
        else:
            lines = [
                f"# 装箱清单 {shipment.shipment_no}",
                "",
                f"- 项目ID: {shipment.project_id}",
                f"- 机台ID: {shipment.machine_id or '-'}",
                f"- 状态: {shipment.status}",
                "",
                "| 箱号 | 分类 | 品名 | 数量 | 毛重 | 净重 | 尺寸(cm) | 清点人 |",
                "| --- | --- | --- | --- | --- | --- | --- | --- |",
            ]
            for it in items:
                size = (
                    f"{it.length_cm or '-'}x{it.width_cm or '-'}x{it.height_cm or '-'}"
                )
                lines.append(
                    f"| {it.box_no or '-'} | {it.category} | {it.item_name} | "
                    f"{it.quantity}{it.unit or ''} | {it.gross_weight_kg or '-'} | "
                    f"{it.net_weight_kg or '-'} | {size} | {it.checked_by_name or '-'} |"
                )
            content = "\n".join(lines)
        return {
            "shipment_no": shipment.shipment_no,
            "format": fmt,
            "content": content,
            "item_count": len(items),
        }

    def kpi_summary(self, project_id: Optional[int] = None) -> dict:
        q = self.db.query(ShipmentOrder).filter(
            ShipmentOrder.tenant_id == self.tenant_id
        )
        if project_id:
            q = q.filter(ShipmentOrder.project_id == project_id)
        rows = q.all()
        def _cnt(*statuses: str) -> int:
            return sum(1 for r in rows if r.status in statuses)

        return {
            "pending_ship": _cnt("DRAFT", "GATE_PASSED", "PACKED"),
            "in_transit": _cnt("SHIPPED", "ARRIVED"),
            "signed": _cnt("CUSTOMER_SIGNED"),
            "field_ready": sum(1 for r in rows if r.field_ready),
            "total": len(rows),
        }

    def preview_gate(self, project_id: int, shipment_id: Optional[int] = None) -> dict:
        shipment = self.get_shipment(shipment_id) if shipment_id else None
        return self.gate.evaluate(project_id, shipment=shipment)

    def _apply_gate_snapshot(self, shipment: ShipmentOrder) -> dict:
        result = self.gate.evaluate(shipment.project_id, shipment=shipment)
        tech = result["tech"]
        finance = result["finance"]
        shipment.tech_gate_passed = bool(tech.get("allowed"))
        shipment.tech_gate_message = tech.get("message")
        shipment.tech_override_active = bool(
            tech.get("override_active") or shipment.tech_override_active
        )
        shipment.finance_gate_passed = bool(finance.get("allowed"))
        shipment.finance_gate_message = finance.get("message")
        shipment.finance_arrears_amount = Decimal(
            str(finance.get("arrears_amount") or 0)
        )
        shipment.finance_override_active = bool(
            finance.get("override_active") or shipment.finance_override_active
        )
        return result

    def _add_packing_item(
        self,
        shipment: ShipmentOrder,
        data: PackingItemCreate,
        *,
        sort_order: int = 0,
    ) -> ShipmentPackingItem:
        if data.category not in PACKING_CATEGORIES:
            raise ValueError(f"非法装箱分类: {data.category}")
        item = ShipmentPackingItem(
            tenant_id=self.tenant_id,
            shipment_id=shipment.id,
            category=data.category,
            item_name=data.item_name,
            box_no=data.box_no,
            quantity=data.quantity,
            unit=data.unit,
            gross_weight_kg=data.gross_weight_kg,
            net_weight_kg=data.net_weight_kg,
            length_cm=data.length_cm,
            width_cm=data.width_cm,
            height_cm=data.height_cm,
            checked_by_name=data.checked_by_name,
            checked_at=datetime.now() if data.checked_by_name else None,
            remark=data.remark,
            sort_order=sort_order,
        )
        self.db.add(item)
        return item

    def _ensure_field_task(self, shipment: ShipmentOrder, actor_id: int) -> Optional[int]:
        """客户签收后输出可转入现场调试信号，并尽量创建 SAT 现场任务。"""
        try:
            from app.schemas.field_commissioning import TaskCreate
            from app.services.field_commissioning.task_service import FieldTaskService

            project = (
                self.db.query(Project)
                .filter(
                    Project.id == shipment.project_id,
                    Project.tenant_id == self.tenant_id,
                )
                .first()
            )
            customer_name = getattr(project, "customer_name", None) or (
                project.project_name if project else f"Project-{shipment.project_id}"
            )
            task = FieldTaskService(self.db, self.tenant_id).create_task(
                TaskCreate(
                    customer_name=customer_name,
                    project_name=project.project_name if project else None,
                    project_id=shipment.project_id,
                    machine_id=shipment.machine_id,
                    phase="SAT",
                    address="客户现场（发运签收自动创建）",
                ),
                created_by=actor_id,
            )
            return task.id
        except Exception:
            # 现场模块不可用时仍保留 field_ready 信号
            return None

    @staticmethod
    def _assert_transition(current: str, target: str) -> None:
        if current not in SHIPMENT_STATUSES:
            raise ValueError(f"非法发运状态: {current}")
        allowed = SHIPMENT_TRANSITIONS.get(current, ())
        if target not in allowed:
            raise ValueError(f"不允许从 {current} 流转到 {target}")
