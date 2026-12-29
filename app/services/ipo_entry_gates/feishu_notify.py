# -*- coding: utf-8 -*-
"""IPO 内控拦截 → 飞书提醒（失败静默，不改变拦截行为）。"""

from __future__ import annotations

import logging
from typing import Any, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


def emit_ipo_block_feishu(
    db: Optional[Session],
    tenant_id: Optional[int],
    *,
    control_code: str,
    module: str,
    message: str,
    actor: Optional[str] = None,
) -> None:
    """在抛出内控拦截前调用；飞书未启用时静默跳过。"""
    if db is None:
        return
    try:
        from app.services.feishu_integration.hooks import notify_ipo_control

        notify_ipo_control(
            db,
            tenant_id,
            control_code=control_code,
            module=module,
            message=message,
            actor=actor,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("IPO飞书提醒跳过: %s", exc)


def raise_ipo_http_block(
    db: Optional[Session],
    tenant_id: Optional[int],
    *,
    status_code: int,
    detail: Any,
    control_code: str,
    module: str,
) -> None:
    """发送飞书提醒后抛出与原逻辑一致的 HTTPException。"""
    if isinstance(detail, dict):
        message = str(detail.get("message") or detail.get("detail") or detail)
    else:
        message = str(detail)
    emit_ipo_block_feishu(
        db,
        tenant_id,
        control_code=control_code,
        module=module,
        message=message,
    )
    raise HTTPException(status_code=status_code, detail=detail)
