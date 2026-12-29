# -*- coding: utf-8 -*-
"""租户三费分摊口径默认设置与审计。"""

from datetime import date
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.project_profit_accounting import (
    AllocationSchemeAuditLog,
    AllocationSchemeSetting,
)
from app.services.project_profit_accounting.constants import (
    ALLOWED_ALLOCATION_SCHEMES,
    DEFAULT_ALLOCATION_SCHEME,
    SCHEME_LABELS,
)


def get_default_scheme(
    db: Session, tenant_id: int, fiscal_year: Optional[int] = None
) -> str:
    year = fiscal_year or date.today().year
    row = (
        db.query(AllocationSchemeSetting)
        .filter(
            AllocationSchemeSetting.tenant_id == tenant_id,
            AllocationSchemeSetting.fiscal_year == year,
        )
        .first()
    )
    if row and row.default_scheme in ALLOWED_ALLOCATION_SCHEMES:
        return row.default_scheme
    return DEFAULT_ALLOCATION_SCHEME


def get_scheme_setting(
    db: Session, tenant_id: int, fiscal_year: Optional[int] = None
) -> Dict[str, Any]:
    year = fiscal_year or date.today().year
    row = (
        db.query(AllocationSchemeSetting)
        .filter(
            AllocationSchemeSetting.tenant_id == tenant_id,
            AllocationSchemeSetting.fiscal_year == year,
        )
        .first()
    )
    scheme = (
        row.default_scheme
        if row and row.default_scheme in ALLOWED_ALLOCATION_SCHEMES
        else DEFAULT_ALLOCATION_SCHEME
    )
    return {
        "tenant_id": tenant_id,
        "fiscal_year": year,
        "default_scheme": scheme,
        "default_scheme_label": SCHEME_LABELS.get(scheme, scheme),
        "remark": row.remark if row else None,
        "updated_by": row.updated_by if row else None,
    }


def set_default_scheme(
    db: Session,
    *,
    tenant_id: int,
    new_scheme: str,
    changed_by: int,
    change_reason: str,
    fiscal_year: Optional[int] = None,
    remark: Optional[str] = None,
) -> Dict[str, Any]:
    scheme = (new_scheme or "").upper()
    if scheme not in ALLOWED_ALLOCATION_SCHEMES:
        raise ValueError(f"不支持的分摊口径: {new_scheme}")
    reason = (change_reason or "").strip()
    if not reason:
        raise ValueError("变更口径必须填写原因（IPO 会计政策一贯性核查）")

    year = fiscal_year or date.today().year
    row = (
        db.query(AllocationSchemeSetting)
        .filter(
            AllocationSchemeSetting.tenant_id == tenant_id,
            AllocationSchemeSetting.fiscal_year == year,
        )
        .first()
    )
    old_scheme = row.default_scheme if row else None
    if row:
        row.default_scheme = scheme
        row.updated_by = changed_by
        if remark is not None:
            row.remark = remark
    else:
        row = AllocationSchemeSetting(
            tenant_id=tenant_id,
            fiscal_year=year,
            default_scheme=scheme,
            updated_by=changed_by,
            remark=remark,
        )
        db.add(row)

    if old_scheme != scheme:
        audit = AllocationSchemeAuditLog(
            tenant_id=tenant_id,
            fiscal_year=year,
            old_scheme=old_scheme,
            new_scheme=scheme,
            change_reason=reason,
            changed_by=changed_by,
            changed_at=date.today(),
        )
        db.add(audit)
    db.flush()
    return {
        "tenant_id": tenant_id,
        "fiscal_year": year,
        "old_scheme": old_scheme,
        "new_scheme": scheme,
        # 与 GET /allocation-scheme 字段对齐，便于前端直接读取
        "default_scheme": scheme,
        "changed": old_scheme != scheme,
        "default_scheme_label": SCHEME_LABELS.get(scheme, scheme),
    }


def list_scheme_audits(
    db: Session, tenant_id: int, fiscal_year: Optional[int] = None
) -> List[Dict[str, Any]]:
    query = db.query(AllocationSchemeAuditLog).filter(
        AllocationSchemeAuditLog.tenant_id == tenant_id
    )
    if fiscal_year is not None:
        query = query.filter(AllocationSchemeAuditLog.fiscal_year == fiscal_year)
    rows = query.order_by(AllocationSchemeAuditLog.id.desc()).all()
    return [
        {
            "id": r.id,
            "fiscal_year": r.fiscal_year,
            "old_scheme": r.old_scheme,
            "new_scheme": r.new_scheme,
            "old_scheme_label": SCHEME_LABELS.get(r.old_scheme or "", r.old_scheme),
            "new_scheme_label": SCHEME_LABELS.get(r.new_scheme, r.new_scheme),
            "change_reason": r.change_reason,
            "changed_by": r.changed_by,
            "changed_at": r.changed_at.isoformat() if r.changed_at else None,
        }
        for r in rows
    ]
