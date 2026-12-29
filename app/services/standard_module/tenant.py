# -*- coding: utf-8 -*-
"""租户隔离辅助：所有标准模块读写必须带 tenant_id。"""

from typing import Any, Dict, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy.orm import Session


def require_tenant_id(user: Any) -> int:
    """从当前用户取非空 tenant_id；缺失则拒绝。"""
    tenant_id = getattr(user, "tenant_id", None)
    if tenant_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="当前用户缺少租户信息，无法访问标准模块库",
        )
    return int(tenant_id)


def assert_same_tenant(row_tenant_id: Optional[int], tenant_id: int, detail: str = "跨租户访问被拒绝") -> None:
    if row_tenant_id is None or int(row_tenant_id) != int(tenant_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


def tenant_filter_sql(alias: str = "") -> Tuple[str, Dict[str, Any]]:
    """生成 `tenant_id = :tenant_id` 片段（供 raw SQL 使用）。"""
    col = f"{alias}.tenant_id" if alias else "tenant_id"
    return f"{col} = :tenant_id", {}


def ensure_module_tenant(db: Session, module_id: int, tenant_id: int):
    """按 id + tenant_id 取模块；不存在或跨租户返回 404/403。"""
    from app.models.standard_module import AiStandardModule

    mod = (
        db.query(AiStandardModule)
        .filter(AiStandardModule.id == module_id)
        .first()
    )
    if not mod:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="标准模块不存在")
    assert_same_tenant(mod.tenant_id, tenant_id)
    return mod
