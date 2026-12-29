# -*- coding: utf-8 -*-
"""销售费用合规审查服务。"""

from .approval_ops import ApprovalOpsMixin
from .claim_ops import ClaimOpsMixin
from .summary_ops import SummaryOpsMixin


class SalesExpenseComplianceService(
    ClaimOpsMixin, ApprovalOpsMixin, SummaryOpsMixin
):
    """费用录入、红线引擎、审批闭环与 IPO 底稿导出。"""

    pass


__all__ = ["SalesExpenseComplianceService"]
