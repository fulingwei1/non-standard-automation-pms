# -*- coding: utf-8 -*-
"""测试数据库 / 全局状态隔离工具。

全量 pytest（含 pytest-xdist）下，同一 worker 进程共享 StaticPool 的
``:memory:`` SQLite。``db_session`` 仅回滚未提交变更无法挡住
TestClient / factory_boy / 中间件各自 ``commit()`` 造成的跨用例污染。

策略：
- 进程内全局状态重置（权限缓存、租户上下文、编号预约等）
- API/集成：用 SQLite backup 从 session 级 baseline 快照恢复（避免每用例 bcrypt 重播种）
- unit 空库：先回放 baseline 重建可能被 DROP 的表，再全表 truncate
"""

from __future__ import annotations

import os
import sqlite3
import tempfile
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
    "mock_machine",
}

# session 级 baseline 快照路径（每 worker 一份）
_BASELINE_SNAPSHOT_PATH: Optional[str] = None


def get_baseline_snapshot_path() -> Optional[str]:
    return _BASELINE_SNAPSHOT_PATH


def reset_test_globals() -> None:
    """清理会跨用例泄漏的进程内全局状态。"""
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

    try:
        from app.utils.business_code_generator import reset_business_code_reservations

        reset_business_code_reservations()
    except Exception:
        pass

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

    try:
        from app.core import auth as auth_mod

        with auth_mod._token_blacklist_lock:
            auth_mod._token_blacklist.clear()
    except Exception:
        pass

    try:
        from tests import conftest as root_conftest

        clearer = getattr(root_conftest, "_clear_token_cache", None)
        if callable(clearer):
            clearer()
    except Exception:
        pass


def release_db_connections() -> None:
    """回滚未结束的事务，让 StaticPool 连接回到池中，供 SQLite backup 使用。

    不能 close_all_sessions()：部分模块级 fixture 会一直持有 Session 和 ORM 对象，
    关闭后后续用例会 DetachedInstanceError。
    """
    try:
        from sqlalchemy.orm.session import _sessions
    except Exception:
        return

    for sess in list(_sessions.values()):
        try:
            if sess.in_transaction():
                sess.rollback()
        except Exception:
            pass


def _dbapi_connection(engine: Engine):
    """取得底层 DBAPI connection（兼容 SQLAlchemy 1.4/2.x）。"""
    release_db_connections()
    sa_conn = engine.raw_connection()
    dbapi = getattr(sa_conn, "driver_connection", None) or getattr(sa_conn, "connection", sa_conn)
    return sa_conn, dbapi


def backup_engine_to_file(engine: Engine, path: str) -> None:
    """把当前共享库备份到指定 SQLite 文件。"""
    sa_conn, dbapi = _dbapi_connection(engine)
    try:
        dest = sqlite3.connect(path)
        try:
            dbapi.backup(dest)
            dest.commit()
        finally:
            dest.close()
    finally:
        sa_conn.close()


def save_baseline_snapshot(engine: Engine) -> str:
    """把当前引擎内容备份为 baseline 文件，供后续用例快速恢复。"""
    global _BASELINE_SNAPSHOT_PATH

    worker = os.environ.get("PYTEST_XDIST_WORKER", "main")
    fd, path = tempfile.mkstemp(prefix=f"pytest-baseline-{worker}-", suffix=".db")
    os.close(fd)
    backup_engine_to_file(engine, path)

    if _BASELINE_SNAPSHOT_PATH and os.path.exists(_BASELINE_SNAPSHOT_PATH):
        try:
            os.unlink(_BASELINE_SNAPSHOT_PATH)
        except OSError:
            pass
    _BASELINE_SNAPSHOT_PATH = path
    return path


def restore_baseline_snapshot(engine: Engine, snapshot_path: Optional[str] = None) -> None:
    """用 baseline 快照覆盖当前共享库（比 truncate+ORM 重播种快一个数量级）。"""
    path = snapshot_path or _BASELINE_SNAPSHOT_PATH
    if not path or not os.path.exists(path):
        raise FileNotFoundError("baseline snapshot missing; call save_baseline_snapshot first")

    sa_conn, dbapi = _dbapi_connection(engine)
    try:
        src = sqlite3.connect(path)
        try:
            src.backup(dbapi)
        finally:
            src.close()
    finally:
        sa_conn.close()


def save_module_snapshot(engine: Engine, module_key: str) -> str:
    """保存模块级 fixture 就绪后的库状态，供同模块后续用例回放。"""
    worker = os.environ.get("PYTEST_XDIST_WORKER", "main")
    safe_key = "".join(ch if ch.isalnum() else "_" for ch in module_key)[-80:]
    fd, path = tempfile.mkstemp(
        prefix=f"pytest-module-{worker}-{safe_key}-", suffix=".db"
    )
    os.close(fd)
    backup_engine_to_file(engine, path)
    return path


def truncate_all_tables(engine: Engine, table_names: Optional[Iterable[str]] = None) -> None:
    """删除共享测试库中的全部行，并重置自增序列（用于需要空库的 unit 用例）。

    只清理引擎中真实存在的表：Base.metadata 可能含未落库的遗留/别名表
    （例如 suppliers），对其 DELETE 会在 setup 阶段炸出大量 ERROR。
    """
    from sqlalchemy import inspect as sa_inspect

    from app.models.base import Base

    existing = set(sa_inspect(engine).get_table_names())
    names = list(table_names) if table_names is not None else list(Base.metadata.tables.keys())
    names = [n for n in names if n in existing]
    if not names:
        return

    with engine.begin() as conn:
        conn.execute(text("PRAGMA foreign_keys=OFF"))
        for name in reversed(names):
            conn.execute(text(f'DELETE FROM "{name}"'))
        if "sqlite_sequence" in existing:
            try:
                conn.execute(text("DELETE FROM sqlite_sequence"))
            except Exception:
                pass
        conn.execute(text("PRAGMA foreign_keys=ON"))


def test_needs_db_isolation(request: Any) -> bool:
    """判断当前用例是否需要表级隔离。"""
    names = set(getattr(request, "fixturenames", []) or [])
    if names & _DB_RELATED_FIXTURES:
        return True

    path = str(getattr(request, "fspath", "") or "").replace("\\", "/")
    if "/tests/unit/" in path:
        return False
    return True


def test_needs_baseline_seed(request: Any) -> bool:
    """API/集成等需要 baseline 种子；纯 unit DB 用例保持空库。"""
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


def module_needs_db_isolation(request: Any) -> bool:
    """模块内任一用例需要表级隔离时，整模块都做隔离。"""
    module = getattr(request, "module", None)
    session = getattr(request, "session", None)
    items = getattr(session, "items", None) if session is not None else None
    if module is None or not items:
        return test_needs_db_isolation(request)
    for item in items:
        if getattr(item, "module", None) is module and test_needs_db_isolation(item):
            return True
    return False


# 这些模块会主动把全局引擎切到临时库；恢复动作必须避开它们自己的执行窗口。
_ENGINE_HIJACK_MODULES = frozenset(
    {
        "tests.integration.test_ops_backup_and_security",
        "tests.integration.test_db_zero_to_ready",
    }
)


def shared_pytest_database_active() -> bool:
    """当前进程是否仍指向 pytest 共享内存库。"""
    database_url = os.environ.get("DATABASE_URL") or ""
    sqlite_path = os.environ.get("SQLITE_DB_PATH") or ":memory:"
    if database_url and ":memory:" not in database_url:
        return False
    if sqlite_path not in {":memory:", ""} and not str(sqlite_path).startswith(":memory:"):
        return False
    try:
        from app.models.base import get_engine

        url = str(get_engine().url)
    except Exception:
        return False
    return ":memory:" in url or url in {"sqlite://", "sqlite:///"}


def rebind_imported_session_factories() -> None:
    """``reset_engine()`` 只清空 ``app.models.base.SessionLocal``。

    其它模块若在导入时执行了 ``from app.models.base import SessionLocal``，
    仍握着已 dispose 的旧工厂。内存库被 dispose 后，旧工厂会连到空库，
    启动初始化就会报 ``no such table: stage_templates``。
    """
    import sys

    from sqlalchemy.orm import sessionmaker

    from app.models.base import get_session_factory

    factory = get_session_factory()
    for module in list(sys.modules.values()):
        if module is None or not hasattr(module, "SessionLocal"):
            continue
        current = getattr(module, "SessionLocal")
        if current is None or isinstance(current, sessionmaker):
            setattr(module, "SessionLocal", factory)


def restore_shared_pytest_database() -> None:
    """把升级脚本改写过的全局引擎恢复到 pytest 共享内存库。

    ``get_upgrade_engine`` 会 ``reset_engine()`` 并改写 DATABASE_URL。
    pytest-xdist 同一 worker 上后续用例若继续连到临时库，外键检查会打开，
    依赖空库的 unit 用例就会大面积 FOREIGN KEY 失败。超时中断时 fixture
    teardown 可能来不及执行，因此恢复必须把 stage_templates 等启动依赖表建全。
    """
    os.environ.pop("DATABASE_URL", None)
    os.environ["SQLITE_DB_PATH"] = ":memory:"

    import app.models  # noqa: F401  # 确保 create_all 覆盖全部模型表
    import app.models.base as base_module
    import app.models.stage_template  # noqa: F401
    from app.models.base import get_engine, get_session, get_session_factory, init_db, reset_engine

    reset_engine()
    init_db(drop_all=True)
    db = get_session()
    try:
        from tests.conftest import _seed_baseline

        _seed_baseline(db)
    finally:
        db.close()

    rebind_imported_session_factories()
    from app.utils.init_data import init_all_data

    init_all_data()
    engine = get_engine()
    save_baseline_snapshot(engine)
    base_module.SessionLocal = get_session_factory()
    base_module._SessionLocal = base_module.SessionLocal
    rebind_imported_session_factories()


def ensure_shared_pytest_database(request: Any = None) -> None:
    """后续模块若发现引擎已被升级脚本劫持，立即恢复共享内存库。"""
    module_name = ""
    if request is not None:
        module_name = getattr(getattr(request, "module", None), "__name__", "") or ""
    if module_name in _ENGINE_HIJACK_MODULES:
        return
    if not shared_pytest_database_active():
        restore_shared_pytest_database()


def module_needs_baseline_seed(request: Any) -> bool:
    """模块内任一用例需要 baseline 种子时，整模块按种子库恢复。"""
    module = getattr(request, "module", None)
    session = getattr(request, "session", None)
    items = getattr(session, "items", None) if session is not None else None
    if module is None or not items:
        return test_needs_baseline_seed(request)
    for item in items:
        if getattr(item, "module", None) is module and test_needs_baseline_seed(item):
            return True
    return False
