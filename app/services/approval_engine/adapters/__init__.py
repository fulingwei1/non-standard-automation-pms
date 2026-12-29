# -*- coding: utf-8 -*-
"""
审批业务适配器

将不同业务实体接入统一审批系统

支持的业务实体:
- QUOTE: 报价审批
- CONTRACT: 合同审批
- INVOICE: 发票审批
- ECN: 工程变更审批
- PROJECT: 项目审批
- TIMESHEET: 工时审批
- PURCHASE_ORDER: 采购订单审批
- OUTSOURCING_ORDER: 外协订单审批
- ACCEPTANCE_ORDER: 验收单审批
- DELIVERY_ORDER: 发货单审批
- PROJECT_BUDGET: 项目预算审批
- MODULE_REUSE_OVERRIDE: 模块复用率放行审批
"""

from .acceptance import AcceptanceOrderApprovalAdapter
from .base import ApprovalAdapter
from .budget import ProjectBudgetApprovalAdapter
from .capacity_staffing import CapacityStaffingApprovalAdapter
from .contract import ContractApprovalAdapter
from .delivery_order import DeliveryOrderApprovalAdapter
from .ecn import EcnApprovalAdapter
from .fat_gate_override import FatGateOverrideApprovalAdapter
from .invoice import InvoiceApprovalAdapter
from .outsourcing import OutsourcingOrderApprovalAdapter
from .project import ProjectApprovalAdapter
from .purchase import PurchaseOrderApprovalAdapter
from .quote import QuoteApprovalAdapter
from .timesheet import TimesheetApprovalAdapter
from .module_reuse_override import ModuleReuseOverrideApprovalAdapter

__all__ = [
    "ApprovalAdapter",
    "QuoteApprovalAdapter",
    "ContractApprovalAdapter",
    "InvoiceApprovalAdapter",
    "EcnApprovalAdapter",
    "ProjectApprovalAdapter",
    "TimesheetApprovalAdapter",
    "PurchaseOrderApprovalAdapter",
    "OutsourcingOrderApprovalAdapter",
    "AcceptanceOrderApprovalAdapter",
    "DeliveryOrderApprovalAdapter",
    "ProjectBudgetApprovalAdapter",
    "ModuleReuseOverrideApprovalAdapter",
    "CapacityStaffingApprovalAdapter",
    "FatGateOverrideApprovalAdapter",
]


# 适配器注册表
ADAPTER_REGISTRY = {
    "QUOTE": QuoteApprovalAdapter,
    "CONTRACT": ContractApprovalAdapter,
    "INVOICE": InvoiceApprovalAdapter,
    "ECN": EcnApprovalAdapter,
    "PROJECT": ProjectApprovalAdapter,
    "TIMESHEET": TimesheetApprovalAdapter,
    "PURCHASE_ORDER": PurchaseOrderApprovalAdapter,
    "OUTSOURCING_ORDER": OutsourcingOrderApprovalAdapter,
    "ACCEPTANCE_ORDER": AcceptanceOrderApprovalAdapter,
    "DELIVERY_ORDER": DeliveryOrderApprovalAdapter,
    "PROJECT_BUDGET": ProjectBudgetApprovalAdapter,
    "MODULE_REUSE_OVERRIDE": ModuleReuseOverrideApprovalAdapter,
    "CAPACITY_STAFFING": CapacityStaffingApprovalAdapter,
    "FAT_GATE_OVERRIDE": FatGateOverrideApprovalAdapter,
}


def get_adapter(entity_type: str, db):
    """
    获取指定业务类型的适配器实例

    Args:
        entity_type: 业务实体类型 (QUOTE, CONTRACT, ECN, etc.)
        db: 数据库会话

    Returns:
        对应的适配器实例

    Raises:
        ValueError: 如果entity_type不支持
    """
    if entity_type == "PAYROLL_CLOSE":
        from app.services.payroll_cost.approval import LaborAdapter

        return LaborAdapter(db)
    adapter_class = ADAPTER_REGISTRY.get(entity_type)
    if not adapter_class:
        raise ValueError(f"不支持的业务类型: {entity_type}")
    return adapter_class(db)
