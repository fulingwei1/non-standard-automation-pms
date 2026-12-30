# -*- coding: utf-8 -*-
"""部署模式（full / ipo_standalone）常量与运行时配置。

公开接口挂在 app.main（不在 app/api），避免抬高权限覆盖 NONE 基线。
"""

from __future__ import annotations

from typing import Any, Dict, List

DEPLOY_MODE_FULL = "full"
DEPLOY_MODE_IPO_STANDALONE = "ipo_standalone"
VALID_DEPLOY_MODES = frozenset({DEPLOY_MODE_FULL, DEPLOY_MODE_IPO_STANDALONE})

DEFAULT_BRAND_FULL = "非标自动化项目管理系统"
DEFAULT_BRAND_IPO_STANDALONE = "序川科技 · AI IPO 合规与尽调平台"

IPO_STANDALONE_DEFAULT_ROUTE = "/finance/ipo-workpaper-hub"
FULL_DEFAULT_ROUTE = "/"

# 轻模式展示的 8 大 IPO 模块 + 最小系统入口
IPO_STANDALONE_MODULES: List[Dict[str, str]] = [
    {
        "key": "erp_connector",
        "path": "/finance/erp-connector",
        "name": "ERP数据接口与清洗",
    },
    {
        "key": "revenue_compliance",
        "path": "/finance/revenue-compliance",
        "name": "收入真实性核查",
    },
    {
        "key": "margin_waterfall",
        "path": "/finance/margin-waterfall",
        "name": "项目成本与毛利核查",
    },
    {
        "key": "inventory_compliance",
        "path": "/finance/inventory-compliance",
        "name": "存货账实核查",
    },
    {
        "key": "rd_expense",
        "path": "/finance/timesheet-cost-rd-bridge",
        "name": "研发费用核查",
    },
    {
        "key": "ai_evidence",
        "path": "/finance/ai-evidence",
        "name": "AI文档识别与证据关联",
    },
    {
        "key": "voucher_evidence",
        "path": "/finance/voucher-evidence",
        "name": "凭证↔外部证据勾稽",
    },
    {
        "key": "ipo_workpaper_hub",
        "path": "/finance/ipo-workpaper-hub",
        "name": "四大循环一键底稿与迎检总控台",
    },
    {
        "key": "external_audit",
        "path": "/system/external-audit-access",
        "name": "外部审计只读授权",
    },
    {
        "key": "account_permission",
        "path": "/system/account-permission-center",
        "name": "账号权限中心",
    },
    {
        "key": "organization",
        "path": "/system/organization-center",
        "name": "组织架构中心",
    },
    {
        "key": "feishu_rdm",
        "path": "/finance/erp-connector/feishu-rdm",
        "name": "飞书 RDM 对接",
    },
    {
        "key": "feishu_integration",
        "path": "/integrations/feishu",
        "name": "飞书消息通知",
    },
    {
        "key": "settings",
        "path": "/settings",
        "name": "个人设置",
    },
]


def normalize_deploy_mode(value: str | None) -> str:
    mode = (value or DEPLOY_MODE_FULL).strip().lower()
    if mode not in VALID_DEPLOY_MODES:
        return DEPLOY_MODE_FULL
    return mode


def resolve_brand_name(
    deploy_mode: str,
    brand_name: str | None = None,
    app_name: str | None = None,
) -> str:
    explicit = (brand_name or "").strip()
    if explicit:
        return explicit
    if normalize_deploy_mode(deploy_mode) == DEPLOY_MODE_IPO_STANDALONE:
        return DEFAULT_BRAND_IPO_STANDALONE
    return (app_name or "").strip() or DEFAULT_BRAND_FULL


def build_runtime_config(settings: Any) -> Dict[str, Any]:
    """构造前端可读的运行时部署配置。"""
    deploy_mode = normalize_deploy_mode(getattr(settings, "APP_DEPLOY_MODE", None))
    brand_name = resolve_brand_name(
        deploy_mode,
        brand_name=getattr(settings, "APP_BRAND_NAME", None),
        app_name=getattr(settings, "APP_NAME", None),
    )
    is_standalone = deploy_mode == DEPLOY_MODE_IPO_STANDALONE
    return {
        "deploy_mode": deploy_mode,
        "brand_name": brand_name,
        "default_route": (
            IPO_STANDALONE_DEFAULT_ROUTE if is_standalone else FULL_DEFAULT_ROUTE
        ),
        "enabled_modules": list(IPO_STANDALONE_MODULES) if is_standalone else [],
        "app_name": getattr(settings, "APP_NAME", DEFAULT_BRAND_FULL),
        "app_version": getattr(settings, "APP_VERSION", "1.0.0"),
    }
