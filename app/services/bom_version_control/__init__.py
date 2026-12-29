# -*- coding: utf-8 -*-
"""BOM 唯一生效版本强管控（F06）。"""

from app.services.bom_version_control.constants import (
    BOM_STATUS_DRAFT,
    BOM_STATUS_OBSOLETE,
    BOM_STATUS_RELEASED,
    ACTIVE_BOM_STATUSES,
)
from app.services.bom_version_control.service import (
    find_active_bom_version,
    get_bom_item_key,
    release_and_supersede_previous,
)
from app.services.bom_version_control.in_transit_impact import (
    list_purchase_impacts_for_bom,
    scan_and_record_in_transit_impacts,
)
from app.services.bom_version_control.gates import (
    assert_bom_active_for_procurement,
    assert_bom_active_for_requisition,
    resolve_bom_from_purchase_order,
)

__all__ = [
    "BOM_STATUS_DRAFT",
    "BOM_STATUS_OBSOLETE",
    "BOM_STATUS_RELEASED",
    "ACTIVE_BOM_STATUSES",
    "find_active_bom_version",
    "get_bom_item_key",
    "release_and_supersede_previous",
    "list_purchase_impacts_for_bom",
    "scan_and_record_in_transit_impacts",
    "assert_bom_active_for_procurement",
    "assert_bom_active_for_requisition",
    "resolve_bom_from_purchase_order",
]
