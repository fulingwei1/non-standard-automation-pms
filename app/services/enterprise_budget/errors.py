# -*- coding: utf-8 -*-
"""全面预算错误码。"""

from decimal import Decimal
from typing import Any, Dict, Optional


class EnterpriseBudgetError(Exception):
    """业务错误，携带错误码与结构化载荷。"""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        remaining: Optional[Decimal] = None,
        extra: Optional[Dict[str, Any]] = None,
    ):
        super().__init__(message)
        self.code = code
        self.message = message
        self.remaining = remaining
        self.extra = extra or {}

    def to_dict(self) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "error_code": self.code,
            "message": self.message,
        }
        if self.remaining is not None:
            payload["remaining"] = str(self.remaining)
        if self.extra:
            payload.update(self.extra)
        return payload


EB_NOT_FOUND = "EB_NOT_FOUND"
EB_TENANT_MISMATCH = "EB_TENANT_MISMATCH"
EB_PLAN_LOCKED = "EB_PLAN_LOCKED"
EB_INVALID_STATUS = "EB_INVALID_STATUS"
EB_INVALID_INPUT = "EB_INVALID_INPUT"
EB_INSUFFICIENT_AVAILABLE = "EB_INSUFFICIENT_AVAILABLE"
EB_BUDGET_HARD_BLOCK = "EB_BUDGET_HARD_BLOCK"
EB_ADJUSTMENT_INVALID = "EB_ADJUSTMENT_INVALID"
