# -*- coding: utf-8 -*-
"""跨服务 raw-SQL 检索标准模块时的租户过滤约定。"""

from typing import Any, Dict, Optional

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session


def resolve_tenant_id(user: Any = None, tenant_id: Optional[int] = None) -> int:
    if tenant_id is not None:
        return int(tenant_id)
    if user is not None and getattr(user, "tenant_id", None) is not None:
        return int(user.tenant_id)
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="缺少 tenant_id，拒绝跨租户检索标准模块",
    )


def fetch_modules_for_tenant(
    db: Session,
    tenant_id: int,
    *,
    keyword: Optional[str] = None,
    limit: int = 30,
    columns: str = "id, module_name, category, description, typical_components, ref_cost, source_count",
) -> list:
    """所有直接查询 ai_standard_modules 的 AI/检索路径必须走此函数或等价 tenant 过滤。"""
    sql = f"""
        SELECT {columns}
        FROM ai_standard_modules
        WHERE tenant_id = :tenant_id
    """
    params: Dict[str, Any] = {"tenant_id": tenant_id, "limit": limit}
    if keyword:
        sql += " AND (module_name LIKE :kw OR description LIKE :kw OR category LIKE :kw)"
        params["kw"] = f"%{keyword}%"
    sql += " ORDER BY source_count DESC, id DESC LIMIT :limit"
    try:
        return list(db.execute(text(sql), params).all())
    except Exception as exc:  # noqa: BLE001
        # 表不存在或尚未迁移 tenant_id 时，拒绝静默跨租户回退
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"标准模块库不可用或缺少租户隔离字段: {exc}",
        ) from exc
