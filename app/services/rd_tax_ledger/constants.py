# -*- coding: utf-8 -*-
"""研发税务辅助账常量与枚举。"""

from decimal import Decimal

# 国税总局《研发支出辅助账（2021版）》六大类
EXPENSE_CATEGORIES = {
    "PERSONNEL": "人员人工费用",
    "DIRECT_INPUT": "直接投入费用",
    "DEPRECIATION": "折旧费用",
    "INTANGIBLE_AMORT": "无形资产摊销",
    "DESIGN": "新产品设计费等",
    "OTHER": "其他相关费用",
}

# 前五类（其他相关费用限额基数）
BASE_CATEGORIES = (
    "PERSONNEL",
    "DIRECT_INPUT",
    "DEPRECIATION",
    "INTANGIBLE_AMORT",
    "DESIGN",
)

OTHER_CATEGORY = "OTHER"
DEFAULT_OTHER_CAP_RATIO = Decimal("10")
DEFAULT_FULL_TIME_RATIO = Decimal("50")

PROJECT_STATUSES = (
    "DRAFT",
    "PENDING_APPROVAL",
    "APPROVED",
    "IN_PROGRESS",
    "CLOSED",
    "TERMINATED",
)

# 允许归集费用的状态
EXPENSE_ALLOWED_STATUSES = ("APPROVED", "IN_PROGRESS")

# 结题后禁止新增费用的状态
EXPENSE_BLOCKED_STATUSES = ("CLOSED", "TERMINATED", "DRAFT", "PENDING_APPROVAL")

MILESTONE_TYPES = ("SCHEME", "PROTOTYPE", "TEST")
MILESTONE_CONCLUSIONS = ("PASS", "CONDITIONAL", "FAIL")

IP_TYPES = ("INVENTION", "UTILITY", "DESIGN", "SOFTWARE")
IP_LEGAL_STATUSES = ("PENDING", "GRANTED", "REJECTED", "EXPIRED", "ABANDONED")

PERM_READ = "rd_tax_ledger:read"
PERM_WRITE = "rd_tax_ledger:write"
PERM_EXPORT = "rd_tax_ledger:export"
PERM_APPROVE = "rd_tax_ledger:approve"
