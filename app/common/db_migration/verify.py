# -*- coding: utf-8 -*-
"""模型 metadata 与实际数据库结构一致性校验。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set

from sqlalchemy import inspect
from sqlalchemy.engine import Engine


@dataclass
class SchemaVerifyReport:
    model_table_count: int = 0
    db_table_count: int = 0
    missing_tables: List[str] = field(default_factory=list)
    extra_tables: List[str] = field(default_factory=list)
    missing_columns: Dict[str, List[str]] = field(default_factory=dict)
    ok: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "ok": self.ok,
            "model_table_count": self.model_table_count,
            "db_table_count": self.db_table_count,
            "missing_tables": self.missing_tables,
            "extra_tables": self.extra_tables,
            "missing_columns": self.missing_columns,
            "missing_table_count": len(self.missing_tables),
            "missing_column_table_count": len(self.missing_columns),
        }


# 系统/历史表，不要求出现在 ORM metadata 中
DEFAULT_IGNORE_EXTRA_TABLES = frozenset(
    {
        "schema_migrations",
        "alembic_version",
        "sqlite_sequence",
    }
)


def verify_schema(
    engine: Engine,
    *,
    ignore_extra_tables: Optional[Set[str]] = None,
    check_extra: bool = False,
) -> SchemaVerifyReport:
    """
    比对 Base.metadata.tables 与实际库表/关键列。

    - 缺表 / 缺列 → ok=False
    - 多余表默认仅统计，check_extra=True 时计入失败
    """
    import app.models  # noqa: F401
    from app.models.base import Base

    ignore_extra = set(DEFAULT_IGNORE_EXTRA_TABLES)
    if ignore_extra_tables:
        ignore_extra |= set(ignore_extra_tables)

    inspector = inspect(engine)
    db_tables = set(inspector.get_table_names())
    model_tables = set(Base.metadata.tables.keys())

    report = SchemaVerifyReport(
        model_table_count=len(model_tables),
        db_table_count=len(db_tables),
        missing_tables=sorted(model_tables - db_tables),
        extra_tables=sorted(t for t in (db_tables - model_tables) if t not in ignore_extra),
    )

    try:
        reflected = inspector.get_multi_columns()
    except Exception:
        reflected = {}
    for table_name in sorted(model_tables & db_tables):
        model_cols = {c.name for c in Base.metadata.tables[table_name].columns}
        cols = reflected.get((None, table_name))
        if cols is None:
            cols = inspector.get_columns(table_name)
        db_cols = {c["name"] for c in cols}
        missing = sorted(model_cols - db_cols)
        if missing:
            report.missing_columns[table_name] = missing

    report.ok = not report.missing_tables and not report.missing_columns
    if check_extra and report.extra_tables:
        report.ok = False
    return report
