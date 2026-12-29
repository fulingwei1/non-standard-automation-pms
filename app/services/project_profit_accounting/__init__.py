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
from app.services.project_profit_accounting.comparison_export import (
    export_comparison_csv,
)
from app.services.project_profit_accounting.dual_allocation import (
    allocate_common_pools,
    compare_allocation_schemes,
    upsert_common_pool,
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
from app.services.project_profit_accounting.scheme_config import (
    get_default_scheme,
    get_scheme_setting,
    list_scheme_audits,
    set_default_scheme,
)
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
    "allocate_common_pools",
    "batch_project_profits",
    "calculate_gross_margin",
    "calculate_net_margin",
    "calculate_project_profit",
    "company_financial_metrics",
    "compare_allocation_schemes",
    "current_balance",
    "export_comparison_csv",
    "get_default_scheme",
    "get_provision_rate",
    "get_scheme_setting",
    "is_post_acceptance",
    "list_allocations",
    "list_ledger",
    "list_scheme_audits",
    "offset_with_expense",
    "record_post_acceptance_expense",
    "redirect_or_keep_project_cost",
    "resolve_final_acceptance_cutoff",
    "resolve_revenue_ex_tax",
    "reverse_remaining",
    "save_snapshot",
    "set_default_scheme",
    "should_route_to_period_expense",
    "summarize_allocations",
    "upsert_common_pool",
    "upsert_provision_rate",
]
