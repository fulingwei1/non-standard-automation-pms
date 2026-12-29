# -*- coding: utf-8 -*-
"""销售费用合规常量与默认红线阈值。"""

from decimal import Decimal
from typing import Dict

EXPENSE_TYPES = frozenset(
    {
        "TRAVEL",
        "ENTERTAINMENT",
        "EXHIBITION",
        "AFTERSALES_SUBSIDY",
        "INTERMEDIARY",
    }
)

EXPENSE_TYPE_LABELS = {
    "TRAVEL": "差旅",
    "ENTERTAINMENT": "业务招待",
    "EXHIBITION": "展会推广",
    "AFTERSALES_SUBSIDY": "售后现场补贴",
    "INTERMEDIARY": "居间/技术服务费",
}

CLAIM_STATUSES = frozenset(
    {"DRAFT", "SUBMITTED", "ESCALATED", "APPROVED", "REJECTED"}
)

# 红线规则编码
RULE_ENTERTAIN_SINGLE = "ENTERTAIN_SINGLE_LIMIT"
RULE_ENTERTAIN_PER_PERSON = "ENTERTAIN_PER_PERSON_LIMIT"
RULE_ENTERTAIN_SAME_DAY = "ENTERTAIN_SAME_DAY_FREQ"
RULE_TRAVEL_EVIDENCE = "TRAVEL_MISSING_EVIDENCE"
RULE_DUPLICATE_INVOICE = "DUPLICATE_INVOICE"
RULE_INTERMEDIARY_EVIDENCE = "INTERMEDIARY_MISSING_EVIDENCE"
RULE_PROJECT_CUSTOMER_REQUIRED = "PROJECT_OR_CUSTOMER_REQUIRED"

DEFAULT_THRESHOLDS: Dict[str, Dict] = {
    RULE_ENTERTAIN_SINGLE: {
        "rule_name": "单笔招待费超标",
        "threshold_amount": Decimal("3000.00"),
        "severity": "FLAG",
        "description": "单笔业务招待费超过阈值需例外说明并升级审批",
    },
    RULE_ENTERTAIN_PER_PERSON: {
        "rule_name": "人均招待费超标",
        "threshold_amount": Decimal("500.00"),
        "severity": "FLAG",
        "description": "人均业务招待费超过阈值需例外说明并升级审批",
    },
    RULE_ENTERTAIN_SAME_DAY: {
        "rule_name": "同日同客户高频大额招待",
        "threshold_amount": Decimal("5000.00"),
        "threshold_count": 2,
        "severity": "FLAG",
        "description": "同日同客户累计招待次数或金额超标",
    },
    RULE_TRAVEL_EVIDENCE: {
        "rule_name": "差旅缺少行程/审批佐证",
        "severity": "BLOCK",
        "description": "差旅报销须附出差行程与审批佐证",
    },
    RULE_DUPLICATE_INVOICE: {
        "rule_name": "发票号重复报销",
        "severity": "BLOCK",
        "description": "同一租户下发票号码不可重复报销",
    },
    RULE_INTERMEDIARY_EVIDENCE: {
        "rule_name": "居间费缺少合同与交付证据",
        "severity": "BLOCK",
        "description": "居间/技术服务费须附合同与服务交付证据",
    },
    RULE_PROJECT_CUSTOMER_REQUIRED: {
        "rule_name": "必须关联项目或客户",
        "severity": "BLOCK",
        "description": "销售费用必须归集到具体项目或客户",
    },
}
