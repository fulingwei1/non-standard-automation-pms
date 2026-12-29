# -*- coding: utf-8 -*-
"""发出商品台账与存货盘点/函证服务包。

设计实践对照（ERPNext）：
- Delivery Note：发货后库存减少，但收入/成本可能未结转；本模块用台账跟踪
  「已发货未终验」直至核销转主营业务成本。
- Stock Reconciliation：账面数量与实盘差异入账；本模块拆为盘点任务、明细行、
  差异审批单（仓库/生产复核 → 财务审批）并导出 IPO 监盘底稿。
"""

from app.services.shipped_goods_audit import confirmation, dashboard, export, ledger, stock_count

__all__ = ["ledger", "confirmation", "stock_count", "dashboard", "export"]
