# -*- coding: utf-8 -*-
"""幂等、按序执行的一键数据库升级。"""

from __future__ import annotations

import hashlib
import re
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

from app.common.db_migration.dialect import (
    detect_dialect,
    is_ignorable_error,
    is_transaction_control,
    list_migration_files,
    split_sql_statements,
)


logger = logging.getLogger(__name__)

SCHEMA_MIGRATIONS_DDL = {
    "sqlite": """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename VARCHAR(255) NOT NULL UNIQUE,
            checksum VARCHAR(64) NOT NULL,
            dialect VARCHAR(20) NOT NULL,
            applied_at DATETIME NOT NULL,
            status VARCHAR(20) NOT NULL DEFAULT 'applied',
            detail TEXT
        )
    """,
    "mysql": """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            id INT AUTO_INCREMENT PRIMARY KEY,
            filename VARCHAR(255) NOT NULL UNIQUE,
            checksum VARCHAR(64) NOT NULL,
            dialect VARCHAR(20) NOT NULL,
            applied_at DATETIME NOT NULL,
            status VARCHAR(20) NOT NULL DEFAULT 'applied',
            detail TEXT
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    "postgresql": """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            id SERIAL PRIMARY KEY,
            filename VARCHAR(255) NOT NULL UNIQUE,
            checksum VARCHAR(64) NOT NULL,
            dialect VARCHAR(20) NOT NULL,
            applied_at TIMESTAMP NOT NULL,
            status VARCHAR(20) NOT NULL DEFAULT 'applied',
            detail TEXT
        )
    """,
}


@dataclass
class UpgradeReport:
    dialect: str
    created_tables: int = 0
    model_table_count: int = 0
    applied: List[str] = field(default_factory=list)
    skipped_existing: List[str] = field(default_factory=list)
    skipped_statements: int = 0
    warnings: List[Dict[str, str]] = field(default_factory=list)
    failed: List[Dict[str, str]] = field(default_factory=list)
    dry_run: bool = False
    strict: bool = False

    def to_dict(self) -> Dict[str, Any]:
        # 默认：create_all 成功即 OK；SQL 遗留脚本告警不阻断。
        # --strict 时，SQL 硬错误计入失败。
        ok = not self.failed if self.strict else True
        return {
            "dialect": self.dialect,
            "created_tables": self.created_tables,
            "model_table_count": self.model_table_count,
            "applied_count": len(self.applied),
            "applied": self.applied,
            "skipped_existing_count": len(self.skipped_existing),
            "skipped_existing": self.skipped_existing,
            "skipped_statements": self.skipped_statements,
            "warnings": self.warnings,
            "failed": self.failed,
            "dry_run": self.dry_run,
            "strict": self.strict,
            "ok": ok,
        }


def _file_checksum(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _ensure_history_table(engine: Engine, dialect: str) -> None:
    ddl = SCHEMA_MIGRATIONS_DDL[dialect]
    with engine.begin() as conn:
        conn.execute(text(ddl))


def _applied_filenames(engine: Engine) -> Dict[str, str]:
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT filename, checksum FROM schema_migrations WHERE status = 'applied'")
        ).fetchall()
    return {row[0]: row[1] for row in rows}


def _record_applied(
    engine: Engine,
    *,
    filename: str,
    checksum: str,
    dialect: str,
    detail: str = "",
) -> None:
    now = datetime.now(timezone.utc).replace(tzinfo=None).isoformat(sep=" ", timespec="seconds")
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO schema_migrations
                    (filename, checksum, dialect, applied_at, status, detail)
                VALUES
                    (:filename, :checksum, :dialect, :applied_at, 'applied', :detail)
                """
            ),
            {
                "filename": filename,
                "checksum": checksum,
                "dialect": dialect,
                "applied_at": now,
                "detail": detail[:2000] if detail else None,
            },
        )


def _create_missing_tables(engine: Engine) -> tuple[int, int]:
    """用 ORM metadata 创建缺失表，返回 (新建数, 模型表总数)。"""
    import app.models  # noqa: F401
    from app.models.base import Base

    before = set(inspect(engine).get_table_names())
    Base.metadata.create_all(bind=engine, checkfirst=True)
    after = set(inspect(engine).get_table_names())
    model_count = len(Base.metadata.tables)
    return len(after - before), model_count


def _execute_sql_file(engine: Engine, path: Path, dialect: str) -> tuple[int, int, List[str]]:
    """
    执行单个 SQL 文件（逐条、幂等容错）。

    返回: (成功语句数, 忽略语句数, 硬错误列表)
    """
    del dialect  # 方言差异已由调用方筛选文件；执行层统一逐条处理
    script = path.read_text(encoding="utf-8")
    applied = 0
    skipped = 0
    hard_errors: List[str] = []

    with engine.begin() as conn:
        for statement in split_sql_statements(script):
            if is_transaction_control(statement):
                skipped += 1
                continue
            try:
                with conn.begin_nested():
                    # dollar-quote（DO $$...$$）需走 text()；其余用驱动原生执行，
                    # 避免 JSON 字面量中的 :24 被 SQLAlchemy 当成绑定参数。
                    # LIKE '%x%' 中的 % 在 psycopg2 下会被当成格式化占位符，需转义为 %%。
                    if re.search(r"\$[A-Za-z_][A-Za-z0-9_]*\$|\$\$", statement):
                        conn.execute(text(statement))
                    elif "%" in statement:
                        conn.exec_driver_sql(statement.replace("%", "%%"))
                    else:
                        conn.exec_driver_sql(statement)
                applied += 1
            except Exception as exc:  # noqa: BLE001 - 迁移需按语句容错
                msg = str(exc)
                if is_ignorable_error(msg):
                    skipped += 1
                    continue
                # 嵌套事务/驱动差异：视为可忽略的幂等冲突
                if "transaction within a transaction" in msg.lower():
                    skipped += 1
                    continue
                hard_errors.append(f"{path.name}: {msg[:300]}")
                continue

    return applied, skipped, hard_errors


def run_upgrade(
    engine: Engine,
    *,
    database_url: Optional[str] = None,
    include_seeds: bool = False,
    allow_destructive: bool = False,
    dry_run: bool = False,
    stop_on_error: bool = False,
    strict: bool = False,
) -> UpgradeReport:
    """
    一键升级：
    1) create_all 补齐模型表（权威结构）
    2) 确保 schema_migrations 历史表
    3) 按序执行未应用的方言 SQL 迁移（幂等、尽力而为）

    默认不因遗留 SQL 脚本硬错误中止（create_all 已保证模型表存在）；
    用 verify_db_schema 做缺表/缺列硬门禁。strict=True 时 SQL 硬错误视为失败。
    """
    dialect = detect_dialect(database_url or str(engine.url))
    report = UpgradeReport(dialect=dialect, dry_run=dry_run, strict=strict)

    if not dry_run:
        created, model_count = _create_missing_tables(engine)
        report.created_tables = created
        report.model_table_count = model_count
        _ensure_history_table(engine, dialect)
    else:
        import app.models  # noqa: F401
        from app.models.base import Base

        report.model_table_count = len(Base.metadata.tables)

    applied_map = {} if dry_run else _applied_filenames(engine)
    files = list_migration_files(
        dialect,
        include_seeds=include_seeds,
        allow_destructive=allow_destructive,
    )

    for path in files:
        checksum = _file_checksum(path)
        if path.name in applied_map:
            report.skipped_existing.append(path.name)
            continue
        if dry_run:
            report.applied.append(path.name)
            continue

        logger.info("应用迁移: %s", path.name)
        ok_count, skip_count, hard_errors = _execute_sql_file(engine, path, dialect)
        report.skipped_statements += skip_count
        detail = f"statements={ok_count}, skipped={skip_count}"
        if hard_errors:
            warning = {"file": path.name, "error": hard_errors[0]}
            report.warnings.append(warning)
            if strict:
                report.failed.append(warning)
                if stop_on_error:
                    break
                continue
            detail += f"; warnings={len(hard_errors)}"
        _record_applied(
            engine,
            filename=path.name,
            checksum=checksum,
            dialect=dialect,
            detail=detail,
        )
        report.applied.append(path.name)

    # 遗留 SQL 可能误删/重命名表：收尾再 create_all 一次，保证模型表齐全
    if not dry_run:
        healed, model_count = _create_missing_tables(engine)
        report.created_tables += healed
        report.model_table_count = model_count
        if healed:
            logger.info("收尾补齐缺失模型表: %s", healed)

    return report
