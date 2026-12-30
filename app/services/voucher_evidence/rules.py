# -*- coding: utf-8 -*-
"""凭证 ↔ 外部证据勾稽纯规则（无 DB），便于单测。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Iterable, List, Optional, Sequence, Set

from app.services.voucher_evidence.constants import (
    DEFAULT_AMOUNT_TOLERANCE,
    FLAG_AMOUNT_MISMATCH,
    FLAG_COUNTERPARTY_MISMATCH,
    FLAG_DATE_ANOMALY,
    FLAG_DUPLICATE_EVIDENCE,
    FLAG_MISSING_EVIDENCE,
    REQUIRED_EVIDENCE_BY_VOUCHER,
)


def _d(value) -> Decimal:
    if value is None:
        return Decimal("0")
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def _norm_name(name: Optional[str]) -> str:
    if not name:
        return ""
    return "".join(str(name).split()).upper()


@dataclass
class EvidenceSnapshot:
    evidence_id: Optional[int]
    evidence_type: str
    external_ref_no: str
    counterparty_name: Optional[str] = None
    amount: Decimal = Decimal("0")
    evidence_date: Optional[date] = None


@dataclass
class VoucherSnapshot:
    voucher_no: str
    voucher_type: str
    voucher_date: date
    voucher_amount: Decimal
    voucher_counterparty: Optional[str] = None
    period: Optional[str] = None  # YYYY-MM
    gl_voucher_id: Optional[int] = None
    project_id: Optional[int] = None
    project_code: Optional[str] = None


@dataclass
class RedFlag:
    flag_type: str
    message: str
    evidence_id: Optional[int] = None
    amount_variance: Decimal = Decimal("0")


@dataclass
class MatchOutcome:
    green: bool
    red_flags: List[RedFlag] = field(default_factory=list)
    primary_red_flag: Optional[str] = None
    matched_evidence_ids: List[int] = field(default_factory=list)
    amount_variance: Decimal = Decimal("0")


def is_period_boundary(d: date) -> bool:
    """年末或季末资产负债表日。"""
    return d.month in (3, 6, 9, 12) and d.day >= 28


def period_end(year: int, month: int) -> date:
    if month == 12:
        return date(year, 12, 31)
    # 简易月末：下月1日减1天
    from datetime import timedelta

    return date(year, month + 1, 1) - timedelta(days=1)


def evaluate_voucher_evidence(
    voucher: VoucherSnapshot,
    evidences: Sequence[EvidenceSnapshot],
    *,
    amount_tolerance: Decimal = DEFAULT_AMOUNT_TOLERANCE,
    duplicate_evidence_ids: Optional[Set[int]] = None,
) -> MatchOutcome:
    """对单张凭证执行 5 类 IPO 红灯检出。"""
    flags: List[RedFlag] = []
    required = REQUIRED_EVIDENCE_BY_VOUCHER.get(voucher.voucher_type, set())
    present_types = {e.evidence_type for e in evidences}
    matched_ids = [e.evidence_id for e in evidences if e.evidence_id is not None]

    # 1) 无证入账
    if required and not (present_types & required):
        need = "/".join(sorted(required))
        flags.append(
            RedFlag(
                flag_type=FLAG_MISSING_EVIDENCE,
                message=f"凭证类型 {voucher.voucher_type} 缺少必选外部证据（需 {need}）",
            )
        )

    if evidences:
        # 以金额最接近的证据做金额/日期/主体主比对
        primary = min(
            evidences,
            key=lambda e: abs(_d(e.amount) - _d(voucher.voucher_amount)),
        )
        variance = (_d(voucher.voucher_amount) - _d(primary.amount)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

        # 2) 金额差异
        if abs(variance) > _d(amount_tolerance):
            flags.append(
                RedFlag(
                    flag_type=FLAG_AMOUNT_MISMATCH,
                    message=(
                        f"凭证金额 {voucher.voucher_amount} 与证据 "
                        f"{primary.external_ref_no} 金额 {primary.amount} "
                        f"偏差 {variance} 超过容差 {amount_tolerance}"
                    ),
                    evidence_id=primary.evidence_id,
                    amount_variance=variance,
                )
            )

        # 3) 日期倒挂 / 跨期
        if primary.evidence_date and voucher.voucher_date < primary.evidence_date:
            flags.append(
                RedFlag(
                    flag_type=FLAG_DATE_ANOMALY,
                    message=(
                        f"凭证记账日 {voucher.voucher_date} 早于证据日 "
                        f"{primary.evidence_date}（日期倒挂）"
                    ),
                    evidence_id=primary.evidence_id,
                )
            )
        elif primary.evidence_date and _crosses_balance_sheet(
            voucher.voucher_date, primary.evidence_date
        ):
            flags.append(
                RedFlag(
                    flag_type=FLAG_DATE_ANOMALY,
                    message=(
                        f"凭证日 {voucher.voucher_date} 与证据日 "
                        f"{primary.evidence_date} 跨资产负债表日（年末/季末）"
                    ),
                    evidence_id=primary.evidence_id,
                )
            )

        # 4) 主体不一致
        v_name = _norm_name(voucher.voucher_counterparty)
        e_name = _norm_name(primary.counterparty_name)
        if v_name and e_name and v_name != e_name:
            flags.append(
                RedFlag(
                    flag_type=FLAG_COUNTERPARTY_MISMATCH,
                    message=(
                        f"凭证往来主体「{voucher.voucher_counterparty}」与证据对方"
                        f"「{primary.counterparty_name}」不一致（第三方回款/代付风险）"
                    ),
                    evidence_id=primary.evidence_id,
                )
            )

        amount_variance = variance
    else:
        amount_variance = Decimal("0")

    # 5) 一证多挂
    dup_ids = duplicate_evidence_ids or set()
    for eid in matched_ids:
        if eid in dup_ids:
            flags.append(
                RedFlag(
                    flag_type=FLAG_DUPLICATE_EVIDENCE,
                    message=f"外部证据 ID={eid} 已被多张同类凭证关联（一证多挂）",
                    evidence_id=eid,
                )
            )

    primary = flags[0].flag_type if flags else None
    return MatchOutcome(
        green=not flags,
        red_flags=flags,
        primary_red_flag=primary,
        matched_evidence_ids=matched_ids,
        amount_variance=amount_variance,
    )


def _crosses_balance_sheet(voucher_date: date, evidence_date: date) -> bool:
    """凭证与证据分属不同会计期间且至少一端落在季末/年末边界附近。"""
    if (voucher_date.year, voucher_date.month) == (
        evidence_date.year,
        evidence_date.month,
    ):
        return False
    # 跨月即可能跨期；若任一方在季末月则标红
    return voucher_date.month in (3, 6, 9, 12) or evidence_date.month in (3, 6, 9, 12)


def find_duplicate_evidence_ids(
    links: Iterable[tuple[int, str, int]],
) -> Set[int]:
    """links: (evidence_id, voucher_type, voucher_match_key_id) → 被多挂的 evidence_id。"""
    from collections import defaultdict

    buckets: dict[tuple[int, str], set[int]] = defaultdict(set)
    for evidence_id, voucher_type, key in links:
        if evidence_id is None:
            continue
        buckets[(evidence_id, voucher_type)].add(key)
    return {eid for (eid, _vt), keys in buckets.items() if len(keys) > 1}
