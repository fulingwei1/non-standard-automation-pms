# -*- coding: utf-8 -*-
"""质检隔离 / MRB / 供应商索赔联动服务包。"""

from app.services.quality_mrb_claim_bridge.claim_service import (
    create_supplier_claim,
    export_claims_csv,
    list_claims,
)
from app.services.quality_mrb_claim_bridge.coq_service import (
    list_cost_entries,
    project_coq_stats,
)
from app.services.quality_mrb_claim_bridge.dashboard import bridge_dashboard
from app.services.quality_mrb_claim_bridge.gates import (
    assert_batch_issuable,
    is_batch_isolated,
)
from app.services.quality_mrb_claim_bridge.mrb_service import submit_mrb_decision
from app.services.quality_mrb_claim_bridge.ncr_service import (
    list_isolation_queue,
    sync_fail_inspection_to_ncr,
)

__all__ = [
    "assert_batch_issuable",
    "bridge_dashboard",
    "create_supplier_claim",
    "export_claims_csv",
    "is_batch_isolated",
    "list_claims",
    "list_cost_entries",
    "list_isolation_queue",
    "project_coq_stats",
    "submit_mrb_decision",
    "sync_fail_inspection_to_ncr",
]
