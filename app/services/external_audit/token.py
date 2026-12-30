# -*- coding: utf-8 -*-
"""外部审计令牌生成与哈希（不明文持久化）。"""

from __future__ import annotations

import hashlib
import secrets

from app.services.external_audit.constants import TOKEN_PREFIX


def generate_raw_token() -> str:
    """生成一次性明文令牌（仅创建时返回一次）。"""
    return f"{TOKEN_PREFIX}{secrets.token_urlsafe(32)}"


def hash_token(raw_token: str) -> str:
    """对明文令牌做 SHA-256。"""
    normalized = (raw_token or "").strip()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def token_prefix(raw_token: str, length: int = 10) -> str:
    """截取令牌前缀用于展示识别。"""
    text = (raw_token or "").strip()
    return text[:length] if text else ""
