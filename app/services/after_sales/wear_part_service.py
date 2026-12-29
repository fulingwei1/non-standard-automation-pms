# -*- coding: utf-8 -*-
"""易损件清单维护与到期复购提醒。"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models.warranty_spare_profit import MachineWearPart, WearPartRepurchaseReminder
from app.services.after_sales.constants import (
    MONEY_QUANT,
    REMINDER_CLOSED,
    REMINDER_CONVERTED,
    REMINDER_FOLLOWED,
    REMINDER_OPEN,
    WEAR_PART_REMINDER_DAYS,
)


def _d(value, default: str = "0") -> Decimal:
    if value is None or value == "":
        return Decimal(default)
    return Decimal(str(value)).quantize(MONEY_QUANT)


def compute_next_due(
    *,
    last_replaced_at: Optional[date],
    replace_cycle_days: int,
    baseline: Optional[date] = None,
) -> date:
    days = int(replace_cycle_days or 0)
    if days <= 0:
        raise ValueError("更换周期须大于 0")
    start = last_replaced_at or baseline or date.today()
    return start + timedelta(days=days)


class WearPartService:
    """设备易损件与 30 天复购提醒。"""

    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = int(tenant_id)

    def _parts_q(self):
        return self.db.query(MachineWearPart).filter(
            MachineWearPart.tenant_id == self.tenant_id,
            MachineWearPart.is_active.is_(True),
        )

    def list_parts(
        self,
        *,
        machine_id: Optional[int] = None,
        project_id: Optional[int] = None,
        due_within_days: Optional[int] = None,
    ) -> list[MachineWearPart]:
        q = self._parts_q()
        if machine_id:
            q = q.filter(MachineWearPart.machine_id == machine_id)
        if project_id:
            q = q.filter(MachineWearPart.project_id == project_id)
        if due_within_days is not None:
            cutoff = date.today() + timedelta(days=int(due_within_days))
            q = q.filter(MachineWearPart.next_due_date <= cutoff)
        return q.order_by(MachineWearPart.next_due_date.asc()).all()

    def create_part(self, data: dict[str, Any]) -> MachineWearPart:
        machine_id = data.get("machine_id")
        project_id = data.get("project_id")
        part_code = (data.get("part_code") or "").strip()
        part_name = (data.get("part_name") or "").strip()
        cycle = int(data.get("replace_cycle_days") or 0)
        if not machine_id or not project_id:
            raise ValueError("machine_id / project_id 必填")
        if not part_code or not part_name:
            raise ValueError("part_code / part_name 必填")
        if cycle <= 0:
            raise ValueError("replace_cycle_days 须大于 0")

        last_replaced = data.get("last_replaced_at")
        next_due = data.get("next_due_date") or compute_next_due(
            last_replaced_at=last_replaced,
            replace_cycle_days=cycle,
        )
        part = MachineWearPart(
            tenant_id=self.tenant_id,
            project_id=int(project_id),
            machine_id=int(machine_id),
            customer_id=data.get("customer_id"),
            part_code=part_code,
            part_name=part_name,
            part_category=data.get("part_category"),
            spec=data.get("spec"),
            quantity_per_machine=int(data.get("quantity_per_machine") or 1),
            replace_cycle_days=cycle,
            last_replaced_at=last_replaced,
            next_due_date=next_due,
            unit_sale_price=_d(data.get("unit_sale_price")),
            unit_cost=_d(data.get("unit_cost")),
            remark=data.get("remark"),
        )
        self.db.add(part)
        self.db.flush()
        return part

    def mark_replaced(
        self,
        part_id: int,
        *,
        replaced_at: Optional[date] = None,
    ) -> MachineWearPart:
        part = self._parts_q().filter(MachineWearPart.id == part_id).first()
        if not part:
            raise ValueError("易损件不存在")
        replaced = replaced_at or date.today()
        part.last_replaced_at = replaced
        part.next_due_date = compute_next_due(
            last_replaced_at=replaced,
            replace_cycle_days=part.replace_cycle_days,
        )
        self.db.add(part)
        self.db.flush()
        return part

    def generate_reminders(
        self,
        *,
        as_of: Optional[date] = None,
        lead_days: int = WEAR_PART_REMINDER_DAYS,
    ) -> list[WearPartRepurchaseReminder]:
        """到期前 lead_days 天自动生成 OPEN 提醒（幂等）。"""
        as_of_date = as_of or date.today()
        cutoff = as_of_date + timedelta(days=int(lead_days))
        parts = (
            self._parts_q()
            .filter(MachineWearPart.next_due_date <= cutoff)
            .all()
        )
        created: list[WearPartRepurchaseReminder] = []
        for part in parts:
            existing = (
                self.db.query(WearPartRepurchaseReminder)
                .filter(
                    WearPartRepurchaseReminder.tenant_id == self.tenant_id,
                    WearPartRepurchaseReminder.wear_part_id == part.id,
                    WearPartRepurchaseReminder.due_date == part.next_due_date,
                )
                .first()
            )
            if existing:
                continue
            remind_date = part.next_due_date - timedelta(days=int(lead_days))
            if remind_date > as_of_date:
                # 尚未到提醒窗口（next_due 在 cutoff 内但 lead 未到）——仍生成，状态 OPEN
                pass
            reminder = WearPartRepurchaseReminder(
                tenant_id=self.tenant_id,
                wear_part_id=part.id,
                project_id=part.project_id,
                machine_id=part.machine_id,
                customer_id=part.customer_id,
                due_date=part.next_due_date,
                remind_date=min(remind_date, as_of_date),
                status=REMINDER_OPEN,
            )
            self.db.add(reminder)
            created.append(reminder)
        self.db.flush()
        return created

    def list_reminders(
        self,
        *,
        status: Optional[str] = None,
        customer_id: Optional[int] = None,
        project_id: Optional[int] = None,
    ) -> list[WearPartRepurchaseReminder]:
        q = self.db.query(WearPartRepurchaseReminder).filter(
            WearPartRepurchaseReminder.tenant_id == self.tenant_id
        )
        if status:
            q = q.filter(WearPartRepurchaseReminder.status == status)
        if customer_id:
            q = q.filter(WearPartRepurchaseReminder.customer_id == customer_id)
        if project_id:
            q = q.filter(WearPartRepurchaseReminder.project_id == project_id)
        return q.order_by(WearPartRepurchaseReminder.due_date.asc()).all()

    def follow_reminder(
        self,
        reminder_id: int,
        *,
        actor_id: Optional[int] = None,
        note: Optional[str] = None,
    ) -> WearPartRepurchaseReminder:
        reminder = (
            self.db.query(WearPartRepurchaseReminder)
            .filter(
                WearPartRepurchaseReminder.tenant_id == self.tenant_id,
                WearPartRepurchaseReminder.id == reminder_id,
            )
            .first()
        )
        if not reminder:
            raise ValueError("提醒不存在")
        reminder.status = REMINDER_FOLLOWED
        reminder.assigned_to = actor_id
        reminder.followed_at = datetime.utcnow()
        if note:
            reminder.note = note
        self.db.add(reminder)
        self.db.flush()
        return reminder

    def convert_reminder(
        self,
        reminder_id: int,
        quote_id: int,
    ) -> WearPartRepurchaseReminder:
        reminder = (
            self.db.query(WearPartRepurchaseReminder)
            .filter(
                WearPartRepurchaseReminder.tenant_id == self.tenant_id,
                WearPartRepurchaseReminder.id == reminder_id,
            )
            .first()
        )
        if not reminder:
            raise ValueError("提醒不存在")
        reminder.status = REMINDER_CONVERTED
        reminder.converted_quote_id = quote_id
        self.db.add(reminder)
        self.db.flush()
        return reminder

    def close_reminder(self, reminder_id: int, note: Optional[str] = None):
        reminder = (
            self.db.query(WearPartRepurchaseReminder)
            .filter(
                WearPartRepurchaseReminder.tenant_id == self.tenant_id,
                WearPartRepurchaseReminder.id == reminder_id,
            )
            .first()
        )
        if not reminder:
            raise ValueError("提醒不存在")
        reminder.status = REMINDER_CLOSED
        if note:
            reminder.note = note
        self.db.add(reminder)
        self.db.flush()
        return reminder
