"""纯函数匹配规则（无 DB），便于单测与特批判定。"""

from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Optional

from app.services.ap_three_way_match.constants import (
    DEFAULT_TOLERANCE_PCT,
    VARIANCE_AMOUNT_OVER,
    VARIANCE_NO_RECEIPT,
    VARIANCE_PRICE_OVER,
    VARIANCE_QTY_OVER,
    VARIANCE_SUPPLIER,
)


def _d(value) -> Decimal:
    if value is None:
        return Decimal("0")
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def pct(part: Decimal, whole: Decimal) -> Decimal:
    whole = _d(whole)
    if whole == 0:
        return Decimal("0") if _d(part) == 0 else Decimal("100")
    return (_d(part) / whole * Decimal("100")).quantize(
        Decimal("0.0001"), rounding=ROUND_HALF_UP
    )


@dataclass
class LineSnapshot:
    material_code: str
    po_qty: Decimal = Decimal("0")
    receipt_qty: Decimal = Decimal("0")
    invoice_qty: Decimal = Decimal("0")
    po_unit_price: Decimal = Decimal("0")
    invoice_unit_price: Decimal = Decimal("0")


@dataclass
class VarianceItem:
    variance_type: str
    message: str
    material_code: Optional[str] = None
    po_qty: Decimal = Decimal("0")
    receipt_qty: Decimal = Decimal("0")
    invoice_qty: Decimal = Decimal("0")
    po_unit_price: Decimal = Decimal("0")
    invoice_unit_price: Decimal = Decimal("0")
    variance_qty: Decimal = Decimal("0")
    variance_amount: Decimal = Decimal("0")


@dataclass
class MatchResult:
    blocked: bool
    reasons: List[str] = field(default_factory=list)
    variances: List[VarianceItem] = field(default_factory=list)
    receipt_qty: Decimal = Decimal("0")
    invoice_qty: Decimal = Decimal("0")
    po_amount: Decimal = Decimal("0")
    invoice_amount: Decimal = Decimal("0")
    qty_variance: Decimal = Decimal("0")
    amount_variance: Decimal = Decimal("0")
    amount_variance_pct: Decimal = Decimal("0")
    tolerance_pct: Decimal = DEFAULT_TOLERANCE_PCT


def evaluate_three_way_match(
    *,
    po_supplier_id: int,
    invoice_supplier_id: int,
    po_amount: Decimal,
    invoice_amount: Decimal,
    lines: List[LineSnapshot],
    tolerance_pct: Decimal = DEFAULT_TOLERANCE_PCT,
    qty_tolerance: Decimal = Decimal("0"),
    block_without_receipt: bool = True,
    is_prepayment: bool = False,
    prepayment_special_approved: bool = False,
) -> MatchResult:
    """执行三单硬校验，返回是否阻断及差异明细。"""
    result = MatchResult(
        blocked=False,
        po_amount=_d(po_amount),
        invoice_amount=_d(invoice_amount),
        tolerance_pct=_d(tolerance_pct),
    )
    _check_supplier(result, po_supplier_id, invoice_supplier_id)
    _aggregate_lines(result, lines)
    _check_receipt_gate(
        result,
        block_without_receipt=block_without_receipt,
        is_prepayment=is_prepayment,
        prepayment_special_approved=prepayment_special_approved,
    )
    _check_qty_and_price(result, lines, _d(qty_tolerance), _d(tolerance_pct))
    _check_amount_tolerance(result, _d(tolerance_pct))
    result.blocked = bool(result.reasons)
    return result


def _check_supplier(result: MatchResult, po_sid: int, inv_sid: int) -> None:
    if po_sid != inv_sid:
        msg = "供应商与采购订单不一致"
        result.reasons.append(msg)
        result.variances.append(
            VarianceItem(variance_type=VARIANCE_SUPPLIER, message=msg)
        )


def _aggregate_lines(result: MatchResult, lines: List[LineSnapshot]) -> None:
    result.receipt_qty = sum((_d(x.receipt_qty) for x in lines), Decimal("0"))
    result.invoice_qty = sum((_d(x.invoice_qty) for x in lines), Decimal("0"))
    result.qty_variance = result.invoice_qty - result.receipt_qty


def _check_receipt_gate(
    result: MatchResult,
    *,
    block_without_receipt: bool,
    is_prepayment: bool,
    prepayment_special_approved: bool,
) -> None:
    if result.receipt_qty > 0:
        return
    if is_prepayment and prepayment_special_approved:
        return
    if block_without_receipt or is_prepayment:
        msg = (
            "无入库记录禁止挂应付；预付款须走预付特批通道"
            if is_prepayment
            else "无入库记录禁止挂应付/发起付款"
        )
        result.reasons.append(msg)
        result.variances.append(
            VarianceItem(variance_type=VARIANCE_NO_RECEIPT, message=msg)
        )


def _check_qty_and_price(
    result: MatchResult,
    lines: List[LineSnapshot],
    qty_tolerance: Decimal,
    tolerance_pct: Decimal,
) -> None:
    for line in lines:
        over_qty = _d(line.invoice_qty) - _d(line.receipt_qty)
        if over_qty > qty_tolerance:
            msg = (
                f"{line.material_code} 开票数量超过合格入库"
                f"（差异 {over_qty}）"
            )
            result.reasons.append(msg)
            result.variances.append(
                VarianceItem(
                    variance_type=VARIANCE_QTY_OVER,
                    message=msg,
                    material_code=line.material_code,
                    po_qty=_d(line.po_qty),
                    receipt_qty=_d(line.receipt_qty),
                    invoice_qty=_d(line.invoice_qty),
                    variance_qty=over_qty,
                )
            )
        price_diff = _d(line.invoice_unit_price) - _d(line.po_unit_price)
        if _d(line.po_unit_price) > 0:
            price_pct = pct(price_diff, _d(line.po_unit_price))
        else:
            price_pct = Decimal("100") if price_diff > 0 else Decimal("0")
        if price_diff > 0 and price_pct > tolerance_pct:
            msg = (
                f"{line.material_code} 单价超容差"
                f"（{price_pct}% > {tolerance_pct}%）"
            )
            result.reasons.append(msg)
            result.variances.append(
                VarianceItem(
                    variance_type=VARIANCE_PRICE_OVER,
                    message=msg,
                    material_code=line.material_code,
                    po_unit_price=_d(line.po_unit_price),
                    invoice_unit_price=_d(line.invoice_unit_price),
                    variance_amount=(
                        price_diff * _d(line.invoice_qty)
                    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
                )
            )


def _check_amount_tolerance(result: MatchResult, tolerance_pct: Decimal) -> None:
    # 金额差异相对 PO；无 PO 金额时相对发票自身
    base = result.po_amount if result.po_amount > 0 else result.invoice_amount
    result.amount_variance = result.invoice_amount - result.po_amount
    result.amount_variance_pct = pct(abs(result.amount_variance), base)
    if result.amount_variance > 0 and result.amount_variance_pct > tolerance_pct:
        msg = (
            f"金额差异超容差（{result.amount_variance_pct}% > {tolerance_pct}%）"
        )
        # 若已有行级价格差异，仍保留汇总阻断原因
        if msg not in result.reasons:
            result.reasons.append(msg)
            result.variances.append(
                VarianceItem(
                    variance_type=VARIANCE_AMOUNT_OVER,
                    message=msg,
                    variance_amount=result.amount_variance,
                )
            )


def aging_bucket(days: int) -> str:
    if days <= 30:
        return "0-30"
    if days <= 90:
        return "31-90"
    if days <= 180:
        return "91-180"
    if days <= 365:
        return "181-365"
    return "365+"


def can_allocate(open_amount: Decimal, allocate_amount: Decimal) -> bool:
    return _d(allocate_amount) > 0 and _d(allocate_amount) <= _d(open_amount)
