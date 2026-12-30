# -*- coding: utf-8 -*-
"""方言识别与迁移脚本枚举。"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable, List, Optional
from urllib.parse import urlparse

PROJECT_ROOT = Path(__file__).resolve().parents[3]
MIGRATIONS_DIR = PROJECT_ROOT / "migrations"

# 可忽略的结构冲突（重复执行时）
IGNORABLE_ERROR_SNIPPETS = (
    "already exists",
    "duplicate column",
    "duplicate key",
    "duplicate column name",
    "no such table",
    "no such column",
    "has no column named",
    "does not exist",
    "unknown column",
    "can't drop",
    "cannot drop",
    "check that column/key exists",
    "unique constraint failed",
    "constraint failed",
    "cannot add a not null column",
    "duplicate entry",
)


def project_root() -> Path:
    return PROJECT_ROOT


def migrations_dir() -> Path:
    return MIGRATIONS_DIR


def detect_dialect(database_url: Optional[str] = None) -> str:
    """从 DATABASE_URL 识别方言：sqlite / mysql / postgresql。"""
    if not database_url:
        from app.core.config import settings

        database_url = settings.DATABASE_URL or f"sqlite:///{settings.SQLITE_DB_PATH}"

    scheme = (urlparse(database_url).scheme or "").lower()
    if scheme.startswith("sqlite"):
        return "sqlite"
    if scheme.startswith("mysql") or scheme.startswith("mariadb"):
        return "mysql"
    if scheme.startswith("postgres"):
        return "postgresql"
    raise ValueError(f"不支持的数据库方言: {scheme or database_url}")


def _matches_dialect(filename: str, dialect: str) -> bool:
    name = filename.lower()
    if dialect == "sqlite":
        return "sqlite" in name
    if dialect == "mysql":
        return "mysql" in name
    if dialect == "postgresql":
        return "postgres" in name
    return False


def _is_seed_file(filename: str) -> bool:
    return bool(re.search(r"(^|[_-])seed([_-]|$)", filename.lower()))


def _is_destructive_file(filename: str) -> bool:
    lower = filename.lower()
    return "drop" in lower or "cleanup" in lower or "retire" in lower


def list_migration_files(
    dialect: str,
    *,
    include_seeds: bool = False,
    allow_destructive: bool = False,
    include_unlabeled: bool = False,
) -> List[Path]:
    """
    按文件名排序返回待执行的 SQL 迁移脚本。

    - 默认仅方言匹配文件（*_sqlite.sql / *_mysql.sql / *_postgresql.sql）
    - 默认跳过 seed / drop / cleanup 类脚本
    - skip/ 与 *.disabled 永远跳过
    """
    root = migrations_dir()
    if not root.is_dir():
        return []

    files: List[Path] = []
    for path in sorted(root.glob("*.sql")):
        name = path.name
        if name.endswith(".disabled"):
            continue
        if not _matches_dialect(name, dialect):
            if not (include_unlabeled and not re.search(r"sqlite|mysql|postgres", name.lower())):
                continue
        if _is_seed_file(name) and not include_seeds:
            continue
        if _is_destructive_file(name) and not allow_destructive:
            continue
        files.append(path)
    return files


def _strip_sql_comments(statement: str) -> str:
    """去掉行注释与块注释，便于识别 BEGIN/COMMIT。"""
    without_block = re.sub(r"/\*.*?\*/", "", statement, flags=re.S)
    lines = []
    for line in without_block.splitlines():
        if "--" in line:
            line = line[: line.index("--")]
        lines.append(line)
    return "\n".join(lines).strip()


_DOLLAR_QUOTE_RE = re.compile(r"\$((?:[A-Za-z_][A-Za-z0-9_]*)?)\$.*?\$\1\$", re.S)
_DOLLAR_TOKEN_RE = re.compile(r"\x00(\d+)\x00")


def _mask_dollar_quotes(script: str) -> tuple[str, List[str]]:
    """把 PostgreSQL dollar-quote 块（$$...$$ / $tag$...$tag$）替换为占位符。"""
    blocks: List[str] = []

    def _stash(match: re.Match[str]) -> str:
        blocks.append(match.group(0))
        return f"\x00{len(blocks) - 1}\x00"

    return _DOLLAR_QUOTE_RE.sub(_stash, script), blocks


def split_sql_statements(sql_script: str) -> Iterable[str]:
    """
    轻量 SQL 分句。

    特殊处理，避免按分号误切：
    - CREATE TRIGGER ... BEGIN ... END;
    - PostgreSQL dollar-quote（DO $$ ... $$; / $tag$ ... $tag$;）
    """
    cleaned_script = re.sub(r"/\*.*?\*/", "", sql_script, flags=re.S)
    lines_out = []
    for line in cleaned_script.splitlines():
        if "--" in line:
            line = line[: line.index("--")]
        lines_out.append(line)
    text, blocks = _mask_dollar_quotes("\n".join(lines_out))

    buffer: list[str] = []
    in_trigger = False
    for chunk in text.split(";"):
        piece = _DOLLAR_TOKEN_RE.sub(lambda m: blocks[int(m.group(1))], chunk.strip())
        if not piece:
            continue
        upper = piece.upper()
        if in_trigger:
            buffer.append(piece)
            # TRIGGER 体以 END 结束
            if re.search(r"\bEND\s*$", upper):
                yield ";\n".join(buffer)
                buffer = []
                in_trigger = False
            continue
        if upper.startswith("CREATE TRIGGER") or upper.startswith("CREATE TEMP TRIGGER"):
            buffer = [piece]
            if re.search(r"\bEND\s*$", upper):
                yield ";\n".join(buffer)
                buffer = []
            else:
                in_trigger = True
            continue
        yield piece
    if buffer:
        yield ";\n".join(buffer)


def is_transaction_control(statement: str) -> bool:
    normalized = statement.strip().upper()
    if normalized in {"BEGIN", "COMMIT", "END", "ROLLBACK"}:
        return True
    return normalized.startswith(
        ("BEGIN ", "BEGIN;", "START TRANSACTION", "COMMIT ", "ROLLBACK ")
    )


def is_ignorable_error(message: str) -> bool:
    lower = (message or "").lower()
    return any(snippet in lower for snippet in IGNORABLE_ERROR_SNIPPETS)
