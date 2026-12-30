# -*- coding: utf-8 -*-
"""可复用敏感字段脱敏器（手机号/身份证/银行卡/姓名/薪酬）。"""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, Mapping, MutableMapping, Optional

PHONE_RE = re.compile(r"(?<!\d)(1[3-9]\d{9})(?!\d)")
ID_CARD_RE = re.compile(r"(?<!\d)(\d{15}|\d{17}[\dXx])(?!\d)")
BANK_CARD_RE = re.compile(r"(?<!\d)(\d{16,19})(?!\d)")

SENSITIVE_NAME_KEYS = {
    "name",
    "visitor_name",
    "real_name",
    "employee_name",
    "contact_name",
    "person_name",
    "full_name",
}
SENSITIVE_PHONE_KEYS = {"phone", "mobile", "mobile_phone", "contact_phone", "tel"}
SENSITIVE_ID_KEYS = {"id_card", "id_no", "national_id", "identity_no", "id_number"}
SENSITIVE_BANK_KEYS = {"bank_card", "bank_account", "card_no", "account_no"}
SENSITIVE_SALARY_KEYS = {
    "salary",
    "payroll",
    "compensation",
    "wage",
    "bonus_amount",
    "pay_amount",
}


def mask_phone(value: str, level: str = "STANDARD") -> str:
    text = str(value or "")
    if not text:
        return text
    if level == "NONE":
        return text
    if level == "STRICT":
        return "***********"
    if len(text) >= 7:
        return f"{text[:3]}****{text[-4:]}"
    return "****"


def mask_id_card(value: str, level: str = "STANDARD") -> str:
    text = str(value or "")
    if not text:
        return text
    if level == "NONE":
        return text
    if level == "STRICT":
        return "*" * len(text)
    if len(text) >= 8:
        return f"{text[:4]}**********{text[-4:]}"
    return "****"


def mask_bank_card(value: str, level: str = "STANDARD") -> str:
    text = str(value or "")
    if not text:
        return text
    if level == "NONE":
        return text
    if level == "STRICT":
        return "*" * len(text)
    if len(text) >= 8:
        return f"{text[:4]}****{text[-4:]}"
    return "****"


def mask_person_name(value: str, level: str = "STANDARD") -> str:
    text = str(value or "").strip()
    if not text:
        return text
    if level == "NONE":
        return text
    if level == "STRICT":
        return "*"
    if len(text) == 1:
        return "*"
    return f"{text[0]}{'*' * (len(text) - 1)}"


def mask_salary(value: Any, level: str = "STANDARD") -> Any:
    if value is None or value == "":
        return value
    if level == "NONE":
        return value
    if level == "STRICT":
        return "***"
    return "***,**"


def _mask_inline_text(text: str, level: str) -> str:
    if level == "NONE" or not text:
        return text

    def _phone(m: re.Match) -> str:
        return mask_phone(m.group(1), level)

    def _id(m: re.Match) -> str:
        return mask_id_card(m.group(1), level)

    def _bank(m: re.Match) -> str:
        return mask_bank_card(m.group(1), level)

    out = PHONE_RE.sub(_phone, text)
    out = ID_CARD_RE.sub(_id, out)
    out = BANK_CARD_RE.sub(_bank, out)
    return out


def mask_value_by_key(key: str, value: Any, level: str = "STANDARD") -> Any:
    """按字段名选择脱敏策略。"""
    if level == "NONE" or value is None:
        return value
    lower = (key or "").lower()
    if lower in SENSITIVE_NAME_KEYS or lower.endswith("_name") and "org" not in lower:
        if isinstance(value, str):
            return mask_person_name(value, level)
    if lower in SENSITIVE_PHONE_KEYS or "phone" in lower or "mobile" in lower:
        return mask_phone(str(value), level)
    if lower in SENSITIVE_ID_KEYS or "id_card" in lower:
        return mask_id_card(str(value), level)
    if lower in SENSITIVE_BANK_KEYS or "bank" in lower and "name" not in lower:
        return mask_bank_card(str(value), level)
    if lower in SENSITIVE_SALARY_KEYS or "salary" in lower or "payroll" in lower:
        return mask_salary(value, level)
    if isinstance(value, str):
        return _mask_inline_text(value, level)
    return value


def mask_record(
    record: Mapping[str, Any],
    *,
    level: str = "STANDARD",
    extra_keys: Optional[Iterable[str]] = None,
) -> Dict[str, Any]:
    """复制记录并按脱敏级别遮蔽敏感字段。"""
    out: Dict[str, Any] = dict(record)
    if level == "NONE":
        return out
    keys = set(out.keys())
    if extra_keys:
        keys.update(extra_keys)
    for key in keys:
        if key in out:
            out[key] = mask_value_by_key(key, out[key], level)
    return out


def mask_records(
    records: Iterable[Mapping[str, Any]],
    *,
    level: str = "STANDARD",
    extra_keys: Optional[Iterable[str]] = None,
) -> list:
    return [mask_record(r, level=level, extra_keys=extra_keys) for r in records]


def mask_mapping_inplace(
    target: MutableMapping[str, Any],
    *,
    level: str = "STANDARD",
) -> None:
    if level == "NONE":
        return
    for key in list(target.keys()):
        value = target[key]
        if isinstance(value, dict):
            mask_mapping_inplace(value, level=level)
        elif isinstance(value, list):
            target[key] = [
                mask_record(item, level=level) if isinstance(item, dict) else item
                for item in value
            ]
        else:
            target[key] = mask_value_by_key(key, value, level)
