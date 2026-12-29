# -*- coding: utf-8 -*-
"""
IPO 内控模块 4 服务层：经销商终端穿透、返利冲减、零配件/贸易收入确认
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.distributor_trade_control import (
    Distributor,
    DistributorRebate,
    DistributorSellthroughReport,
)
from app.schemas.distributor_trade_control import (
    DistributorCreate,
    DistributorUpdate,
    RebateCreate,
    SellthroughReportCreate,
)
from app.services.distributor_trade_control_export import (
    build_export_payload,
    resolve_export_data,
)
from app.services.distributor_trade_spare_trade import SparePartTradeMixin

DEFAULT_SELLTHROUGH_THRESHOLD = Decimal("0.70")
DEFAULT_RETURN_RATIO_THRESHOLD = Decimal("0.15")
QUARTER_END_MONTHS = {3, 6, 9, 12}
ZERO = Decimal("0")


def _dec(value: Any) -> Decimal:
    if value is None:
        return ZERO
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def _ratio(numerator: Decimal, denominator: Decimal) -> Optional[Decimal]:
    if denominator <= ZERO:
        return None
    return (numerator / denominator).quantize(Decimal("0.0001"))


class DistributorTradeControlService(SparePartTradeMixin):
    """经销商穿透核查 + 零配件/贸易收入确认服务"""

    def __init__(
        self,
        db: Session,
        tenant_id: Optional[int] = None,
        sellthrough_threshold: Decimal = DEFAULT_SELLTHROUGH_THRESHOLD,
        return_ratio_threshold: Decimal = DEFAULT_RETURN_RATIO_THRESHOLD,
    ):
        self.db = db
        self.tenant_id = tenant_id
        self.sellthrough_threshold = sellthrough_threshold
        self.return_ratio_threshold = return_ratio_threshold

    def _tenant_filter(self, query, model):
        if self.tenant_id is not None:
            return query.filter(model.tenant_id == self.tenant_id)
        return query

    def _require_same_tenant(self, obj) -> None:
        if obj is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="记录不存在")
        if self.tenant_id is not None and obj.tenant_id != self.tenant_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="记录不存在")

    def create_distributor(self, data: DistributorCreate) -> Distributor:
        existing = (
            self._tenant_filter(self.db.query(Distributor), Distributor)
            .filter(Distributor.code == data.code)
            .first()
        )
        if existing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"经销商编码已存在: {data.code}",
            )
        row = Distributor(tenant_id=self.tenant_id, **data.model_dump())
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def list_distributors(
        self, keyword: Optional[str] = None, skip: int = 0, limit: int = 20
    ) -> Tuple[List[Distributor], int]:
        query = self._tenant_filter(self.db.query(Distributor), Distributor)
        if keyword:
            like = f"%{keyword}%"
            query = query.filter(
                (Distributor.code.ilike(like)) | (Distributor.name.ilike(like))
            )
        total = query.count()
        items = query.order_by(Distributor.id.desc()).offset(skip).limit(limit).all()
        return items, total

    def get_distributor(self, distributor_id: int) -> Distributor:
        row = self.db.query(Distributor).filter(Distributor.id == distributor_id).first()
        self._require_same_tenant(row)
        return row

    def update_distributor(
        self, distributor_id: int, data: DistributorUpdate
    ) -> Distributor:
        row = self.get_distributor(distributor_id)
        for key, value in data.model_dump(exclude_unset=True).items():
            setattr(row, key, value)
        self.db.commit()
        self.db.refresh(row)
        return row

    def evaluate_sellthrough_alerts(
        self,
        ship_amount: Decimal,
        terminal_sales_amount: Decimal,
        ending_inventory_amount: Decimal,
        return_amount: Decimal,
        period_month: int,
        sellthrough_rate: Optional[Decimal],
    ) -> Dict[str, Any]:
        """计算压货/穿透率/退换货红线预警。"""
        reasons: List[str] = []
        inventory_ratio = _ratio(ending_inventory_amount, ship_amount)
        is_quarter_end = period_month in QUARTER_END_MONTHS
        is_year_end = period_month == 12

        is_quarter_end_push = bool(
            is_quarter_end
            and inventory_ratio is not None
            and inventory_ratio >= Decimal("0.50")
        )
        is_year_end_push = bool(
            is_year_end
            and inventory_ratio is not None
            and inventory_ratio >= Decimal("0.40")
        )
        if is_quarter_end_push:
            reasons.append("季度末向经销商突击压货（期末库存占比过高）")
        if is_year_end_push:
            reasons.append("年末向经销商突击压货（期末库存占比过高）")
        if sellthrough_rate is not None and sellthrough_rate < self.sellthrough_threshold:
            reasons.append(
                f"终端穿透率 {sellthrough_rate} 低于阈值 {self.sellthrough_threshold}"
            )
        return_ratio = _ratio(return_amount, ship_amount)
        if return_ratio is not None and return_ratio > self.return_ratio_threshold:
            reasons.append(
                f"退换货占比 {return_ratio} 超过阈值 {self.return_ratio_threshold}"
            )
        return {
            "sellthrough_rate": sellthrough_rate,
            "inventory_ratio": inventory_ratio,
            "is_quarter_end_push": is_quarter_end_push,
            "is_year_end_push": is_year_end_push,
            "alert_level": "RED" if reasons else "NONE",
            "alert_reasons": reasons or None,
        }

    def create_sellthrough_report(
        self, data: SellthroughReportCreate
    ) -> DistributorSellthroughReport:
        distributor = self.get_distributor(data.distributor_id)
        ship = _dec(data.ship_amount)
        terminal = _dec(data.terminal_sales_amount)
        ending = _dec(data.ending_inventory_amount)
        returns = _dec(data.return_amount)
        rate = _ratio(terminal, ship)
        metrics = self.evaluate_sellthrough_alerts(
            ship, terminal, ending, returns, data.period_month, rate
        )
        row = DistributorSellthroughReport(
            tenant_id=distributor.tenant_id,
            distributor_id=distributor.id,
            period_year=data.period_year,
            period_month=data.period_month,
            ship_amount=ship,
            terminal_customer_name=data.terminal_customer_name,
            terminal_receipt_date=data.terminal_receipt_date,
            terminal_sales_amount=terminal,
            ending_inventory_amount=ending,
            return_amount=returns,
            remark=data.remark,
            **metrics,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def list_sellthrough_reports(
        self,
        distributor_id: Optional[int] = None,
        period_year: Optional[int] = None,
        alert_only: bool = False,
        skip: int = 0,
        limit: int = 20,
    ) -> Tuple[List[DistributorSellthroughReport], int]:
        query = self._tenant_filter(
            self.db.query(DistributorSellthroughReport), DistributorSellthroughReport
        )
        if distributor_id is not None:
            query = query.filter(
                DistributorSellthroughReport.distributor_id == distributor_id
            )
        if period_year is not None:
            query = query.filter(DistributorSellthroughReport.period_year == period_year)
        if alert_only:
            query = query.filter(DistributorSellthroughReport.alert_level == "RED")
        total = query.count()
        items = (
            query.order_by(DistributorSellthroughReport.id.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )
        return items, total

    def create_rebate(self, data: RebateCreate) -> DistributorRebate:
        distributor = self.get_distributor(data.distributor_id)
        rate = (
            _dec(data.rebate_rate)
            if data.rebate_rate is not None
            else _dec(distributor.rebate_rate)
        )
        base = _dec(data.base_sales_amount)
        amount = (base * rate).quantize(Decimal("0.01"))
        row = DistributorRebate(
            tenant_id=distributor.tenant_id,
            distributor_id=distributor.id,
            period_year=data.period_year,
            period_month=data.period_month,
            base_sales_amount=base,
            rebate_rate=rate,
            rebate_amount=amount,
            reduces_revenue=True,
            status="ACCRUED",
            remark=data.remark,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def list_rebates(
        self,
        distributor_id: Optional[int] = None,
        period_year: Optional[int] = None,
        skip: int = 0,
        limit: int = 20,
    ) -> Tuple[List[DistributorRebate], int]:
        query = self._tenant_filter(self.db.query(DistributorRebate), DistributorRebate)
        if distributor_id is not None:
            query = query.filter(DistributorRebate.distributor_id == distributor_id)
        if period_year is not None:
            query = query.filter(DistributorRebate.period_year == period_year)
        total = query.count()
        items = query.order_by(DistributorRebate.id.desc()).offset(skip).limit(limit).all()
        return items, total

    def revenue_after_rebate(
        self, gross_revenue: Decimal, period_year: int, period_month: int
    ) -> Dict[str, Decimal]:
        """计算冲减返利后的净营业收入。"""
        query = self._tenant_filter(self.db.query(DistributorRebate), DistributorRebate)
        query = query.filter(
            DistributorRebate.period_year == period_year,
            DistributorRebate.period_month == period_month,
            DistributorRebate.reduces_revenue.is_(True),
        )
        total_rebate = sum((_dec(r.rebate_amount) for r in query.all()), ZERO)
        return {
            "gross_revenue": _dec(gross_revenue),
            "rebate_deduction": total_rebate,
            "net_revenue": _dec(gross_revenue) - total_rebate,
        }

    def export_audit_evidence(
        self,
        report_type: str,
        fmt: str = "json",
        period_year: Optional[int] = None,
        period_month: Optional[int] = None,
    ) -> Dict[str, Any]:
        data = resolve_export_data(
            self.db,
            self.tenant_id,
            report_type,
            self.check_spare_part_receipt_gate,
            period_year=period_year,
            period_month=period_month,
        )
        return build_export_payload(report_type, data, fmt)
