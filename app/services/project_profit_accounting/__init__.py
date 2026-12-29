# -*- coding: utf-8 -*-
"""项目毛利润/净利润统一财务口径服务。"""

from app.services.project_profit_accounting.allocation import (
    add_allocation,
    list_allocations,
    summarize_allocations,
)
from app.services.project_profit_accounting.collection_hook import (
    record_post_acceptance_expense,
    redirect_or_keep_project_cost,
    should_route_to_period_expense,
)
from app.services.project_profit_accounting.cutoff import (
    is_post_acceptance,
    resolve_final_acceptance_cutoff,
)
from app.services.project_profit_accounting.profit import (
    batch_project_profits,
    calculate_gross_margin,
    calculate_net_margin,
    calculate_project_profit,
    company_financial_metrics,
    save_snapshot,
)
from app.services.project_profit_accounting.revenue import resolve_revenue_ex_tax
from app.services.project_profit_accounting.warranty import (
    accrue_on_final_acceptance,
    current_balance,
    get_provision_rate,
    list_ledger,
    offset_with_expense,
    reverse_remaining,
    upsert_provision_rate,
)

__all__ = [
    "add_allocation",
    "accrue_on_final_acceptance",
    "batch_project_profits",
    "calculate_gross_margin",
    "calculate_net_margin",
    "calculate_project_profit",
    "company_financial_metrics",
    "current_balance",
    "get_provision_rate",
    "is_post_acceptance",
    "list_allocations",
    "list_ledger",
    "offset_with_expense",
    "record_post_acceptance_expense",
    "redirect_or_keep_project_cost",
    "resolve_final_acceptance_cutoff",
    "resolve_revenue_ex_tax",
    "reverse_remaining",
    "save_snapshot",
    "should_route_to_period_expense",
    "summarize_allocations",
    "upsert_provision_rate",
]
