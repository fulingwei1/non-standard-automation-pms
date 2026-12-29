# -*- coding: utf-8 -*-
"""项目利润统一口径常量。"""

from decimal import Decimal

DEFAULT_VAT_RATE = Decimal("13.00")
DEFAULT_PROVISION_RATE = Decimal("2.00")
MIN_PROVISION_RATE = Decimal("1.50")
MAX_PROVISION_RATE = Decimal("3.00")

REVENUE_BASIS_CONTRACT_NET = "CONTRACT_NET"
REVENUE_BASIS_GROSS_DERIVED = "GROSS_DERIVED"
REVENUE_BASIS_MISSING = "MISSING"

ENTRY_ACCRUAL = "ACCRUAL"
ENTRY_UTILIZE = "UTILIZE"
ENTRY_REVERSE = "REVERSE"

TREATMENT_SELLING = "SELLING_EXPENSE"
TREATMENT_PROVISION = "WARRANTY_PROVISION"

# 终验验收完成状态（状态机写 PASSED；历史入口可能写 COMPLETED）
FINAL_ACCEPTANCE_DONE_STATUSES = ("PASSED", "COMPLETED")
FINAL_ACCEPTANCE_PASSED_RESULTS = ("PASSED",)

EXPENSE_CLASS_ADMIN = "ADMIN"
EXPENSE_CLASS_RD = "RD"
EXPENSE_CLASS_FINANCE = "FINANCE"
EXPENSE_CLASS_SELLING = "SELLING"
EXPENSE_CLASS_TAX = "TAX_SURCHARGE"

# 销售费用类财务成本类型（差旅/招待/展会/居间等）
SELLING_COST_TYPES = frozenset(
    {
        "TRAVEL",
        "ENTERTAINMENT",
        "EXHIBITION",
        "BROKERAGE",
        "COMMISSION",
        "SELLING",
        "差旅",
        "招待",
        "展会",
        "居间",
    }
)

# 计入主营业务成本的成本类型
COGS_COST_TYPES = frozenset(
    {
        "MATERIAL",
        "LABOR",
        "OUTSOURCING",
        "MANUFACTURING",
        "OVERHEAD",
        "CHANGE",
        "PURCHASE",
        "BOM",
        "PRODUCTION",
        "材料",
        "人工",
        "外协",
        "制造",
    }
)
