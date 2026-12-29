# -*- coding: utf-8 -*-
"""成本归集主入口内控：研发/履约硬隔离（终验切分复用 project_final_acceptance_guard）。"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.project import Project
from app.schemas.rd_cost_isolation import CostPostingAttempt
from app.services.rd_cost_isolation import RdCostIsolationService


def assert_rd_cost_posting_allowed(
    db: Session,
    *,
    tenant_id: Optional[int],
    project_id: Optional[int] = None,
    project_code: Optional[str] = None,
    attempt_type: str = "EXPENSE",
    amount: Any = 0,
    attempted_account: str = "6604",
    attempt_at: Optional[datetime] = None,
    source_ref: Optional[str] = None,
    description: Optional[str] = None,
    spinoff_approval_id: Optional[int] = None,
    user_id: Optional[int] = None,
    raise_on_intercept: bool = True,
) -> dict:
    """研发与合同履约成本硬隔离。

    未配置项目分类时放行；命中定制化项目订单时点后的研发科目归集则拦截。
    """
    if tenant_id is None:
        return {"allowed": True, "message": "无租户上下文，跳过研发成本隔离"}

    code = (project_code or "").strip()
    if not code and project_id:
        project = db.query(Project).filter(Project.id == project_id).first()
        if project:
            code = (project.project_code or "").strip()
    if not code:
        return {"allowed": True, "message": "无项目编码，跳过研发成本隔离"}

    try:
        amount_dec = Decimal(str(amount or 0))
    except Exception:
        amount_dec = Decimal("0")

    svc = RdCostIsolationService(db, tenant_id=tenant_id, user_id=user_id)
    result = svc.check_and_intercept(
        CostPostingAttempt(
            project_code=code,
            attempt_type=attempt_type,
            amount=amount_dec,
            attempted_account=attempted_account or "6604",
            attempt_at=attempt_at,
            source_ref=source_ref,
            description=description,
            spinoff_approval_id=spinoff_approval_id,
        )
    )
    payload = result.model_dump() if hasattr(result, "model_dump") else dict(result)
    if raise_on_intercept and not payload.get("allowed", True):
        detail = {
            "message": payload.get("message")
            or "研发费用与合同履约成本隔离拦截：禁止将履约成本串入研发费用科目",
            "error_code": "RD_CONTRACT_ISOLATION",
            "forced_account": payload.get("forced_account"),
            "requires_spinoff_approval": payload.get(
                "requires_spinoff_approval", False
            ),
            "log_id": payload.get("log_id"),
        }
        from app.services.ipo_entry_gates.feishu_notify import raise_ipo_http_block

        raise_ipo_http_block(
            db,
            tenant_id,
            status_code=409,
            detail=detail,
            control_code="RD_CONTRACT_ISOLATION",
            module="rd_cost",
        )
    return payload
