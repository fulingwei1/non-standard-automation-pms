# -*- coding: utf-8 -*-
"""统一数据库迁移升级、结构校验与生产基线初始化。"""

from app.common.db_migration.baseline import run_production_baseline
from app.common.db_migration.dialect import detect_dialect, list_migration_files
from app.common.db_migration.upgrade import run_upgrade
from app.common.db_migration.verify import verify_schema

__all__ = [
    "detect_dialect",
    "list_migration_files",
    "run_upgrade",
    "verify_schema",
    "run_production_baseline",
]
