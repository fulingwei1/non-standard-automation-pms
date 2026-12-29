# -*- coding: utf-8 -*-
"""升级/校验脚本共用的引擎构造。"""

from __future__ import annotations

import os
from typing import Optional, Tuple

from sqlalchemy.engine import Engine


def resolve_database_url(database_url: Optional[str] = None) -> str:
    if database_url:
        return database_url
    env_url = os.getenv("DATABASE_URL")
    if env_url:
        return env_url
    from app.core.config import settings

    if settings.DATABASE_URL:
        return settings.DATABASE_URL
    sqlite_path = settings.SQLITE_DB_PATH
    if not str(sqlite_path).startswith((":memory:", "/")):
        from app.common.db_migration.dialect import project_root

        sqlite_path = str(project_root() / sqlite_path)
    return f"sqlite:///{sqlite_path}"


def get_upgrade_engine(database_url: Optional[str] = None) -> Tuple[Engine, str]:
    """返回 (engine, database_url)，并重置全局引擎以免污染运行中的应用。"""
    import app.models.base as base_module
    from app.models.base import get_engine, get_session_factory, reset_engine

    url = resolve_database_url(database_url)
    # 同步到环境变量，确保后续 get_db_session / Settings 指向同一库
    os.environ["DATABASE_URL"] = url
    if url.startswith("sqlite:///"):
        sqlite_path = url.replace("sqlite:///", "", 1)
        os.environ["SQLITE_DB_PATH"] = sqlite_path
    reset_engine()
    engine = get_engine(database_url=url)
    # get_session() 使用模块级 SessionLocal；reset 后必须重新绑定，否则仍连旧库
    base_module.SessionLocal = get_session_factory()
    return engine, url
