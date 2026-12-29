# -*- coding: utf-8 -*-
"""供应商准入 / AVL 常量与错误码。"""

from typing import Dict, FrozenSet, Tuple

REQUIRED_DOC_TYPES: Tuple[str, ...] = (
    "BUSINESS_LICENSE",
    "ISO_SYSTEM",
    "INDUSTRY_PERMIT",
    "INVOICE_INFO",
)

REQUIRED_DOC_LABELS: Dict[str, str] = {
    "BUSINESS_LICENSE": "营业执照",
    "ISO_SYSTEM": "ISO体系",
    "INDUSTRY_PERMIT": "行业许可",
    "INVOICE_INFO": "开票资料",
}

APPLICATION_STATUSES: FrozenSet[str] = frozenset(
    {"DRAFT", "SUBMITTED", "IN_SAMPLE", "PENDING_AVL", "APPROVED", "REJECTED"}
)

SAMPLE_RESULTS: FrozenSet[str] = frozenset({"PASS", "CONDITIONAL_PASS", "REJECT"})
PASSING_SAMPLE_RESULTS: FrozenSet[str] = frozenset({"PASS", "CONDITIONAL_PASS"})

AVL_STATUSES: FrozenSet[str] = frozenset(
    {"PENDING", "APPROVED", "PROBATION", "SUSPENDED", "BLACKLISTED", "EXPIRED"}
)

# 允许下单的 AVL 状态
AVL_ORDER_ALLOWED: FrozenSet[str] = frozenset({"APPROVED", "PROBATION"})

# 采购硬拦截错误码
ERR_NOT_IN_AVL = "SUPPLIER_NOT_IN_AVL"
ERR_AVL_PENDING = "SUPPLIER_AVL_PENDING"
ERR_AVL_SUSPENDED = "SUPPLIER_AVL_SUSPENDED"
ERR_AVL_BLACKLISTED = "SUPPLIER_AVL_BLACKLISTED"
ERR_AVL_EXPIRED = "SUPPLIER_AVL_EXPIRED"
ERR_QUAL_EXPIRED = "SUPPLIER_QUALIFICATION_EXPIRED"
ERR_MISSING_VENDOR = "SUPPLIER_MISSING"

DEFAULT_AVL_VALID_DAYS = 365
DEFAULT_NEXT_REVIEW_DAYS = 365


class SupplierOnboardingError(Exception):
    """业务异常：带错误码。"""

    def __init__(self, message: str, error_code: str = "SUPPLIER_ONBOARDING_ERROR"):
        super().__init__(message)
        self.message = message
        self.error_code = error_code
