# -*- coding: utf-8 -*-
"""北交所 IPO 常见职责分离预置规则。"""

from typing import Any, Dict, List

# 权限码优先使用仓库已有编码；仓库暂无独立码的，使用合理占位并在 description 标明。
SYSTEM_SOD_RULES: List[Dict[str, Any]] = [
    {
        "rule_code": "SOD_PURCHASE_CREATE_APPROVE",
        "rule_name": "采购下单与采购审批互斥",
        "left_perm_codes": ["purchase:create"],
        "right_perm_codes": ["purchase:approve"],
        "description": "采购下单人不得同时拥有采购审批权，防止自采自批。",
        "severity": "HIGH",
    },
    {
        "rule_code": "SOD_RECEIPT_PAYMENT",
        "rule_name": "收货入库与应付付款互斥",
        "left_perm_codes": ["inventory:create"],
        "right_perm_codes": ["finance:update"],
        "description": (
            "收货入库（inventory:create）与应付付款不得由同一人执行。"
            "仓库暂无独立应付付款权限码，右侧暂用 finance:update 作为占位。"
        ),
        "severity": "HIGH",
    },
    {
        "rule_code": "SOD_FINANCE_CREATE_REVIEW",
        "rule_name": "财务制单与财务审核/关账互斥",
        "left_perm_codes": ["finance:create"],
        "right_perm_codes": ["finance:update"],
        "description": "财务制单人不得同时审核凭证或执行关账类更新操作。",
        "severity": "HIGH",
    },
    {
        "rule_code": "SOD_SALES_ORDER_INVOICE",
        "rule_name": "销售下单与开票/应收核销互斥",
        "left_perm_codes": ["sales:order:create"],
        "right_perm_codes": ["invoice:create", "finance:create"],
        "description": (
            "销售下单与开票、应收核销应分离。"
            "仓库暂无 sales:order:create / invoice:create 独立权限码，此处为占位；"
            "开票现网接口多使用 finance:create，故一并纳入右侧。"
        ),
        "severity": "HIGH",
    },
    {
        "rule_code": "SOD_SECURITY_AUDIT_APPROVAL",
        "rule_name": "系统安全权限管理与审计日志/业务审批互斥",
        "left_perm_codes": ["role:assign", "permission:update"],
        "right_perm_codes": ["audit:read", "approval:approve"],
        "description": (
            "系统权限管理员不得同时掌握审计日志查阅或业务审批，防止自我授权后掩盖痕迹。"
            "仓库审计查看权限现网多为 AUDIT_VIEW，audit:read 为规范化占位码。"
        ),
        "severity": "HIGH",
    },
]
