# -*- coding: utf-8 -*-
"""外部证据登记与 JSON/CSV 批量导入。"""

from __future__ import annotations

import csv
import io
import json
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.user import User
from app.models.voucher_evidence import VoucherExternalEvidence
from app.services.voucher_evidence.constants import (
    EVIDENCE_TYPES,
    SOURCE_IMPORT,
    SOURCE_MANUAL,
)
from app.services.voucher_evidence.numbers import next_no


def _parse_date(value: Any) -> date:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        return value.date()
    text = str(value).strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y%m%d"):
        try:
            return datetime.strptime(text[:10] if fmt != "%Y%m%d" else text[:8], fmt).date()
        except ValueError:
            continue
    raise HTTPException(400, f"无效日期: {value}")


def _parse_amount(value: Any) -> Decimal:
    if value is None or value == "":
        return Decimal("0")
    return Decimal(str(value)).quantize(Decimal("0.01"))


def create_evidence(
    db: Session,
    user: User,
    payload: Dict[str, Any],
    *,
    source_system: str = SOURCE_MANUAL,
) -> VoucherExternalEvidence:
    tenant_id = user.tenant_id
    if not tenant_id:
        raise HTTPException(400, "缺少租户上下文")
    evidence_type = payload.get("evidence_type")
    if evidence_type not in EVIDENCE_TYPES:
        raise HTTPException(400, f"不支持的证据类型: {evidence_type}")
    external_ref_no = str(payload.get("external_ref_no") or "").strip()
    if not external_ref_no:
        raise HTTPException(400, "external_ref_no 必填")

    # 租户内同类型+外部编号去重
    dup = (
        db.query(VoucherExternalEvidence)
        .filter(
            VoucherExternalEvidence.tenant_id == tenant_id,
            VoucherExternalEvidence.evidence_type == evidence_type,
            VoucherExternalEvidence.external_ref_no == external_ref_no,
        )
        .first()
    )
    if dup:
        # 更新可补充字段后返回
        for key in (
            "counterparty_name",
            "attachment_url",
            "attachment_no",
            "remark",
            "project_code",
            "period",
        ):
            if payload.get(key) is not None:
                setattr(dup, key, payload.get(key))
        if payload.get("amount") is not None:
            dup.amount = _parse_amount(payload.get("amount"))
        if payload.get("evidence_date") is not None:
            dup.evidence_date = _parse_date(payload.get("evidence_date"))
        db.flush()
        return dup

    row = VoucherExternalEvidence(
        tenant_id=tenant_id,
        evidence_no=next_no(db, VoucherExternalEvidence, tenant_id, "VEE", "evidence_no"),
        evidence_type=evidence_type,
        external_ref_no=external_ref_no,
        counterparty_name=payload.get("counterparty_name"),
        amount=_parse_amount(payload.get("amount")),
        evidence_date=_parse_date(payload.get("evidence_date") or date.today()),
        period=payload.get("period"),
        project_id=payload.get("project_id"),
        project_code=payload.get("project_code"),
        source_system=source_system,
        source_ref_table=payload.get("source_ref_table"),
        source_ref_id=payload.get("source_ref_id"),
        attachment_url=payload.get("attachment_url"),
        attachment_no=payload.get("attachment_no"),
        meta_json=json.dumps(payload.get("meta") or {}, ensure_ascii=False)
        if payload.get("meta")
        else None,
        remark=payload.get("remark"),
        created_by=user.id,
    )
    db.add(row)
    db.flush()
    return row


def list_evidences(
    db: Session,
    tenant_id: int,
    *,
    evidence_type: Optional[str] = None,
    period: Optional[str] = None,
    keyword: Optional[str] = None,
    offset: int = 0,
    limit: int = 20,
) -> Dict[str, Any]:
    q = db.query(VoucherExternalEvidence).filter(
        VoucherExternalEvidence.tenant_id == tenant_id
    )
    if evidence_type:
        q = q.filter(VoucherExternalEvidence.evidence_type == evidence_type)
    if period:
        q = q.filter(VoucherExternalEvidence.period == period)
    if keyword:
        like = f"%{keyword}%"
        q = q.filter(
            (VoucherExternalEvidence.external_ref_no.ilike(like))
            | (VoucherExternalEvidence.counterparty_name.ilike(like))
            | (VoucherExternalEvidence.evidence_no.ilike(like))
        )
    total = q.count()
    items = (
        q.order_by(VoucherExternalEvidence.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return {"total": total, "items": [serialize_evidence(x) for x in items]}


def serialize_evidence(row: VoucherExternalEvidence) -> Dict[str, Any]:
    return {
        "id": row.id,
        "tenant_id": row.tenant_id,
        "evidence_no": row.evidence_no,
        "evidence_type": row.evidence_type,
        "external_ref_no": row.external_ref_no,
        "counterparty_name": row.counterparty_name,
        "amount": float(row.amount or 0),
        "evidence_date": row.evidence_date.isoformat() if row.evidence_date else None,
        "period": row.period,
        "project_id": row.project_id,
        "project_code": row.project_code,
        "source_system": row.source_system,
        "source_ref_table": row.source_ref_table,
        "source_ref_id": row.source_ref_id,
        "attachment_url": row.attachment_url,
        "attachment_no": row.attachment_no,
        "remark": row.remark,
    }


def import_json(
    db: Session, user: User, records: List[Dict[str, Any]]
) -> Dict[str, Any]:
    created = 0
    updated = 0
    errors: List[str] = []
    for idx, raw in enumerate(records):
        try:
            before = (
                db.query(VoucherExternalEvidence)
                .filter(
                    VoucherExternalEvidence.tenant_id == user.tenant_id,
                    VoucherExternalEvidence.evidence_type == raw.get("evidence_type"),
                    VoucherExternalEvidence.external_ref_no
                    == str(raw.get("external_ref_no") or "").strip(),
                )
                .first()
            )
            create_evidence(db, user, raw, source_system=SOURCE_IMPORT)
            if before:
                updated += 1
            else:
                created += 1
        except HTTPException as exc:
            errors.append(f"row[{idx}]: {exc.detail}")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"row[{idx}]: {exc}")
    db.commit()
    return {"created": created, "updated": updated, "errors": errors}


def import_csv(db: Session, user: User, content: str) -> Dict[str, Any]:
    reader = csv.DictReader(io.StringIO(content))
    records: List[Dict[str, Any]] = []
    for row in reader:
        # 兼容中英文字段名
        mapped = {
            "evidence_type": row.get("evidence_type") or row.get("证据类型"),
            "external_ref_no": row.get("external_ref_no")
            or row.get("外部编号")
            or row.get("回单号")
            or row.get("发票号"),
            "counterparty_name": row.get("counterparty_name")
            or row.get("对方名称")
            or row.get("付款方"),
            "amount": row.get("amount") or row.get("金额"),
            "evidence_date": row.get("evidence_date")
            or row.get("日期")
            or row.get("回单日"),
            "period": row.get("period") or row.get("期间"),
            "project_code": row.get("project_code") or row.get("项目编码"),
            "attachment_url": row.get("attachment_url") or row.get("附件链接"),
            "attachment_no": row.get("attachment_no") or row.get("附件编号"),
            "remark": row.get("remark") or row.get("备注"),
        }
        records.append(mapped)
    return import_json(db, user, records)
