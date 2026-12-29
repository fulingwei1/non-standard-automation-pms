"""编号生成（租户内）。"""

from datetime import date

from sqlalchemy.orm import Session


def next_no(db: Session, model, tenant_id: int, prefix: str, field: str = "invoice_no") -> str:
    """生成 PJyymmdd 风格以外的 AP 业务编号：前缀 + yymmdd + 三位序号。"""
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
    return f"{stem}{seq:03d}"
