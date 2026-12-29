# -*- coding: utf-8 -*-
"""公司级全面预算管理 API 包。"""

from app.api.v1.endpoints.enterprise_budget.common import router
from app.api.v1.endpoints.enterprise_budget import execution as _execution  # noqa: F401
from app.api.v1.endpoints.enterprise_budget import plans as _plans  # noqa: F401
from app.api.v1.endpoints.enterprise_budget import reports as _reports  # noqa: F401

__all__ = ["router"]
