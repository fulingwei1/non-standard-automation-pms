# -*- coding: utf-8 -*-
"""租户内安全递增单号。"""

from datetime import date

from sqlalchemy.orm import Session


def next_no(
    db: Session,
    model,
    tenant_id: int,
    prefix: str,
    field: str = "evidence_no",
) -> str:
    """生成 {prefix}{yymmdd}{seq:03d}，按租户+前缀递增。"""
    today = date.today()
    stem = f"{prefix}{today.strftime('%y%m%d')}"
    col = getattr(model, field)
    latest = (
        db.query(model)
        .filter(model.tenant_id == tenant_id, col.like(f"{stem}%"))
        .order_by(col.desc())
        .first()
    )
    seq = 1
    if latest is not None:
        raw = getattr(latest, field) or ""
        try:
            seq = int(raw[-3:]) + 1
        except ValueError:
            seq = 1
    while True:
        candidate = f"{stem}{seq:03d}"
        exists = (
            db.query(model.id)
            .filter(model.tenant_id == tenant_id, col == candidate)
            .first()
        )
        if not exists:
            return candidate
        seq += 1
