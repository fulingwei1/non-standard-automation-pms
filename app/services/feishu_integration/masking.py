# -*- coding: utf-8 -*-
"""飞书敏感字段脱敏。"""

from typing import Any, Dict, Optional
from urllib.parse import urlparse, urlunparse


def mask_secret(value: Optional[str]) -> str:
    """Secret / App Secret 脱敏：保留首尾各 4 位。"""
    if not value:
        return ""
    if len(value) <= 10:
        return "****"
    return f"{value[:4]}****{value[-4:]}"


def mask_webhook_url(url: Optional[str]) -> str:
    """Webhook URL 脱敏：保留 scheme/host，path 尾部掩码。"""
    if not url:
        return ""
    try:
        parsed = urlparse(url)
        path = parsed.path or ""
        if len(path) > 12:
            masked_path = f"{path[:6]}****{path[-4:]}"
        elif path:
            masked_path = "****"
        else:
            masked_path = ""
        return urlunparse(
            (parsed.scheme, parsed.netloc, masked_path, "", "", "")
        )
    except Exception:
        return mask_secret(url)


def scrub_payload_for_log(payload: Dict[str, Any]) -> Dict[str, Any]:
    """日志落库前去掉可能的敏感字段。"""
    sensitive_keys = {
        "secret",
        "app_secret",
        "webhook_secret",
        "Authorization",
        "authorization",
        "token",
        "access_token",
    }

    def _walk(obj: Any) -> Any:
        if isinstance(obj, dict):
            out = {}
            for k, v in obj.items():
                if k in sensitive_keys or "secret" in str(k).lower():
                    out[k] = mask_secret(str(v) if v is not None else "")
                else:
                    out[k] = _walk(v)
            return out
        if isinstance(obj, list):
            return [_walk(i) for i in obj]
        return obj

    return _walk(payload)
