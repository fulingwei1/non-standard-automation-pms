# -*- coding: utf-8 -*-
"""质检隔离 / MRB / 索赔联动看板。"""

from typing import Any, Dict

from sqlalchemy.orm import Session

from app.models.quality_mrb_claim_bridge import (
    QualityCostEntry,
    QualityIsolationLot,
    QualityMrbDecision,
    QualityNcr,
    SupplierQualityClaim,
)
from app.models.user import User
from app.services.quality_mrb_claim_bridge import constants as C
from app.services.quality_mrb_claim_bridge.coq_service import project_coq_stats
from app.services.quality_mrb_claim_bridge.ncr_service import list_isolation_queue
from app.services.quality_mrb_claim_bridge.serialize import claim_dict, mrb_dict, ncr_dict
from app.services.quality_mrb_claim_bridge.tenant import require_tenant


def bridge_dashboard(db: Session, user: User) -> Dict[str, Any]:
    tid = require_tenant(user)
    isolation = list_isolation_queue(db, user, status=C.LOT_ISOLATED, offset=0, limit=20)

    pending_ncrs = (
        db.query(QualityNcr)
        .filter(
            QualityNcr.tenant_id == tid,
            QualityNcr.status.in_([C.NCR_OPEN, C.NCR_MRB_PENDING]),
        )
        .order_by(QualityNcr.id.desc())
        .limit(20)
        .all()
    )
    recent_mrb = (
        db.query(QualityMrbDecision)
        .filter(QualityMrbDecision.tenant_id == tid)
        .order_by(QualityMrbDecision.id.desc())
        .limit(20)
        .all()
    )
    claims = (
        db.query(SupplierQualityClaim)
        .filter(SupplierQualityClaim.tenant_id == tid)
        .order_by(SupplierQualityClaim.id.desc())
        .limit(20)
        .all()
    )
    coq = project_coq_stats(db, user)
    isolated_count = (
        db.query(QualityIsolationLot)
        .filter_by(tenant_id=tid, status=C.LOT_ISOLATED, locked=True)
        .count()
    )
    claim_open = (
        db.query(SupplierQualityClaim)
        .filter_by(tenant_id=tid, status="OPEN")
        .count()
    )
    cost_count = db.query(QualityCostEntry).filter_by(tenant_id=tid).count()

    return {
        "summary": {
            "isolated_lots": isolated_count,
            "mrb_pending_ncrs": len(pending_ncrs),
            "open_claims": claim_open,
            "coq_entries": cost_count,
            "coq_total_amount": coq["total_amount"],
        },
        "isolation_queue": isolation["items"],
        "mrb_pending": [ncr_dict(n) for n in pending_ncrs],
        "recent_decisions": [mrb_dict(d) for d in recent_mrb],
        "claims": [claim_dict(c) for c in claims],
        "coq": coq,
    }
