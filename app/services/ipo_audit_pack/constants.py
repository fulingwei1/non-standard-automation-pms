# -*- coding: utf-8 -*-
"""IPO 审计证据节点常量定义。"""

from typing import Dict, List, TypedDict


class EvidenceNodeDef(TypedDict):
    key: str
    name: str
    weight: float
    description: str


# 北交所 IPO 收入确认 / 成本归集 / 内控核查 8 大证据节点（等权 12.5）
EVIDENCE_NODES: List[EvidenceNodeDef] = [
    {
        "key": "initiation_approval",
        "name": "立项审批",
        "weight": 12.5,
        "description": "项目立项申请与审批通过记录",
    },
    {
        "key": "contract_signing",
        "name": "合同签署",
        "weight": 12.5,
        "description": "已签署/执行中的销售合同",
    },
    {
        "key": "bom_procurement",
        "name": "BOM/采购与入库",
        "weight": 12.5,
        "description": "BOM、采购订单与货物入库凭证",
    },
    {
        "key": "production_labor",
        "name": "生产领料与工时归集",
        "weight": 12.5,
        "description": "生产领料单与已审批工时",
    },
    {
        "key": "delivery_receipt",
        "name": "发货/签收凭证",
        "weight": 12.5,
        "description": "发货单与客户签收记录",
    },
    {
        "key": "final_acceptance",
        "name": "客户终验签章报告",
        "weight": 12.5,
        "description": "终验收单与客户签章报告",
    },
    {
        "key": "invoice_payment",
        "name": "开票与银行回款匹配",
        "weight": 12.5,
        "description": "发票开具与回款匹配",
    },
    {
        "key": "aftersales_warranty",
        "name": "售后/质保记录",
        "weight": 12.5,
        "description": "质保起止与售后服务记录",
    },
]

NODE_BY_KEY: Dict[str, EvidenceNodeDef] = {n["key"]: n for n in EVIDENCE_NODES}

# 节点完整度状态
STATUS_COMPLETE = "complete"
STATUS_MISSING = "missing"
STATUS_ABNORMAL = "abnormal"

# 风险等级（按就绪度评分）
RISK_LOW = "low"
RISK_MEDIUM = "medium"
RISK_HIGH = "high"
RISK_CRITICAL = "critical"

SIGNED_CONTRACT_STATUSES = frozenset(
    {"SIGNED", "EXECUTING", "COMPLETED", "signed", "executing", "completed"}
)
APPROVED_INITIATION_STATUSES = frozenset(
    {"APPROVED", "approved", "COMPLETED", "completed"}
)
APPROVED_TIMESHEET_STATUSES = frozenset({"APPROVED", "approved"})
ISSUED_REQUISITION_STATUSES = frozenset(
    {"ISSUED", "COMPLETED", "issued", "completed", "APPROVED", "approved"}
)
RECEIVED_DELIVERY_STATUSES = frozenset({"received", "RECEIVED", "shipped", "SHIPPED"})
PASSED_ACCEPTANCE_STATUSES = frozenset({"PASSED", "passed", "COMPLETED", "completed"})
ISSUED_INVOICE_STATUSES = frozenset(
    {"ISSUED", "PAID", "issued", "paid", "APPROVED", "approved"}
)

# 导出脱敏字段（无敏感权限时替换）
SENSITIVE_FIELD_KEYS = frozenset(
    {
        "buyer_tax_no",
        "customer_phone",
        "receiver_phone",
        "customer_contact",
        "customer_signature",
        "bank_account",
        "tax_no",
    }
)
MASK_PLACEHOLDER = "***"
