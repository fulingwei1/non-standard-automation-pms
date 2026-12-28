# -*- coding: utf-8 -*-
"""测试数据库 / 全局状态隔离工具。

全量 pytest（含 pytest-xdist）下，同一 worker 进程共享 StaticPool 的
``:memory:`` SQLite。``db_session`` 仅回滚未提交变更无法挡住
TestClient / factory_boy / 中间件各自 ``commit()`` 造成的跨用例污染。

本模块提供：
- 进程内全局状态重置（权限缓存、租户上下文、编号预约等）
- 全表 truncate + ``sqlite_sequence`` 重置（保持重播种后主键稳定）
- 是否需要 baseline 重播种的判定（unit 空库 vs API 种子库）
"""

from __future__ import annotations

from typing import Any, Iterable, Optional, Set

from sqlalchemy import text
from sqlalchemy.engine import Engine

# 请求了这些 fixture 的用例一定碰过共享库，必须做表级隔离
_DB_RELATED_FIXTURES: Set[str] = {
    "db",
    "db_session",
    "client",
    "admin_token",
    "normal_user_token",
    "sales_user_token",
    "finance_user_token",
    "regular_user_token",
    "auth_headers",
    "pm_auth_headers",
    "admin_auth_headers",
    "engineer_user",
    "pm_user",
    "regular_user",
    "normal_user",
    "mock_user",
    "mock_project",
    "mock_task",
    "mock_important_task",
    "create_test_task",
    "test_employee",
    "test_user",
    "test_admin",
    "test_customer",
    "test_project",
    "test_project_with_customer",
    "test_machine",
    "test_supplier",
    "test_material",
    "test_materials",
    "test_purchase_order",
    "test_lead",
    "test_opportunity",
    "test_quote",
    "test_contract",
    "test_budget",
    "draft_budget",
    "submitted_budget",
    "approved_budget",
    "complete_project_setup",
    "test_sales_user",
    "test_finance_user",
    "test_pm_user",
}


def reset_test_globals() -> None:
    """清理会跨用例泄漏的进程内全局状态。"""
    # 权限 / 通用内存缓存（invalidate_all 的 perm:t* 模式匹配不到 perm:tsystem:）
    try:
        from app.services.cache_service import CacheService

        CacheService._shared_memory_cache.clear()
    except Exception:
        pass

    try:
        from app.services.permission_cache_service import get_permission_cache_service

        get_permission_cache_service().invalidate_all()
    except Exception:
        pass

    # 业务编号进程内预约
    try:
        from app.utils.business_code_generator import reset_business_code_reservations

        reset_business_code_reservations()
    except Exception:
        pass

    # 租户 / 审计 ContextVar（两套并存）
    try:
        from app.core.middleware.tenant_middleware import (
            set_current_tenant_id,
            set_current_user_is_superuser,
        )

        set_current_tenant_id(None)
        set_current_user_is_superuser(None)
    except Exception:
        pass

    try:
        from app.common.context import clear_audit_context, set_current_tenant_id as set_ctx_tenant

        clear_audit_context()
        set_ctx_tenant(None)
    except Exception:
        pass

    # JWT 内存黑名单
    try:
        from app.core import auth as auth_mod

        with auth_mod._token_blacklist_lock:
            auth_mod._token_blacklist.clear()
    except Exception:
        pass

    # conftest token 缓存（若被启用）
    try:
        from tests import conftest as root_conftest

        clearer = getattr(root_conftest, "_clear_token_cache", None)
        if callable(clearer):
            clearer()
    except Exception:
        pass


def truncate_all_tables(engine: Engine, table_names: Optional[Iterable[str]] = None) -> None:
    """删除共享测试库中的全部行，并重置自增序列。

    使用 ``PRAGMA foreign_keys=OFF`` 避免删表顺序问题；结束后恢复为 ON，
    避免污染 StaticPool 上后续连接的外键行为。
    """
    from app.models.base import Base

    names = list(table_names) if table_names is not None else list(Base.metadata.tables.keys())
    if not names:
        return

    with engine.begin() as conn:
        conn.execute(text("PRAGMA foreign_keys=OFF"))
        for name in reversed(names):
            conn.execute(text(f'DELETE FROM "{name}"'))
        try:
            conn.execute(text("DELETE FROM sqlite_sequence"))
        except Exception:
            # 非 SQLite 或尚无 sqlite_sequence
            pass
        conn.execute(text("PRAGMA foreign_keys=ON"))


def test_needs_db_isolation(request: Any) -> bool:
    """判断当前用例是否需要表级隔离（truncate）。"""
    names = set(getattr(request, "fixturenames", []) or [])
    if names & _DB_RELATED_FIXTURES:
        return True

    path = str(getattr(request, "fspath", "") or "").replace("\\", "/")
    # unit 且未声明 DB fixture：多为 MagicMock，只清全局状态即可
    if "/tests/unit/" in path:
        return False
    return True


def test_needs_baseline_seed(request: Any) -> bool:
    """API/集成等需要 admin/CUST-TEST 等种子；纯 unit DB 用例保持空库。"""
    path = str(getattr(request, "fspath", "") or "").replace("\\", "/")
    if "/tests/unit/" in path:
        names = set(getattr(request, "fixturenames", []) or [])
        login_related = {
            "client",
            "admin_token",
            "auth_headers",
            "pm_auth_headers",
            "admin_auth_headers",
            "normal_user_token",
            "sales_user_token",
            "finance_user_token",
            "regular_user_token",
        }
        return bool(names & login_related)
    return True
