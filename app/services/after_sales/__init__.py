# -*- coding: utf-8 -*-
"""售后质保 / 客诉工单 / 备件领用闭环服务。"""

from app.services.after_sales.ticket_workflow import (
    append_ticket_timeline,
    apply_ticket_audit_timestamps,
    map_support_problem_type,
    normalize_fault_category,
)
from app.services.after_sales.warranty_calculator import (
    add_months,
    compute_warranty_window,
    evaluate_project_warranty,
    expire_outdated_warranties,
    format_date_safe,
    is_warranty_active,
    resolve_acceptance_start_date,
)
from app.services.after_sales.warranty_cost_service import (
    post_after_sales_cost,
    record_spare_issue_and_costs,
    summarize_warranty_costs,
)

__all__ = [
    "add_months",
    "append_ticket_timeline",
    "apply_ticket_audit_timestamps",
    "compute_warranty_window",
    "evaluate_project_warranty",
    "expire_outdated_warranties",
    "format_date_safe",
    "is_warranty_active",
    "map_support_problem_type",
    "normalize_fault_category",
    "post_after_sales_cost",
    "record_spare_issue_and_costs",
    "resolve_acceptance_start_date",
    "summarize_warranty_costs",
]
