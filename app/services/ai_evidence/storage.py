# -*- coding: utf-8 -*-
"""AI 证据原件存储与哈希。"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Optional, Tuple

from fastapi import HTTPException, status

from app.core.config import settings
from app.models.user import User


def require_tenant_id(user: User) -> int:
    tid = getattr(user, "tenant_id", None)
    if tid is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="当前账号缺少租户上下文，无法操作 AI 证据数据",
        )
    return int(tid)


def compute_sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def evidence_storage_dir(tenant_id: int) -> Path:
    base = Path(getattr(settings, "UPLOAD_DIR", "uploads"))
    path = base / "ai_evidence" / str(tenant_id)
    path.mkdir(parents=True, exist_ok=True)
    return path


def store_file(
    tenant_id: int,
    file_bytes: bytes,
    original_filename: str,
    sha256: Optional[str] = None,
) -> Tuple[str, int, str]:
    """落盘原件，返回 (sha256, size, relative_or_absolute_path)。"""
    digest = sha256 or compute_sha256(file_bytes)
    safe_name = Path(original_filename or "evidence.bin").name
    dest = evidence_storage_dir(tenant_id) / f"{digest[:16]}_{safe_name}"
    if not dest.exists():
        dest.write_bytes(file_bytes)
    # 存相对路径便于迁移
    try:
        rel = str(dest.relative_to(Path(getattr(settings, "UPLOAD_DIR", "uploads"))))
        storage_path = rel
    except ValueError:
        storage_path = str(dest)
    return digest, len(file_bytes), storage_path


def resolve_storage_path(storage_path: str) -> Path:
    p = Path(storage_path)
    if p.is_absolute() and p.exists():
        return p
    base = Path(getattr(settings, "UPLOAD_DIR", "uploads"))
    full = base / storage_path
    return full


def dumps_json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, default=str)


def loads_json(text: Optional[str], default: Any = None) -> Any:
    if not text:
        return default
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return default


def guess_mime(filename: str) -> str:
    name = (filename or "").lower()
    if name.endswith(".pdf"):
        return "application/pdf"
    if name.endswith(".png"):
        return "image/png"
    if name.endswith(".jpg") or name.endswith(".jpeg"):
        return "image/jpeg"
    if name.endswith(".webp"):
        return "image/webp"
    if name.endswith(".txt"):
        return "text/plain"
    return "application/octet-stream"
