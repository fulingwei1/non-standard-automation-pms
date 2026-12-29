# -*- coding: utf-8 -*-
"""超期驻场追费预览与 VO 生成（只主张未追费余额）。"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.acceptance_loss_prevention import (
    FieldStandbyRecord,
    ProjectAcceptanceTerms,
)
from app.models.ecn_variation_order import (
    RESP_CUSTOMER_REQUEST,
    VO_CUSTOMER_REJECTED_ABSORBED,
    VO_DRAFT,
    EcnVariationOrder,
    EcnVoAuditLog,
)
from app.models.field_commissioning import FieldTimeExpense
from app.models.project.core import Project
from app.models.sales.contracts import Contract
from app.modules.ecn.services.linked_impact_calc import to_decimal
from app.modules.ecn.services.variation_order_service import VariationOrderService
from app.schemas.acceptance_loss_prevention import OverageVoCreate
from app.services.acceptance_loss_prevention.config_service import (
    AcceptanceLossConfigService,
)
from app.services.acceptance_loss_prevention.constants import (
    HOURS_PER_MAN_DAY,
    STANDBY_CONFIRMED,
    VO_SOURCE_STANDBY_OVERAGE,
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class FieldOverageVoService:
    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id

    def _get_project(self, project_id: int) -> Project:
        project = (
            self.db.query(Project)
            .filter(Project.id == project_id, Project.tenant_id == self.tenant_id)
            .first()
        )
        if not project:
            raise ValueError("项目不存在或不属于当前租户")
        return project

    def _claimed_man_days(self, project_id: int) -> Decimal:
        rows = (
            self.db.query(EcnVariationOrder)
            .filter(
                EcnVariationOrder.tenant_id == self.tenant_id,
                EcnVariationOrder.project_id == project_id,
                EcnVariationOrder.source_type == VO_SOURCE_STANDBY_OVERAGE,
                EcnVariationOrder.status != VO_CUSTOMER_REJECTED_ABSORBED,
            )
            .all()
        )
        claimed = Decimal("0")
        for row in rows:
            claimed += to_decimal(getattr(row, "overage_man_days", 0) or 0)
        return claimed.quantize(Decimal("0.01"))

    def preview(self, project_id: int) -> Dict[str, Any]:
        """累计驻场人天 vs 免费额度，未配置免费额度时不强拦。"""
        self._get_project(project_id)
        terms = (
            self.db.query(ProjectAcceptanceTerms)
            .filter(
                ProjectAcceptanceTerms.tenant_id == self.tenant_id,
                ProjectAcceptanceTerms.project_id == project_id,
            )
            .first()
        )
        cfg = AcceptanceLossConfigService(self.db, self.tenant_id).get_or_create_tenant_config()
        free_days = None
        if terms and terms.free_commissioning_man_days is not None:
            free_days = to_decimal(terms.free_commissioning_man_days)
        elif cfg.default_free_commissioning_man_days is not None:
            free_days = to_decimal(cfg.default_free_commissioning_man_days)

        labor_hours = to_decimal(
            self.db.query(func.coalesce(func.sum(FieldTimeExpense.labor_hours), 0))
            .filter(
                FieldTimeExpense.tenant_id == self.tenant_id,
                FieldTimeExpense.project_id == project_id,
            )
            .scalar()
        )
        actual_man_days = (labor_hours / Decimal(str(HOURS_PER_MAN_DAY))).quantize(
            Decimal("0.01")
        )
        standby_man_days = to_decimal(
            self.db.query(func.coalesce(func.sum(FieldStandbyRecord.standby_man_days), 0))
            .filter(
                FieldStandbyRecord.tenant_id == self.tenant_id,
                FieldStandbyRecord.project_id == project_id,
                FieldStandbyRecord.status == STANDBY_CONFIRMED,
            )
            .scalar()
        )
        total_man_days = (actual_man_days + standby_man_days).quantize(Decimal("0.01"))
        lifetime_overage = Decimal("0")
        if free_days is not None:
            lifetime_overage = max(total_man_days - free_days, Decimal("0")).quantize(
                Decimal("0.01")
            )
        claimed = self._claimed_man_days(project_id)
        unclaimed = max(lifetime_overage - claimed, Decimal("0")).quantize(Decimal("0.01"))

        daily_rate = (
            to_decimal(terms.overage_daily_rate)
            if terms and terms.overage_daily_rate is not None
            else Decimal("0")
        )
        suggested = (
            (unclaimed * daily_rate).quantize(Decimal("0.01"))
            if unclaimed > 0
            else Decimal("0")
        )
        return {
            "project_id": project_id,
            "free_commissioning_man_days": float(free_days) if free_days is not None else None,
            "configured": free_days is not None,
            "actual_man_days": float(actual_man_days),
            "customer_standby_man_days": float(standby_man_days),
            "total_man_days": float(total_man_days),
            "overage_man_days": float(lifetime_overage),
            "claimed_overage_man_days": float(claimed),
            "unclaimed_overage_man_days": float(unclaimed),
            "daily_rate": float(daily_rate),
            "suggested_vo_amount": float(suggested),
            "can_generate_vo": free_days is not None and unclaimed > 0 and suggested > 0,
        }

    def generate(self, data: OverageVoCreate, user_id: int) -> Dict[str, Any]:
        preview = self.preview(data.project_id)
        if not preview["configured"]:
            raise ValueError("未配置免费现场调试人天，不强制追费（兼容不强拦）")

        unclaimed = to_decimal(preview["unclaimed_overage_man_days"])
        daily_rate = (
            to_decimal(data.daily_rate)
            if data.daily_rate is not None
            else to_decimal(preview["daily_rate"])
        )
        if unclaimed <= 0:
            raise ValueError("超额人天已全部主张，不能重复生成超期驻场服务费 VO")
        if daily_rate <= 0:
            raise ValueError("请配置超期驻场服务费日单价")
        amount = (unclaimed * daily_rate).quantize(Decimal("0.01"))

        project = self._get_project(data.project_id)
        contract = (
            self.db.query(Contract)
            .filter(Contract.project_id == data.project_id)
            .order_by(Contract.id.desc())
            .first()
        )
        vo_no = f"VO-STANDBY-{project.project_code}-{_utc_now().strftime('%Y%m%d%H%M%S')}"
        vo = EcnVariationOrder(
            tenant_id=self.tenant_id,
            ecn_id=None,
            assessment_id=None,
            project_id=data.project_id,
            contract_id=contract.id if contract else None,
            source_type=VO_SOURCE_STANDBY_OVERAGE,
            source_ref_id=data.project_id,
            overage_man_days=unclaimed,
            vo_no=vo_no,
            status=VO_DRAFT,
            responsibility=RESP_CUSTOMER_REQUEST,
            material_delta_amount=Decimal("0"),
            labor_delta_amount=amount,
            obsolete_loss_amount=Decimal("0"),
            suggested_vo_amount=amount,
            schedule_delay_days=0,
            critical_path_days=0,
            customer_contact=data.customer_contact,
            created_by=user_id,
            remark=data.remark
            or (
                f"超期驻场服务费：本次主张 {float(unclaimed)} 人天 × "
                f"¥{float(daily_rate)}/人天"
            ),
        )
        self.db.add(vo)
        self.db.flush()
        self.db.add(
            EcnVoAuditLog(
                vo_id=vo.id,
                action="CREATE",
                from_status=None,
                to_status=VO_DRAFT,
                actor_id=user_id,
                detail=(
                    f'{{"source":"FIELD_STANDBY_OVERAGE","overage_man_days":{float(unclaimed)},'
                    f'"daily_rate":{float(daily_rate)},"amount":{float(amount)}}}'
                ),
                created_at=_utc_now(),
            )
        )
        self.db.commit()
        self.db.refresh(vo)
        return VariationOrderService(self.db).serialize_vo(vo)
