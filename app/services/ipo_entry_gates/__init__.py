# -*- coding: utf-8 -*-
"""IPO 内控挂接主业务入口的薄层门禁。

复用既有内控 Service，不复制业务规则；租户未启用对应内控模块时兼容放行。
"""

from app.services.ipo_entry_gates.acceptance import (
    assert_acceptance_timeline_dates,
    assert_final_acceptance_evidence,
    assert_payment_retention_unlocked,
    assert_s9_official_final_evidence,
    apply_final_evidence_after_complete,
)
from app.services.ipo_entry_gates.bom import (
    assert_bom_mutation_allowed,
    assert_bom_release_allowed,
    assert_bom_reference_baseline,
)
from app.services.bom_version_control.gates import (
    assert_bom_active_for_procurement,
    assert_bom_active_for_requisition,
    assert_purchase_order_bom_active,
)
from app.services.ipo_entry_gates.cost import (
    assert_rd_cost_posting_allowed,
)
from app.services.ipo_entry_gates.purchase import (
    assert_purchase_order_gates,
    assert_purchase_order_related_party,
    assert_purchase_price_fairness,
    assert_purchase_supplier_avl,
)

__all__ = [
    "assert_purchase_order_gates",
    "assert_purchase_supplier_avl",
    "assert_purchase_price_fairness",
    "assert_purchase_order_related_party",
    "assert_bom_release_allowed",
    "assert_bom_mutation_allowed",
    "assert_bom_reference_baseline",
    "assert_bom_active_for_procurement",
    "assert_bom_active_for_requisition",
    "assert_purchase_order_bom_active",
    "assert_rd_cost_posting_allowed",
    "assert_final_acceptance_evidence",
    "assert_acceptance_timeline_dates",
    "apply_final_evidence_after_complete",
    "assert_payment_retention_unlocked",
    "assert_s9_official_final_evidence",
]
