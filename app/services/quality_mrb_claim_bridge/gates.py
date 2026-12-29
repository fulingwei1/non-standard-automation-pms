# -*- coding: utf-8 -*-
"""隔离批次领用/出库门禁。"""

from typing import Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.quality_mrb_claim_bridge import QualityIsolationLot
from app.services.quality_mrb_claim_bridge import constants as C
from app.services.quality_mrb_claim_bridge.tenant import has_table


def _active_lots(
    db: Session,
    tenant_id: int,
    batch_no: Optional[str] = None,
    material_id: Optional[int] = None,
):
    if not tenant_id or not has_table(db, QualityIsolationLot):
        return []
    if not batch_no and material_id is None:
        return []

    q = db.query(QualityIsolationLot).filter(
        QualityIsolationLot.tenant_id == tenant_id,
        QualityIsolationLot.status == C.LOT_ISOLATED,
        QualityIsolationLot.locked.is_(True),
    )
    if batch_no:
        q = q.filter(QualityIsolationLot.batch_no == batch_no)
        if material_id is not None:
            q = q.filter(
                (QualityIsolationLot.material_id == material_id)
                | (QualityIsolationLot.material_id.is_(None))
            )
        return q.all()

    # 无批次号时，仅匹配同物料且同样无批次的隔离记录
    return q.filter(
        QualityIsolationLot.material_id == material_id,
        (QualityIsolationLot.batch_no.is_(None)) | (QualityIsolationLot.batch_no == ""),
    ).all()


def is_batch_isolated(
    db: Session,
    tenant_id: int,
    batch_no: Optional[str] = None,
    material_id: Optional[int] = None,
) -> bool:
    """判断批次/物料是否处于隔离锁定。"""
    return bool(_active_lots(db, tenant_id, batch_no=batch_no, material_id=material_id))


def assert_batch_issuable(
    db: Session,
    tenant_id: int,
    batch_no: Optional[str] = None,
    material_id: Optional[int] = None,
) -> None:
    """隔离批次禁止生产领用或出库。"""
    lots = _active_lots(db, tenant_id, batch_no=batch_no, material_id=material_id)
    if not lots:
        return
    lot = lots[0]
    raise HTTPException(
        409,
        f"批次已隔离禁止领用/出库: lot={lot.lot_no}, batch={lot.batch_no or '-'}",
    )
