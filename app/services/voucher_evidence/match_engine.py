# -*- coding: utf-8 -*-
"""凭证 ↔ 外部证据自动勾稽引擎。"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Sequence, Set

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.period_closing import AccountingPeriod, GlVoucher, GlVoucherLine
from app.models.user import User
from app.models.voucher_evidence import VoucherEvidenceMatch, VoucherExternalEvidence
from app.services.voucher_evidence.constants import (
    DEFAULT_AMOUNT_TOLERANCE,
    GL_SOURCE_TO_VOUCHER_TYPE,
    REQUIRED_EVIDENCE_BY_VOUCHER,
    STATUS_CLEARED,
    STATUS_OPEN,
    VOUCHER_TYPES,
)
from app.services.voucher_evidence.numbers import next_no
from app.services.voucher_evidence.rules import (
    EvidenceSnapshot,
    VoucherSnapshot,
    evaluate_voucher_evidence,
    find_duplicate_evidence_ids,
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _counterparty_from_lines(lines: Sequence[GlVoucherLine]) -> Optional[str]:
    for line in lines:
        if line.customer_name:
            return line.customer_name
        if line.supplier_name:
            return line.supplier_name
    return None


def _project_from_lines(lines: Sequence[GlVoucherLine]) -> Optional[str]:
    for line in lines:
        if line.project_code:
            return line.project_code
    return None


def _load_gl_vouchers(
    db: Session, tenant_id: int, period: Optional[str]
) -> List[VoucherSnapshot]:
    q = db.query(GlVoucher).filter(GlVoucher.tenant_id == tenant_id)
    if period:
        period_row = (
            db.query(AccountingPeriod)
            .filter(
                AccountingPeriod.tenant_id == tenant_id,
                AccountingPeriod.period == period,
            )
            .first()
        )
        if not period_row:
            return []
        q = q.filter(GlVoucher.period_id == period_row.id)
    rows = q.order_by(GlVoucher.id).all()
    snapshots: List[VoucherSnapshot] = []
    for v in rows:
        vtype = GL_SOURCE_TO_VOUCHER_TYPE.get(v.source_type)
        if not vtype or vtype not in VOUCHER_TYPES:
            continue
        lines = (
            db.query(GlVoucherLine)
            .filter(
                GlVoucherLine.tenant_id == tenant_id,
                GlVoucherLine.voucher_id == v.id,
            )
            .all()
        )
        period_str = period
        if not period_str:
            ap = (
                db.query(AccountingPeriod)
                .filter(
                    AccountingPeriod.tenant_id == tenant_id,
                    AccountingPeriod.id == v.period_id,
                )
                .first()
            )
            period_str = ap.period if ap else v.voucher_date.strftime("%Y-%m")
        snapshots.append(
            VoucherSnapshot(
                voucher_no=v.voucher_no,
                voucher_type=vtype,
                voucher_date=v.voucher_date,
                voucher_amount=Decimal(str(v.total_debit or v.total_credit or 0)),
                voucher_counterparty=_counterparty_from_lines(lines),
                period=period_str,
                gl_voucher_id=v.id,
                project_code=_project_from_lines(lines),
            )
        )
    return snapshots


def _candidate_evidences(
    db: Session,
    tenant_id: int,
    voucher: VoucherSnapshot,
) -> List[VoucherExternalEvidence]:
    required = REQUIRED_EVIDENCE_BY_VOUCHER.get(voucher.voucher_type, set())
    q = db.query(VoucherExternalEvidence).filter(
        VoucherExternalEvidence.tenant_id == tenant_id
    )
    if required:
        q = q.filter(VoucherExternalEvidence.evidence_type.in_(list(required)))
    if voucher.period:
        # 优先同期间；若无则放宽到全部候选
        same_period = q.filter(
            VoucherExternalEvidence.period == voucher.period
        ).all()
        if same_period:
            return same_period
    return q.all()


def _pick_evidences_for_voucher(
    candidates: List[VoucherExternalEvidence],
    voucher: VoucherSnapshot,
) -> List[EvidenceSnapshot]:
    if not candidates:
        return []
    # 按金额接近 + 主体匹配排序，取同类型最优各一张
    required = REQUIRED_EVIDENCE_BY_VOUCHER.get(voucher.voucher_type, set())
    picked: List[VoucherExternalEvidence] = []
    used_types = set()
    ranked = sorted(
        candidates,
        key=lambda e: (
            0
            if (
                voucher.voucher_counterparty
                and e.counterparty_name
                and voucher.voucher_counterparty.strip().upper()
                == e.counterparty_name.strip().upper()
            )
            else 1,
            abs(Decimal(str(e.amount or 0)) - Decimal(str(voucher.voucher_amount))),
        ),
    )
    for e in ranked:
        if e.evidence_type in used_types:
            continue
        if required and e.evidence_type not in required:
            continue
        picked.append(e)
        used_types.add(e.evidence_type)
        if required and used_types >= required:
            break
        if not required and len(picked) >= 2:
            break
    if not picked and ranked:
        picked = [ranked[0]]
    return [
        EvidenceSnapshot(
            evidence_id=e.id,
            evidence_type=e.evidence_type,
            external_ref_no=e.external_ref_no,
            counterparty_name=e.counterparty_name,
            amount=Decimal(str(e.amount or 0)),
            evidence_date=e.evidence_date,
        )
        for e in picked
    ]


def _append_audit(row: VoucherEvidenceMatch, entry: Dict[str, Any]) -> None:
    try:
        log = json.loads(row.audit_log_json or "[]")
    except json.JSONDecodeError:
        log = []
    log.append(entry)
    row.audit_log_json = json.dumps(log, ensure_ascii=False)


def run_reconcile(
    db: Session,
    user: User,
    *,
    period: Optional[str] = None,
    amount_tolerance: Optional[Decimal] = None,
) -> Dict[str, Any]:
    """全量/按月自动勾稽，写入/刷新 match 结果。"""
    tenant_id = user.tenant_id
    if not tenant_id:
        raise HTTPException(400, "缺少租户上下文")
    tolerance = amount_tolerance or DEFAULT_AMOUNT_TOLERANCE
    vouchers = _load_gl_vouchers(db, tenant_id, period)
    if not vouchers:
        return {
            "period": period,
            "voucher_count": 0,
            "match_count": 0,
            "red_flag_count": 0,
            "cleared_count": 0,
        }

    # 先清空同期间旧 OPEN 结果（保留已人工核销记录供审计）
    old_q = db.query(VoucherEvidenceMatch).filter(
        VoucherEvidenceMatch.tenant_id == tenant_id,
        VoucherEvidenceMatch.status == STATUS_OPEN,
    )
    if period:
        old_q = old_q.filter(VoucherEvidenceMatch.period == period)
    for old in old_q.all():
        db.delete(old)
    db.flush()

    # 预扫描一证多挂：基于本批候选关联
    provisional_links: List[tuple] = []
    voucher_evidence_map: Dict[str, List[EvidenceSnapshot]] = {}
    for v in vouchers:
        cands = _candidate_evidences(db, tenant_id, v)
        snaps = _pick_evidences_for_voucher(cands, v)
        voucher_evidence_map[v.voucher_no] = snaps
        for s in snaps:
            if s.evidence_id is not None:
                provisional_links.append((s.evidence_id, v.voucher_type, id(v)))

    dup_ids: Set[int] = find_duplicate_evidence_ids(provisional_links)

    created = 0
    red_flag_count = 0
    cleared_count = 0
    for v in vouchers:
        snaps = voucher_evidence_map.get(v.voucher_no, [])
        outcome = evaluate_voucher_evidence(
            v,
            snaps,
            amount_tolerance=tolerance,
            duplicate_evidence_ids=dup_ids,
        )
        primary_evidence_id = snaps[0].evidence_id if snaps else None
        status = STATUS_CLEARED if outcome.green else STATUS_OPEN
        row = VoucherEvidenceMatch(
            tenant_id=tenant_id,
            match_no=next_no(db, VoucherEvidenceMatch, tenant_id, "VEM", "match_no"),
            period=v.period or period or v.voucher_date.strftime("%Y-%m"),
            gl_voucher_id=v.gl_voucher_id,
            voucher_no=v.voucher_no,
            voucher_type=v.voucher_type,
            voucher_date=v.voucher_date,
            voucher_amount=v.voucher_amount,
            voucher_counterparty=v.voucher_counterparty,
            project_id=v.project_id,
            project_code=v.project_code,
            evidence_id=primary_evidence_id,
            evidence_ids_json=json.dumps(
                [s.evidence_id for s in snaps if s.evidence_id], ensure_ascii=False
            ),
            red_flag_types_json=json.dumps(
                [f.flag_type for f in outcome.red_flags], ensure_ascii=False
            ),
            primary_red_flag=outcome.primary_red_flag,
            amount_variance=outcome.amount_variance,
            status=status,
            matched_at=_utc_now(),
            created_by=user.id,
        )
        _append_audit(
            row,
            {
                "action": "AUTO_RECONCILE",
                "at": _utc_now().isoformat(),
                "by": user.id,
                "green": outcome.green,
                "flags": [f.flag_type for f in outcome.red_flags],
                "messages": [f.message for f in outcome.red_flags],
            },
        )
        db.add(row)
        created += 1
        if outcome.green:
            cleared_count += 1
        else:
            red_flag_count += 1

    db.commit()
    return {
        "period": period,
        "voucher_count": len(vouchers),
        "match_count": created,
        "red_flag_count": red_flag_count,
        "cleared_count": cleared_count,
        "amount_tolerance": float(tolerance),
    }


def list_matches(
    db: Session,
    tenant_id: int,
    *,
    period: Optional[str] = None,
    red_flag: Optional[str] = None,
    status: Optional[str] = None,
    offset: int = 0,
    limit: int = 50,
) -> Dict[str, Any]:
    q = db.query(VoucherEvidenceMatch).filter(
        VoucherEvidenceMatch.tenant_id == tenant_id
    )
    if period:
        q = q.filter(VoucherEvidenceMatch.period == period)
    if red_flag:
        q = q.filter(VoucherEvidenceMatch.primary_red_flag == red_flag)
    if status:
        q = q.filter(VoucherEvidenceMatch.status == status)
    total = q.count()
    rows = (
        q.order_by(VoucherEvidenceMatch.id.desc()).offset(offset).limit(limit).all()
    )
    return {"total": total, "items": [serialize_match(r) for r in rows]}


def serialize_match(row: VoucherEvidenceMatch) -> Dict[str, Any]:
    try:
        flags = json.loads(row.red_flag_types_json or "[]")
    except json.JSONDecodeError:
        flags = []
    try:
        eids = json.loads(row.evidence_ids_json or "[]")
    except json.JSONDecodeError:
        eids = []
    return {
        "id": row.id,
        "match_no": row.match_no,
        "period": row.period,
        "gl_voucher_id": row.gl_voucher_id,
        "voucher_no": row.voucher_no,
        "voucher_type": row.voucher_type,
        "voucher_date": row.voucher_date.isoformat() if row.voucher_date else None,
        "voucher_amount": float(row.voucher_amount or 0),
        "voucher_counterparty": row.voucher_counterparty,
        "project_code": row.project_code,
        "evidence_id": row.evidence_id,
        "evidence_ids": eids,
        "red_flag_types": flags,
        "primary_red_flag": row.primary_red_flag,
        "amount_variance": float(row.amount_variance or 0),
        "status": row.status,
        "resolution_action": row.resolution_action,
        "resolution_note": row.resolution_note,
        "resolved_at": row.resolved_at.isoformat() if row.resolved_at else None,
        "matched_at": row.matched_at.isoformat() if row.matched_at else None,
    }


def link_evidence(
    db: Session,
    user: User,
    match_id: int,
    evidence_id: int,
) -> Dict[str, Any]:
    """补挂证据后重新评估红灯。"""
    tenant_id = user.tenant_id
    row = (
        db.query(VoucherEvidenceMatch)
        .filter(
            VoucherEvidenceMatch.tenant_id == tenant_id,
            VoucherEvidenceMatch.id == match_id,
        )
        .first()
    )
    if not row:
        raise HTTPException(404, "勾稽记录不存在")
    evidence = (
        db.query(VoucherExternalEvidence)
        .filter(
            VoucherExternalEvidence.tenant_id == tenant_id,
            VoucherExternalEvidence.id == evidence_id,
        )
        .first()
    )
    if not evidence:
        raise HTTPException(404, "外部证据不存在")

    # 一证多挂预检
    other_links = (
        db.query(VoucherEvidenceMatch)
        .filter(
            VoucherEvidenceMatch.tenant_id == tenant_id,
            VoucherEvidenceMatch.evidence_id == evidence_id,
            VoucherEvidenceMatch.id != match_id,
            VoucherEvidenceMatch.voucher_type == row.voucher_type,
            VoucherEvidenceMatch.status.in_([STATUS_OPEN, STATUS_CLEARED]),
        )
        .all()
    )
    dup_ids = {evidence_id} if other_links else set()

    voucher = VoucherSnapshot(
        voucher_no=row.voucher_no,
        voucher_type=row.voucher_type,
        voucher_date=row.voucher_date,
        voucher_amount=Decimal(str(row.voucher_amount or 0)),
        voucher_counterparty=row.voucher_counterparty,
        period=row.period,
        gl_voucher_id=row.gl_voucher_id,
        project_id=row.project_id,
        project_code=row.project_code,
    )
    snap = EvidenceSnapshot(
        evidence_id=evidence.id,
        evidence_type=evidence.evidence_type,
        external_ref_no=evidence.external_ref_no,
        counterparty_name=evidence.counterparty_name,
        amount=Decimal(str(evidence.amount or 0)),
        evidence_date=evidence.evidence_date,
    )
    outcome = evaluate_voucher_evidence(
        voucher,
        [snap],
        amount_tolerance=DEFAULT_AMOUNT_TOLERANCE,
        duplicate_evidence_ids=dup_ids,
    )
    row.evidence_id = evidence.id
    row.evidence_ids_json = json.dumps([evidence.id], ensure_ascii=False)
    row.red_flag_types_json = json.dumps(
        [f.flag_type for f in outcome.red_flags], ensure_ascii=False
    )
    row.primary_red_flag = outcome.primary_red_flag
    row.amount_variance = outcome.amount_variance
    row.status = STATUS_CLEARED if outcome.green else STATUS_OPEN
    row.matched_at = _utc_now()
    _append_audit(
        row,
        {
            "action": "SUPPLEMENT_EVIDENCE",
            "at": _utc_now().isoformat(),
            "by": user.id,
            "evidence_id": evidence.id,
            "green": outcome.green,
            "flags": [f.flag_type for f in outcome.red_flags],
        },
    )
    db.commit()
    db.refresh(row)
    return serialize_match(row)
