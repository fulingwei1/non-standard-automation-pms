# -*- coding: utf-8 -*-
"""售前核价行 → 项目分项预算成本类别映射。"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

# 与 project_budget_items / 三算对比共用的标准成本类别
CATEGORY_LABELS: Dict[str, str] = {
    "MATERIAL": "外购件/标准件",
    "OUTSOURCING": "机加工/外协",
    "DESIGN_LABOR": "设计人工",
    "ASSEMBLY_LABOR": "装配调试人工",
    "FIELD_SERVICE": "现场服务与差旅",
    "RISK_RESERVE": "风险预备金",
    "OTHER": "其他",
}

CATEGORY_ORDER: Tuple[str, ...] = tuple(CATEGORY_LABELS.keys())

# 实际成本 cost_type / cost_category → 标准预算类别
ACTUAL_CATEGORY_MAP: Dict[str, str] = {
    "MATERIAL": "MATERIAL",
    "PURCHASE": "MATERIAL",
    "BOM": "MATERIAL",
    "材料": "MATERIAL",
    "直接材料": "MATERIAL",
    "物料": "MATERIAL",
    "OUTSOURCING": "OUTSOURCING",
    "外协": "OUTSOURCING",
    "机加工": "OUTSOURCING",
    "LABOR": "ASSEMBLY_LABOR",
    "PRODUCTION": "ASSEMBLY_LABOR",
    "人工": "ASSEMBLY_LABOR",
    "TRAVEL": "FIELD_SERVICE",
    "差旅": "FIELD_SERVICE",
    "FIELD": "FIELD_SERVICE",
    "SERVICE": "FIELD_SERVICE",
    "CHANGE": "OTHER",
    "ECN": "OTHER",
    "EXPENSE": "OTHER",
    "OTHER": "OTHER",
    "OVERHEAD": "OTHER",
    "MANUFACTURING": "OTHER",
}

_DESIGN_TOKENS = ("设计", "DESIGN", "PM", "项目管理", "工程校准")
_ASSEMBLY_TOKENS = ("装配", "调试", "UNIT", "FAT", "联调", "装调", "ASSEMBLY")
_FIELD_TOKENS = (
    "现场",
    "差旅",
    "SITE",
    "SAT",
    "RAMP",
    "SUPPORT",
    "驻场",
    "质保支持",
    "进场",
    "交付阶段",
    "TRAVEL",
)
_OUTSOURCE_TOKENS = ("外协", "机加", "OUTSOURC", "加工")
_RISK_TOKENS = ("风险", "储备", "预备", "交付保障", "交付储备", "RISK", "BUFFER")
_MATERIAL_TOKENS = ("材料", "物料", "MATERIAL", "标准件", "外购", "损耗")


def money(value: Any) -> Decimal:
    return Decimal(str(value or 0)).quantize(Decimal("0.01"))


def _text(*parts: Optional[str]) -> str:
    return " ".join(str(p or "") for p in parts).upper()


def _has(text: str, tokens: Iterable[str]) -> bool:
    return any(token.upper() in text for token in tokens)


def map_presale_line(
    *,
    kind: Optional[str],
    category: Optional[str],
    name: Optional[str] = None,
) -> str:
    """将售前核价行映射到标准成本类别。"""
    kind_key = (kind or "").strip().lower()
    blob = _text(category, name)

    if _has(blob, _RISK_TOKENS) or (category or "") in ("交付储备",):
        return "RISK_RESERVE"
    if _has(blob, _OUTSOURCE_TOKENS):
        return "OUTSOURCING"
    if kind_key == "material" or _has(blob, _MATERIAL_TOKENS):
        if (category or "") == "材料损耗":
            return "MATERIAL"
        return "MATERIAL"
    if kind_key == "labor":
        if _has(blob, _DESIGN_TOKENS):
            return "DESIGN_LABOR"
        return "ASSEMBLY_LABOR"
    if kind_key == "service" or (category or "") in ("交付阶段", "工程校准"):
        if _has(blob, _DESIGN_TOKENS) or (category or "") == "工程校准":
            return "DESIGN_LABOR"
        if _has(blob, _FIELD_TOKENS):
            return "FIELD_SERVICE"
        return "FIELD_SERVICE"
    if _has(blob, _FIELD_TOKENS):
        return "FIELD_SERVICE"
    if _has(blob, _DESIGN_TOKENS):
        return "DESIGN_LABOR"
    if _has(blob, _ASSEMBLY_TOKENS):
        return "ASSEMBLY_LABOR"
    return "OTHER"


def map_actual_category(
    cost_type: Optional[str] = None, cost_category: Optional[str] = None
) -> str:
    for token in (cost_type, cost_category):
        if not token:
            continue
        mapped = ACTUAL_CATEGORY_MAP.get(token) or ACTUAL_CATEGORY_MAP.get(
            token.upper()
        )
        if mapped:
            return mapped
        blob = _text(token)
        if _has(blob, _OUTSOURCE_TOKENS):
            return "OUTSOURCING"
        if _has(blob, _FIELD_TOKENS):
            return "FIELD_SERVICE"
        if _has(blob, _DESIGN_TOKENS):
            return "DESIGN_LABOR"
        if _has(blob, _MATERIAL_TOKENS):
            return "MATERIAL"
    return "OTHER"


def aggregate_presale_lines(
    pricing_items: Sequence[Mapping[str, Any]],
    kinds: Sequence[str],
) -> List[Dict[str, Any]]:
    """按成本类别汇总售前核价明细。"""
    buckets: Dict[str, Decimal] = {code: Decimal("0.00") for code in CATEGORY_ORDER}
    for index, item in enumerate(pricing_items):
        kind = kinds[index] if index < len(kinds) else "service"
        code = map_presale_line(
            kind=kind,
            category=item.get("category"),
            name=item.get("name"),
        )
        buckets[code] = buckets.get(code, Decimal("0.00")) + money(
            item.get("cost_total")
        )

    rows: List[Dict[str, Any]] = []
    item_no = 1
    for code in CATEGORY_ORDER:
        amount = buckets.get(code, Decimal("0.00"))
        if amount <= 0:
            continue
        rows.append(
            {
                "item_no": item_no,
                "cost_category": code,
                "cost_item": CATEGORY_LABELS[code],
                "description": f"售前核价汇总 · {CATEGORY_LABELS[code]}",
                "amount": amount,
                "source_kind": _default_kind_for_category(code),
            }
        )
        item_no += 1
    return rows


def _default_kind_for_category(code: str) -> str:
    if code == "MATERIAL":
        return "material"
    if code in ("DESIGN_LABOR", "ASSEMBLY_LABOR"):
        return "labor"
    return "service"


def empty_category_amounts() -> Dict[str, Decimal]:
    return {code: Decimal("0.00") for code in CATEGORY_ORDER}


def _item_value(item: Any, key: str) -> Any:
    if isinstance(item, Mapping):
        return item.get(key)
    return getattr(item, key, None)


def amounts_from_items(
    items: Iterable[Any],
    *,
    amount_key: str = "amount",
    category_key: str = "cost_category",
) -> Dict[str, Decimal]:
    result = empty_category_amounts()
    for item in items:
        code = _item_value(item, category_key) or "OTHER"
        if code not in result:
            code = map_actual_category(code, None)
        result[code] = result.get(code, Decimal("0.00")) + money(
            _item_value(item, amount_key)
        )
    return result
