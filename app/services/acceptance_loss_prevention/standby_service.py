# -*- coding: utf-8 -*-
"""客户原因窝工留痕与超期驻场追费 VO。"""

from __future__ import annotations

import hashlib
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Dict, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.models.acceptance_loss_prevention import FieldStandbyRecord
from app.models.field_commissioning import FieldTask
from app.models.project import ProjectCost
from app.models.project.core import Project
from app.modules.ecn.services.linked_impact_calc import to_decimal
from app.schemas.acceptance_loss_prevention import (
    OverageVoCreate,
    StandbyConfirm,
    StandbyCreate,
)
from app.services.acceptance_loss_prevention.constants import (
    HOURS_PER_MAN_DAY,
    STANDBY_CONFIRMED,
    STANDBY_OPEN,
    STANDBY_REASONS,
    STANDBY_VOID,
)
from app.services.project_profit_accounting.collection_hook import (
    redirect_or_keep_project_cost,
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _digest(*parts: str) -> str:
    raw = "|".join(parts)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class FieldStandbyService:
    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id

    def _next_standby_no(self) -> str:
        prefix = f"FSB-{date.today().strftime('%y%m%d')}-"
        latest = (
            self.db.query(FieldStandbyRecord.standby_no)
            .filter(
                FieldStandbyRecord.tenant_id == self.tenant_id,
                FieldStandbyRecord.standby_no.like(f"{prefix}%"),
            )
            .order_by(FieldStandbyRecord.standby_no.desc())
            .first()
        )
        seq = 1
        if latest and latest[0]:
            try:
                seq = int(str(latest[0]).rsplit("-", 1)[-1]) + 1
            except ValueError:
                seq = 1
        return f"{prefix}{seq:03d}"

    def _get_project(self, project_id: int) -> Project:
        project = (
            self.db.query(Project)
            .filter(Project.id == project_id, Project.tenant_id == self.tenant_id)
            .first()
        )
        if not project:
            raise ValueError("项目不存在或不属于当前租户")
        return project

    def create_standby(
        self, data: StandbyCreate, created_by: int
    ) -> FieldStandbyRecord:
        reason = (data.reason_code or "").upper()
        if reason not in STANDBY_REASONS:
            raise ValueError(f"无效停工原因: {data.reason_code}")
        self._get_project(data.project_id)

        if data.task_id:
            task = (
                self.db.query(FieldTask)
                .filter(
                    FieldTask.id == data.task_id,
                    FieldTask.tenant_id == self.tenant_id,
                )
                .first()
            )
            if not task:
                raise ValueError("现场调试任务不存在")

        hours = to_decimal(data.standby_hours)
        if data.ended_at and data.started_at and hours <= 0:
            delta = (data.ended_at - data.started_at).total_seconds() / 3600.0
            hours = Decimal(str(max(delta, 0))).quantize(Decimal("0.01"))

        man_days = (hours / Decimal(str(HOURS_PER_MAN_DAY))).quantize(Decimal("0.01"))
        travel = to_decimal(data.travel_expense_amount)

        row = FieldStandbyRecord(
            tenant_id=self.tenant_id,
            standby_no=self._next_standby_no(),
            project_id=data.project_id,
            task_id=data.task_id,
            machine_id=data.machine_id,
            reason_code=reason,
            reason_detail=data.reason_detail,
            started_at=data.started_at,
            ended_at=data.ended_at,
            standby_hours=hours,
            standby_man_days=man_days,
            travel_expense_amount=travel,
            photo_urls=data.photo_urls,
            remark=data.remark,
            status=STANDBY_OPEN,
            is_customer_cause=True,
            excluded_from_internal_overrun=False,
            period_expense_routed=False,
            created_by=created_by,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def confirm_standby(
        self, standby_id: int, data: StandbyConfirm, confirmed_by: int
    ) -> FieldStandbyRecord:
        row = self._get_standby(standby_id)
        if row.status == STANDBY_VOID:
            raise ValueError("已作废的窝工单不可确认")
        if row.status == STANDBY_CONFIRMED:
            raise ValueError("窝工单已确认")

        signer = (data.customer_signer_name or "").strip()
        signature = (data.signature_image or "").strip()
        if not signer:
            raise ValueError("请填写客户签字人")
        if not signature:
            raise ValueError("请采集客户签字")

        if data.ended_at:
            row.ended_at = data.ended_at
        if data.standby_hours is not None:
            row.standby_hours = to_decimal(data.standby_hours)
        elif row.ended_at and row.started_at:
            delta = (row.ended_at - row.started_at).total_seconds() / 3600.0
            row.standby_hours = Decimal(str(max(delta, 0))).quantize(Decimal("0.01"))
        if data.travel_expense_amount is not None:
            row.travel_expense_amount = to_decimal(data.travel_expense_amount)

        row.standby_man_days = (
            to_decimal(row.standby_hours) / Decimal(str(HOURS_PER_MAN_DAY))
        ).quantize(Decimal("0.01"))
        row.customer_signer_name = signer
        row.customer_signed_at = _utc_now()
        row.signature_image = signature
        row.signature_digest = _digest(
            row.standby_no,
            signer,
            str(row.standby_hours or 0),
            signature,
        )
        if data.remark:
            row.remark = data.remark
        row.status = STANDBY_CONFIRMED
        row.confirmed_by = confirmed_by
        row.confirmed_at = _utc_now()
        row.excluded_from_internal_overrun = True

        self._post_standby_cost(row, confirmed_by)
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def void_standby(self, standby_id: int) -> FieldStandbyRecord:
        row = self._get_standby(standby_id)
        if row.status == STANDBY_CONFIRMED:
            raise ValueError("已确认窝工单不可作废，请走冲销流程")
        row.status = STANDBY_VOID
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def list_standbys(
        self,
        *,
        project_id: Optional[int] = None,
        task_id: Optional[int] = None,
        status: Optional[str] = None,
        keyword: Optional[str] = None,
        offset: int = 0,
        limit: int = 20,
    ) -> Dict[str, Any]:
        query = self.db.query(FieldStandbyRecord).filter(
            FieldStandbyRecord.tenant_id == self.tenant_id
        )
        if project_id:
            query = query.filter(FieldStandbyRecord.project_id == project_id)
        if task_id:
            query = query.filter(FieldStandbyRecord.task_id == task_id)
        if status:
            query = query.filter(FieldStandbyRecord.status == status)
        query = apply_keyword_filter(
            query,
            FieldStandbyRecord,
            keyword,
            ["standby_no", "reason_code", "reason_detail", "remark"],
        )
        total = query.count()
        rows = (
            apply_pagination(query.order_by(FieldStandbyRecord.id.desc()), offset, limit)
            .all()
        )
        return {
            "total": total,
            "items": [self.serialize(r) for r in rows],
        }

    def cost_strip_summary(self, project_id: int) -> Dict[str, Any]:
        """将客户原因窝工与内部现场成本剥离，终验后费用不进毛利。"""
        self._get_project(project_id)

        internal = (
            self.db.query(func.coalesce(func.sum(ProjectCost.amount), 0))
            .filter(
                ProjectCost.tenant_id == self.tenant_id,
                ProjectCost.project_id == project_id,
                ProjectCost.source_module == "FIELD_COMMISSIONING",
            )
            .scalar()
        )
        standby_rows = (
            self.db.query(FieldStandbyRecord)
            .filter(
                FieldStandbyRecord.tenant_id == self.tenant_id,
                FieldStandbyRecord.project_id == project_id,
                FieldStandbyRecord.status == STANDBY_CONFIRMED,
            )
            .all()
        )
        customer_cost = Decimal("0")
        period_cost = Decimal("0")
        for row in standby_rows:
            amount = self._standby_amount(row)
            if row.period_expense_routed:
                period_cost += amount
            else:
                customer_cost += amount

        return {
            "project_id": project_id,
            "internal_field_cost": float(to_decimal(internal)),
            "customer_standby_cost": float(customer_cost),
            "period_expense_standby_cost": float(period_cost),
            "excluded_from_margin": float(customer_cost + period_cost),
        }

    def overage_preview(self, project_id: int) -> Dict[str, Any]:
        from app.services.acceptance_loss_prevention.overage_service import (
            FieldOverageVoService,
        )

        return FieldOverageVoService(self.db, self.tenant_id).preview(project_id)

    def generate_overage_vo(
        self, data: OverageVoCreate, user_id: int
    ) -> Dict[str, Any]:
        from app.services.acceptance_loss_prevention.overage_service import (
            FieldOverageVoService,
        )

        return FieldOverageVoService(self.db, self.tenant_id).generate(data, user_id)

    def _post_standby_cost(self, row: FieldStandbyRecord, created_by: int) -> None:
        amount = self._standby_amount(row)
        if amount <= 0:
            return
        cost_date = (row.ended_at or row.started_at or _utc_now()).date()
        routed = redirect_or_keep_project_cost(
            self.db,
            project_id=row.project_id,
            cost_date=cost_date,
            cost_type="LABOR",
            amount=amount,
            cost_category="CUSTOMER_STANDBY",
            source_module="FIELD_STANDBY",
            source_type="CUSTOMER_STANDBY",
            source_id=row.id,
            source_no=row.standby_no,
            description=f"客户原因窝工 {row.standby_no}",
            created_by=created_by,
        )
        if routed.get("routed"):
            row.period_expense_routed = True
            row.post_acceptance_expense_id = routed.get("expense_id")
            return

        cost = ProjectCost(
            tenant_id=self.tenant_id,
            project_id=row.project_id,
            machine_id=row.machine_id,
            cost_type="LABOR",
            cost_category="CUSTOMER_STANDBY",
            cost_basis="ACTUAL",
            source_module="FIELD_STANDBY",
            source_type="CUSTOMER_STANDBY",
            source_id=row.id,
            source_no=row.standby_no,
            amount=amount,
            cost_date=cost_date,
            description=f"客户原因窝工 {row.standby_no}（不计入内部超支）",
            created_by=created_by,
        )
        self.db.add(cost)
        self.db.flush()
        row.project_cost_id = cost.id

    def _standby_amount(self, row: FieldStandbyRecord) -> Decimal:
        # 窝工费用 = 差旅 + 工时成本（按默认费率粗算，确认时已有差旅金额）
        from app.services.field_commissioning.constants import DEFAULT_HOURLY_RATE

        labor = to_decimal(row.standby_hours) * Decimal(str(DEFAULT_HOURLY_RATE))
        travel = to_decimal(row.travel_expense_amount)
        return (labor + travel).quantize(Decimal("0.01"))

    def _get_standby(self, standby_id: int) -> FieldStandbyRecord:
        row = (
            self.db.query(FieldStandbyRecord)
            .filter(
                FieldStandbyRecord.id == standby_id,
                FieldStandbyRecord.tenant_id == self.tenant_id,
            )
            .first()
        )
        if not row:
            raise ValueError("窝工单不存在")
        return row

    def serialize(self, row: FieldStandbyRecord) -> Dict[str, Any]:
        return {
            "id": row.id,
            "standby_no": row.standby_no,
            "project_id": row.project_id,
            "task_id": row.task_id,
            "machine_id": row.machine_id,
            "reason_code": row.reason_code,
            "reason_detail": row.reason_detail,
            "started_at": row.started_at.isoformat() if row.started_at else None,
            "ended_at": row.ended_at.isoformat() if row.ended_at else None,
            "standby_hours": float(row.standby_hours or 0),
            "standby_man_days": float(row.standby_man_days or 0),
            "travel_expense_amount": float(row.travel_expense_amount or 0),
            "photo_urls": row.photo_urls,
            "remark": row.remark,
            "status": row.status,
            "is_customer_cause": bool(row.is_customer_cause),
            "excluded_from_internal_overrun": bool(row.excluded_from_internal_overrun),
            "period_expense_routed": bool(row.period_expense_routed),
            "customer_signer_name": row.customer_signer_name,
            "customer_signed_at": (
                row.customer_signed_at.isoformat() if row.customer_signed_at else None
            ),
            "signature_digest": row.signature_digest,
        }
