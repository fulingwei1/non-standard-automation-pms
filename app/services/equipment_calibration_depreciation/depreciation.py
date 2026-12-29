# -*- coding: utf-8 -*-
"""直线法月折旧与按机时研发/生产分摊。"""

import csv
from decimal import Decimal, ROUND_HALF_UP
from io import StringIO
from typing import Any, Dict, List, Optional, Sequence, Tuple

from sqlalchemy.orm import Session

from app.models.equipment_calibration_depreciation import (
    CalibrationAsset,
    DepreciationAllocation,
    DepreciationAllocationLine,
    EquipmentMachineHour,
)
from app.services.equipment_calibration_depreciation.constants import (
    EXPENSE_MFG,
    EXPENSE_RD,
    HOUR_QUANT,
    MONEY_QUANT,
    OWNERSHIP_PRODUCTION_ONLY,
    OWNERSHIP_RD_ONLY,
    OWNERSHIP_SHARED,
    TARGET_PRODUCTION,
    TARGET_RD,
)


def money(value: Any) -> Decimal:
    return Decimal(str(value)).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


def hours_dec(value: Any) -> Decimal:
    return Decimal(str(value)).quantize(HOUR_QUANT, rounding=ROUND_HALF_UP)


def monthly_straight_line(
    original_value: Any,
    residual_rate: Any,
    depreciation_years: int,
) -> Decimal:
    """直线法月折旧额 = 原值 × (1 - 残值率) / (年限 × 12)。"""
    if depreciation_years <= 0:
        raise ValueError("折旧年限须大于 0")
    original = money(original_value)
    residual = Decimal(str(residual_rate))
    if residual < 0 or residual >= 1:
        raise ValueError("残值率须满足 0 <= rate < 1")
    depreciable = (original * (Decimal("1") - residual)).quantize(
        MONEY_QUANT, rounding=ROUND_HALF_UP
    )
    months = Decimal(depreciation_years) * Decimal("12")
    return (depreciable / months).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


def allocate_by_hours(
    monthly: Decimal,
    buckets: Sequence[Tuple[str, Decimal]],
) -> List[Decimal]:
    """
    按机时占比拆分月折旧；尾差补给最后一条非零机时桶，保证加总等于 monthly。

    buckets: [(label, hours), ...]
    """
    monthly = money(monthly)
    if not buckets:
        return []
    total_hours = sum((hours_dec(h) for _, h in buckets), Decimal("0"))
    if total_hours <= 0:
        # 无机时时：平均拆到各桶（仍保证加总）
        n = len(buckets)
        base = (monthly / Decimal(n)).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
        amounts = [base] * n
        diff = monthly - sum(amounts, Decimal("0"))
        amounts[-1] = money(amounts[-1] + diff)
        return amounts

    amounts: List[Decimal] = []
    allocated = Decimal("0")
    last_nonzero_idx = max(
        (i for i, (_, h) in enumerate(buckets) if hours_dec(h) > 0),
        default=len(buckets) - 1,
    )
    for i, (_, h) in enumerate(buckets):
        h = hours_dec(h)
        if i == last_nonzero_idx:
            continue
        part = (monthly * h / total_hours).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
        amounts.append(part)
        allocated += part
    # 占位：先填非尾差行，再插入尾差行
    result: List[Decimal] = []
    cursor = 0
    for i in range(len(buckets)):
        if i == last_nonzero_idx:
            result.append(money(monthly - allocated))
        else:
            result.append(amounts[cursor])
            cursor += 1
    return result


class DepreciationService:
    """月度研发/生产折旧分摊。"""

    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id

    def _assets(self) -> List[CalibrationAsset]:
        return (
            self.db.query(CalibrationAsset)
            .filter(
                CalibrationAsset.tenant_id == self.tenant_id,
                CalibrationAsset.is_active.is_(True),
            )
            .order_by(CalibrationAsset.asset_no.asc())
            .all()
        )

    def _hours_for(self, asset_id: int, period: str) -> List[EquipmentMachineHour]:
        return (
            self.db.query(EquipmentMachineHour)
            .filter(
                EquipmentMachineHour.tenant_id == self.tenant_id,
                EquipmentMachineHour.asset_id == asset_id,
                EquipmentMachineHour.period == period,
            )
            .order_by(EquipmentMachineHour.id.asc())
            .all()
        )

    def _clear_existing(self, asset_id: int, period: str) -> None:
        existing = (
            self.db.query(DepreciationAllocation)
            .filter(
                DepreciationAllocation.tenant_id == self.tenant_id,
                DepreciationAllocation.asset_id == asset_id,
                DepreciationAllocation.period == period,
            )
            .all()
        )
        for row in existing:
            self.db.delete(row)
        self.db.flush()

    def _build_lines_for_shared(
        self,
        monthly: Decimal,
        hour_rows: List[EquipmentMachineHour],
    ) -> Tuple[List[Dict[str, Any]], Decimal, Decimal, Decimal, Decimal]:
        if not hour_rows:
            # 无登记机时：暂按 50/50，并写入两条汇总行
            half = (monthly / Decimal("2")).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
            other = money(monthly - half)
            lines = [
                {
                    "target_type": TARGET_RD,
                    "target_id": None,
                    "target_code": "RD-UNALLOC",
                    "target_name": "未登记研发机时",
                    "hours": Decimal("0"),
                    "amount": half,
                    "expense_type": EXPENSE_RD,
                },
                {
                    "target_type": TARGET_PRODUCTION,
                    "target_id": None,
                    "target_code": "MFG-UNALLOC",
                    "target_name": "未登记生产机时",
                    "hours": Decimal("0"),
                    "amount": other,
                    "expense_type": EXPENSE_MFG,
                },
            ]
            return lines, half, other, Decimal("0"), Decimal("0")

        buckets = [(r.target_code, hours_dec(r.hours)) for r in hour_rows]
        amounts = allocate_by_hours(monthly, buckets)
        lines: List[Dict[str, Any]] = []
        rd_amount = Decimal("0")
        mfg_amount = Decimal("0")
        rd_hours = Decimal("0")
        mfg_hours = Decimal("0")
        for row, amount in zip(hour_rows, amounts):
            expense = EXPENSE_RD if row.target_type == TARGET_RD else EXPENSE_MFG
            h = hours_dec(row.hours)
            lines.append(
                {
                    "target_type": row.target_type,
                    "target_id": row.target_id,
                    "target_code": row.target_code,
                    "target_name": row.target_name,
                    "hours": h,
                    "amount": amount,
                    "expense_type": expense,
                }
            )
            if expense == EXPENSE_RD:
                rd_amount += amount
                rd_hours += h
            else:
                mfg_amount += amount
                mfg_hours += h
        return lines, money(rd_amount), money(mfg_amount), rd_hours, mfg_hours

    def generate_period(
        self, period: str, actor_id: int, asset_ids: Optional[List[int]] = None
    ) -> List[DepreciationAllocation]:
        if len(period) != 7 or period[4] != "-":
            raise ValueError("period 须为 YYYY-MM")

        assets = self._assets()
        if asset_ids is not None:
            wanted = set(asset_ids)
            assets = [a for a in assets if a.id in wanted]

        results: List[DepreciationAllocation] = []
        for asset in assets:
            monthly = monthly_straight_line(
                asset.original_value,
                asset.residual_rate,
                asset.depreciation_years,
            )
            self._clear_existing(asset.id, period)
            hour_rows = self._hours_for(asset.id, period)

            if asset.ownership_type == OWNERSHIP_RD_ONLY:
                lines = [
                    {
                        "target_type": TARGET_RD,
                        "target_id": None,
                        "target_code": "RD-100",
                        "target_name": "纯研发归集",
                        "hours": sum((hours_dec(r.hours) for r in hour_rows), Decimal("0")),
                        "amount": monthly,
                        "expense_type": EXPENSE_RD,
                    }
                ]
                rd_amount, mfg_amount = monthly, money(0)
                rd_hours = hours_dec(lines[0]["hours"])
                mfg_hours = hours_dec(0)
            elif asset.ownership_type == OWNERSHIP_PRODUCTION_ONLY:
                lines = [
                    {
                        "target_type": TARGET_PRODUCTION,
                        "target_id": None,
                        "target_code": "MFG-100",
                        "target_name": "纯生产归集",
                        "hours": sum((hours_dec(r.hours) for r in hour_rows), Decimal("0")),
                        "amount": monthly,
                        "expense_type": EXPENSE_MFG,
                    }
                ]
                rd_amount, mfg_amount = money(0), monthly
                rd_hours = hours_dec(0)
                mfg_hours = hours_dec(lines[0]["hours"])
            elif asset.ownership_type == OWNERSHIP_SHARED:
                lines, rd_amount, mfg_amount, rd_hours, mfg_hours = (
                    self._build_lines_for_shared(monthly, hour_rows)
                )
            else:
                raise ValueError(f"未知归属类型: {asset.ownership_type}")

            total_hours = hours_dec(rd_hours + mfg_hours)
            # 加总尾差校正：保证 rd + mfg == monthly
            split_sum = money(rd_amount + mfg_amount)
            if split_sum != monthly and lines:
                diff = money(monthly - split_sum)
                lines[-1]["amount"] = money(Decimal(str(lines[-1]["amount"])) + diff)
                if lines[-1]["expense_type"] == EXPENSE_RD:
                    rd_amount = money(rd_amount + diff)
                else:
                    mfg_amount = money(mfg_amount + diff)

            header = DepreciationAllocation(
                tenant_id=self.tenant_id,
                asset_id=asset.id,
                period=period,
                monthly_depreciation=monthly,
                rd_amount=rd_amount,
                production_amount=mfg_amount,
                rd_hours=rd_hours,
                production_hours=mfg_hours,
                total_hours=total_hours,
                generated_by=actor_id,
            )
            self.db.add(header)
            self.db.flush()
            for line in lines:
                self.db.add(
                    DepreciationAllocationLine(
                        tenant_id=self.tenant_id,
                        allocation_id=header.id,
                        target_type=line["target_type"],
                        target_id=line["target_id"],
                        target_code=line["target_code"],
                        target_name=line["target_name"],
                        hours=line["hours"],
                        amount=line["amount"],
                        expense_type=line["expense_type"],
                    )
                )
            self.db.flush()
            results.append(header)
        return results

    def list_period(self, period: str) -> List[DepreciationAllocation]:
        return (
            self.db.query(DepreciationAllocation)
            .filter(
                DepreciationAllocation.tenant_id == self.tenant_id,
                DepreciationAllocation.period == period,
            )
            .order_by(DepreciationAllocation.asset_id.asc())
            .all()
        )

    def export_csv(self, period: str) -> str:
        """导出 IPO 核查用月度折旧分摊 CSV。"""
        rows = self.list_period(period)
        buf = StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "period",
                "asset_no",
                "asset_name",
                "ownership_type",
                "monthly_depreciation",
                "rd_amount",
                "production_amount",
                "rd_hours",
                "production_hours",
                "total_hours",
                "line_target_type",
                "line_target_code",
                "line_target_name",
                "line_hours",
                "line_amount",
                "expense_type",
            ]
        )
        for header in rows:
            asset = (
                self.db.query(CalibrationAsset)
                .filter(
                    CalibrationAsset.tenant_id == self.tenant_id,
                    CalibrationAsset.id == header.asset_id,
                )
                .first()
            )
            asset_no = asset.asset_no if asset else ""
            asset_name = asset.name if asset else ""
            ownership = asset.ownership_type if asset else ""
            lines = (
                self.db.query(DepreciationAllocationLine)
                .filter(
                    DepreciationAllocationLine.tenant_id == self.tenant_id,
                    DepreciationAllocationLine.allocation_id == header.id,
                )
                .order_by(DepreciationAllocationLine.id.asc())
                .all()
            )
            if not lines:
                writer.writerow(
                    [
                        period,
                        asset_no,
                        asset_name,
                        ownership,
                        str(header.monthly_depreciation),
                        str(header.rd_amount),
                        str(header.production_amount),
                        str(header.rd_hours),
                        str(header.production_hours),
                        str(header.total_hours),
                        "",
                        "",
                        "",
                        "",
                        "",
                        "",
                    ]
                )
                continue
            for line in lines:
                writer.writerow(
                    [
                        period,
                        asset_no,
                        asset_name,
                        ownership,
                        str(header.monthly_depreciation),
                        str(header.rd_amount),
                        str(header.production_amount),
                        str(header.rd_hours),
                        str(header.production_hours),
                        str(header.total_hours),
                        line.target_type,
                        line.target_code,
                        line.target_name or "",
                        str(line.hours),
                        str(line.amount),
                        line.expense_type,
                    ]
                )
        return buf.getvalue()
