# -*- coding: utf-8 -*-
"""敏感字段脱敏（按权限）。"""

from typing import Any, Dict, Iterable, Mapping, MutableMapping, Optional

from app.services.ipo_audit_pack.constants import MASK_PLACEHOLDER, SENSITIVE_FIELD_KEYS


def should_mask_sensitive(can_view_sensitive: bool) -> bool:
    """无敏感查看权限时需要脱敏。"""
    return not bool(can_view_sensitive)


def mask_value(value: Any) -> Any:
    """将非空值替换为占位符。"""
    if value is None or value == "":
        return value
    return MASK_PLACEHOLDER


def mask_record(
    record: Mapping[str, Any],
    *,
    can_view_sensitive: bool,
    extra_keys: Optional[Iterable[str]] = None,
) -> Dict[str, Any]:
    """复制记录并对敏感键脱敏。"""
    keys = set(SENSITIVE_FIELD_KEYS)
    if extra_keys:
        keys.update(extra_keys)
    out: Dict[str, Any] = dict(record)
    if not should_mask_sensitive(can_view_sensitive):
        return out
    for key in keys:
        if key in out:
            out[key] = mask_value(out[key])
    return out


def mask_records(
    records: Iterable[Mapping[str, Any]],
    *,
    can_view_sensitive: bool,
    extra_keys: Optional[Iterable[str]] = None,
) -> list:
    """批量脱敏。"""
    return [
        mask_record(r, can_view_sensitive=can_view_sensitive, extra_keys=extra_keys)
        for r in records
    ]


def apply_mask_inplace(
    target: MutableMapping[str, Any],
    *,
    can_view_sensitive: bool,
) -> None:
    """就地脱敏嵌套 evidence_items。"""
    if not should_mask_sensitive(can_view_sensitive):
        return
    items = target.get("evidence_items")
    if isinstance(items, list):
        target["evidence_items"] = mask_records(
            items, can_view_sensitive=can_view_sensitive
        )
