# -*- coding: utf-8 -*-
"""设备质保台账维护与报修质保边界分流。"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models.project import Machine, Project
from app.models.warranty_spare_profit import EquipmentWarrantyLedger
from app.services.after_sales.constants import (
    CHARGE_BILLABLE_MISUSE_OR_CONSUMABLE,
    CHARGE_BILLABLE_OUT_OF_WARRANTY,
    CHARGE_WARRANTY_FREE,
    DEFAULT_WARRANTY_MONTHS,
    EXPIRING_SOON_DAYS,
    MISUSE_OR_CONSUMABLE_PROBLEM_TYPES,
    STATUS_EXPIRING_SOON,
    STATUS_IN_WARRANTY,
    STATUS_OUT_OF_WARRANTY,
)
from app.services.after_sales.warranty_calculator import (
    add_months,
    compute_warranty_window,
    resolve_acceptance_start_date,
)


def resolve_machine_warranty_start(
    db: Session,
    machine: Machine,
    project: Project,
    *,
    warranty_months: int,
) -> tuple[date, str]:
    """合同/项目终验起算优先，设备完工日仅作回退。"""
    contractual = resolve_acceptance_start_date(db, project)
    if contractual:
        source = (
            "project_warranty_start"
            if project.warranty_start_date
            else "project_final_acceptance"
        )
        return contractual, source

    machine_end = machine.actual_end_date or machine.sat_date
    if machine_end:
        return machine_end, "machine_acceptance"

    window = compute_warranty_window(db, project, warranty_months=warranty_months)
    return window["warranty_start"], window.get("source") or "computed"


def classify_warranty_status(
    warranty_end: date,
    *,
    as_of: Optional[date] = None,
    warning_days: int = EXPIRING_SOON_DAYS,
) -> tuple[str, int]:
    """按到期日判定 IN_WARRANTY / EXPIRING_SOON / OUT_OF_WARRANTY。"""
    as_of_date = as_of or date.today()
    days = (warranty_end - as_of_date).days
    if days < 0:
        return STATUS_OUT_OF_WARRANTY, days
    if days <= int(warning_days):
        return STATUS_EXPIRING_SOON, days
    return STATUS_IN_WARRANTY, days


def classify_charge_boundary(
    *,
    warranty_status: str,
    problem_type: Optional[str] = None,
    is_consumable: bool = False,
    force_billable: bool = False,
) -> dict[str, Any]:
    """
    报修受理质保边界分流。

    - 已过保 → BILLABLE_OUT_OF_WARRANTY
    - 在保但人为误操作/易损耗材 → BILLABLE_MISUSE_OR_CONSUMABLE
    - 其余在保（含即将过保）正常故障 → WARRANTY_FREE
    """
    normalized = (problem_type or "").strip().upper()
    raw = (problem_type or "").strip()
    misuse = (
        force_billable
        or is_consumable
        or normalized in {x.upper() for x in MISUSE_OR_CONSUMABLE_PROBLEM_TYPES}
        or raw in MISUSE_OR_CONSUMABLE_PROBLEM_TYPES
    )

    if warranty_status == STATUS_OUT_OF_WARRANTY:
        boundary = CHARGE_BILLABLE_OUT_OF_WARRANTY
        charge_required = True
        reason = "设备已过保，维修/备件须收费"
    elif misuse:
        boundary = CHARGE_BILLABLE_MISUSE_OR_CONSUMABLE
        charge_required = True
        reason = "在保期内属客户误操作或易损件/耗材，须收费"
    else:
        boundary = CHARGE_WARRANTY_FREE
        charge_required = False
        reason = "质保期内正常设备故障，免费维修"

    return {
        "charge_boundary": boundary,
        "charge_required": charge_required,
        "is_warranty_free": boundary == CHARGE_WARRANTY_FREE,
        "reason": reason,
        "warranty_status": warranty_status,
    }


class EquipmentWarrantyService:
    """设备质保台账同步与边界判定。"""

    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = int(tenant_id)

    def _base_query(self):
        return self.db.query(EquipmentWarrantyLedger).filter(
            EquipmentWarrantyLedger.tenant_id == self.tenant_id,
            EquipmentWarrantyLedger.is_active.is_(True),
        )

    def get_ledger(self, machine_id: int) -> Optional[EquipmentWarrantyLedger]:
        return (
            self._base_query()
            .filter(EquipmentWarrantyLedger.machine_id == machine_id)
            .first()
        )

    def list_ledgers(
        self,
        *,
        status: Optional[str] = None,
        project_id: Optional[int] = None,
        customer_id: Optional[int] = None,
    ) -> list[EquipmentWarrantyLedger]:
        q = self._base_query()
        if status:
            q = q.filter(EquipmentWarrantyLedger.status == status)
        if project_id:
            q = q.filter(EquipmentWarrantyLedger.project_id == project_id)
        if customer_id:
            q = q.filter(EquipmentWarrantyLedger.customer_id == customer_id)
        return q.order_by(EquipmentWarrantyLedger.warranty_end.asc()).all()

    def refresh_status(
        self,
        ledger: EquipmentWarrantyLedger,
        *,
        as_of: Optional[date] = None,
    ) -> EquipmentWarrantyLedger:
        status, days = classify_warranty_status(ledger.warranty_end, as_of=as_of)
        ledger.status = status
        ledger.days_to_expiry = days
        ledger.last_evaluated_at = datetime.utcnow()
        self.db.add(ledger)
        self.db.flush()
        return ledger

    def refresh_all(self, *, as_of: Optional[date] = None) -> int:
        count = 0
        for ledger in self._base_query().all():
            self.refresh_status(ledger, as_of=as_of)
            count += 1
        return count

    def upsert_for_machine(
        self,
        machine: Machine,
        project: Project,
        *,
        warranty_months: Optional[int] = None,
        start_override: Optional[date] = None,
        as_of: Optional[date] = None,
    ) -> EquipmentWarrantyLedger:
        """按终验日/合同月数写入或更新设备质保台账。"""
        months = int(
            warranty_months
            or project.warranty_period_months
            or DEFAULT_WARRANTY_MONTHS
        )
        if months <= 0:
            months = DEFAULT_WARRANTY_MONTHS

        if start_override:
            start = start_override
            source = "manual_override"
        else:
            start, source = resolve_machine_warranty_start(
                self.db, machine, project, warranty_months=months
            )

        end = add_months(start, months)
        status, days = classify_warranty_status(end, as_of=as_of)

        ledger = self.get_ledger(machine.id)
        if ledger is None:
            ledger = EquipmentWarrantyLedger(
                tenant_id=self.tenant_id,
                project_id=project.id,
                machine_id=machine.id,
                customer_id=machine.customer_id or project.customer_id,
            )
            self.db.add(ledger)

        ledger.project_id = project.id
        ledger.customer_id = machine.customer_id or project.customer_id
        ledger.final_acceptance_date = start
        ledger.warranty_months = months
        ledger.warranty_start = start
        ledger.warranty_end = end
        ledger.status = status
        ledger.days_to_expiry = days
        ledger.source = source
        ledger.is_active = True
        ledger.last_evaluated_at = datetime.utcnow()
        self.db.flush()
        return ledger

    def sync_project_machines(
        self,
        project_id: int,
        *,
        as_of: Optional[date] = None,
    ) -> list[EquipmentWarrantyLedger]:
        project = (
            self.db.query(Project)
            .filter(Project.id == project_id)
            .first()
        )
        if not project:
            raise ValueError("项目不存在")
        if getattr(project, "tenant_id", None) not in (None, self.tenant_id):
            if project.tenant_id != self.tenant_id:
                raise ValueError("无权访问该项目")

        machines = (
            self.db.query(Machine)
            .filter(
                Machine.project_id == project_id,
                (Machine.tenant_id == self.tenant_id) | (Machine.tenant_id.is_(None)),
            )
            .all()
        )
        return [
            self.upsert_for_machine(machine, project, as_of=as_of)
            for machine in machines
        ]

    def evaluate_ticket_boundary(
        self,
        *,
        machine_id: Optional[int] = None,
        project_id: Optional[int] = None,
        problem_type: Optional[str] = None,
        is_consumable: bool = False,
        as_of: Optional[date] = None,
    ) -> dict[str, Any]:
        """售后报修受理时自动校验质保边界。"""
        as_of_date = as_of or date.today()
        ledger = None
        if machine_id:
            ledger = self.get_ledger(machine_id)
            if ledger is None and project_id:
                project = self.db.query(Project).filter(Project.id == project_id).first()
                machine = self.db.query(Machine).filter(Machine.id == machine_id).first()
                if project and machine:
                    ledger = self.upsert_for_machine(machine, project, as_of=as_of_date)
            elif ledger:
                self.refresh_status(ledger, as_of=as_of_date)

        if ledger:
            warranty_status = ledger.status
            warranty_end = ledger.warranty_end
            warranty_start = ledger.warranty_start
        else:
            # 无设备台账时回退项目级窗口
            if not project_id:
                raise ValueError("machine_id 或 project_id 至少提供一个")
            project = self.db.query(Project).filter(Project.id == project_id).first()
            if not project:
                raise ValueError("项目不存在")
            window = compute_warranty_window(self.db, project)
            warranty_end = window["warranty_end"]
            warranty_start = window["warranty_start"]
            warranty_status, _ = classify_warranty_status(warranty_end, as_of=as_of_date)

        boundary = classify_charge_boundary(
            warranty_status=warranty_status,
            problem_type=problem_type,
            is_consumable=is_consumable,
        )
        return {
            **boundary,
            "machine_id": machine_id,
            "project_id": project_id or (ledger.project_id if ledger else None),
            "ledger_id": ledger.id if ledger else None,
            "warranty_start": warranty_start.isoformat() if warranty_start else None,
            "warranty_end": warranty_end.isoformat() if warranty_end else None,
            "as_of": as_of_date.isoformat(),
        }
