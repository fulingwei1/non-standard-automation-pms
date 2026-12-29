# -*- coding: utf-8 -*-
"""ITGC 与集团合并抵消统一服务门面。"""

from sqlalchemy.orm import Session

from app.services.itgc_group_consolidation.finance_ops import FinanceOpsMixin
from app.services.itgc_group_consolidation.itgc_ops import ItgcOpsMixin


class ItgcGroupConsolidationService(ItgcOpsMixin, FinanceOpsMixin):
    """聚合 ITGC 运维审计与集团财务合并抵消能力。"""

    def __init__(self, db: Session):
        self.db = db
