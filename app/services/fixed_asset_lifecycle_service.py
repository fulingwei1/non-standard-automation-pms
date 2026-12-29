# -*- coding: utf-8 -*-
"""固定资产全生命周期服务门面（独立命名空间入口）。

实现拆分在 app.services.fixed_asset_lifecycle 包内，本文件保持对外稳定导入路径。
"""

from app.services.fixed_asset_lifecycle import (
    asset,
    audit,
    conversion,
    depreciation,
    disposal,
    inventory,
    policy,
)

__all__ = [
    "policy",
    "asset",
    "depreciation",
    "inventory",
    "disposal",
    "conversion",
    "audit",
]
