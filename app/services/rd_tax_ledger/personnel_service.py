# -*- coding: utf-8 -*-
"""专职/兼职研发人员工时占比判定。"""

from decimal import Decimal, ROUND_HALF_UP
from typing import List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.common.query_filters import apply_pagination
from app.models.rd_tax_ledger import RdTaxPersonnelHours
from app.services.rd_tax_ledger.config_service import RdTaxConfigService


class RdTaxPersonnelService:
    def __init__(self, db: Session):
        self.db = db
        self.config = RdTaxConfigService(db)

    def _calc_ratio_flags(
        self, tenant_id: int, rd_hours: Decimal, total_hours: Decimal
    ) -> Tuple[Decimal, bool, bool, Optional[str]]:
        if total_hours <= 0:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, detail="总工时必须大于 0"
            )
        ratio = (rd_hours / total_hours * Decimal("100")).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        threshold = self.config.full_time_threshold(tenant_id)
        is_full_time = ratio >= threshold
        mix_warning = False
        warning_reason = None
        if ratio > 0 and ratio < threshold:
            mix_warning = True
            warning_reason = (
                f"研发工时占比 {ratio}% 低于专职阈值 {threshold}%，"
                "存在兼职/生产混同风险，IPO 审计需关注薪酬归集"
            )
        if rd_hours > total_hours:
            mix_warning = True
            warning_reason = "研发工时大于总工时，数据异常"
        return ratio, is_full_time, mix_warning, warning_reason

    def upsert(self, tenant_id: int, data: dict) -> RdTaxPersonnelHours:
        rd_hours = Decimal(str(data["rd_hours"]))
        total_hours = Decimal(str(data["total_hours"]))
        ratio, is_full_time, mix_warning, warning_reason = self._calc_ratio_flags(
            tenant_id, rd_hours, total_hours
        )
        month = int(data.get("month") or 0)
        row = (
            self.db.query(RdTaxPersonnelHours)
            .filter(
                RdTaxPersonnelHours.tenant_id == tenant_id,
                RdTaxPersonnelHours.user_id == data["user_id"],
                RdTaxPersonnelHours.year == data["year"],
                RdTaxPersonnelHours.month == month,
            )
            .first()
        )
        if row:
            row.employee_name = data["employee_name"]
            row.rd_hours = rd_hours
            row.total_hours = total_hours
            row.rd_ratio = ratio
            row.is_full_time = is_full_time
            row.mix_warning = mix_warning
            row.warning_reason = warning_reason
        else:
            row = RdTaxPersonnelHours(
                tenant_id=tenant_id,
                user_id=data["user_id"],
                employee_name=data["employee_name"],
                year=data["year"],
                month=month,
                rd_hours=rd_hours,
                total_hours=total_hours,
                rd_ratio=ratio,
                is_full_time=is_full_time,
                mix_warning=mix_warning,
                warning_reason=warning_reason,
            )
            self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def list_hours(
        self,
        tenant_id: int,
        year: Optional[int],
        month: Optional[int],
        mix_warning_only: bool,
        offset: int,
        limit: int,
    ) -> Tuple[List[RdTaxPersonnelHours], int]:
        query = self.db.query(RdTaxPersonnelHours).filter(
            RdTaxPersonnelHours.tenant_id == tenant_id
        )
        if year is not None:
            query = query.filter(RdTaxPersonnelHours.year == year)
        if month is not None:
            query = query.filter(RdTaxPersonnelHours.month == month)
        if mix_warning_only:
            query = query.filter(RdTaxPersonnelHours.mix_warning.is_(True))
        total = query.count()
        items = apply_pagination(
            query.order_by(
                RdTaxPersonnelHours.year.desc(),
                RdTaxPersonnelHours.month.desc(),
                RdTaxPersonnelHours.id.desc(),
            ),
            offset,
            limit,
        ).all()
        return items, total

    def warning_count(self, tenant_id: int, year: Optional[int] = None) -> int:
        query = self.db.query(RdTaxPersonnelHours).filter(
            RdTaxPersonnelHours.tenant_id == tenant_id,
            RdTaxPersonnelHours.mix_warning.is_(True),
        )
        if year is not None:
            query = query.filter(RdTaxPersonnelHours.year == year)
        return query.count()

    def full_time_count(self, tenant_id: int, year: Optional[int] = None) -> int:
        query = self.db.query(RdTaxPersonnelHours).filter(
            RdTaxPersonnelHours.tenant_id == tenant_id,
            RdTaxPersonnelHours.is_full_time.is_(True),
        )
        if year is not None:
            query = query.filter(RdTaxPersonnelHours.year == year)
        return query.count()
