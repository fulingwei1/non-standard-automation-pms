# -*- coding: utf-8 -*-
"""标准模块分类映射。"""

from typing import Optional

MODULE_CATEGORIES = ("机械", "电气", "视觉", "PLC", "上位机", "测试")
CATEGORY_ALIASES = {
    "结构": "机械",
    "软件": "上位机",
    "STRUCT": "机械",
    "SOFTWARE": "上位机",
}


def normalize_category(raw: Optional[str]) -> Optional[str]:
    if raw is None:
        return None
    value = str(raw).strip()
    if not value:
        return None
    mapped = CATEGORY_ALIASES.get(value, value)
    return mapped
