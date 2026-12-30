# -*- coding: utf-8 -*-
"""外部审计授权常量。"""

from typing import Dict, List, Set

INTERMEDIARY_TYPES: Set[str] = {"BROKER", "CPA", "LAWYER", "OTHER"}

MASK_LEVELS: Set[str] = {"STANDARD", "STRICT", "NONE"}

GRANT_STATUSES: Set[str] = {"ACTIVE", "REVOKED", "EXPIRED"}

AUDIT_SCOPES: List[str] = [
    "revenue",
    "inventory",
    "voucher",
    "workpaper",
    "ai_evidence",
    "rd_compliance",
]

SCOPE_LABELS: Dict[str, str] = {
    "revenue": "收入确认",
    "inventory": "存货核查",
    "voucher": "凭证查阅",
    "workpaper": "底稿中心",
    "ai_evidence": "AI 证据",
    "rd_compliance": "研发合规",
}

# 范围 → 允许访问的路径前缀（portal 内相对路径）
SCOPE_PATH_PREFIXES: Dict[str, List[str]] = {
    "revenue": ["/portal/scopes/revenue", "/portal/export/revenue"],
    "inventory": ["/portal/scopes/inventory", "/portal/export/inventory"],
    "voucher": ["/portal/scopes/voucher", "/portal/export/voucher"],
    "workpaper": ["/portal/scopes/workpaper", "/portal/export/workpaper"],
    "ai_evidence": ["/portal/scopes/ai_evidence", "/portal/export/ai_evidence"],
    "rd_compliance": ["/portal/scopes/rd_compliance", "/portal/export/rd_compliance"],
}

# 所有 portal 公共只读前缀（摘要/会话信息）
PORTAL_COMMON_PREFIXES: List[str] = [
    "/api/v1/system/external-audit/portal/me",
    "/api/v1/system/external-audit/portal/summary",
]

PORTAL_BASE = "/api/v1/system/external-audit"

WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

TOKEN_HEADER = "X-External-Audit-Token"
TOKEN_PREFIX = "eat_"

DEFAULT_WATERMARK = "{org} | {visitor} | {date} | {grant_no}"

GRANT_NO_PREFIX = "EAG"
