# -*- coding: utf-8 -*-
"""多方言数据库备份、清单与轮转。"""

from __future__ import annotations

import gzip
import shutil
import subprocess
import tarfile
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine

from app.common.db_migration.dialect import detect_dialect
from app.common.db_migration.engine_utils import resolve_database_url
from app.common.ops.hashing import sha256_file, write_json


@dataclass
class BackupManifest:
    created_at: str
    dialect: str
    database_url_redacted: str
    payload_file: str
    payload_sha256: str
    table_count: int
    row_samples: Dict[str, int] = field(default_factory=dict)
    schema_version: Optional[str] = None
    backup_dir: str = ""
    archive_file: Optional[str] = None
    archive_sha256: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class BackupResult:
    ok: bool
    backup_dir: Path
    manifest: BackupManifest
    rotated_removed: List[str] = field(default_factory=list)
    message: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "ok": self.ok,
            "backup_dir": str(self.backup_dir),
            "manifest": self.manifest.to_dict(),
            "rotated_removed": self.rotated_removed,
            "message": self.message,
        }


def redact_database_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.password:
        netloc = parsed.netloc.replace(f":{parsed.password}", ":****")
        return parsed._replace(netloc=netloc).geturl()
    if "@" in url:
        return url.split("@")[-1]
    return url


def _sqlite_path_from_url(url: str) -> Path:
    path = url.replace("sqlite:///", "", 1)
    return Path(path)


def _sample_row_counts(engine: Engine, limit: int = 20) -> Tuple[int, Dict[str, int]]:
    inspector = inspect(engine)
    tables = sorted(inspector.get_table_names())
    samples: Dict[str, int] = {}
    with engine.connect() as conn:
        for name in tables[:limit]:
            try:
                count = conn.execute(text(f'SELECT COUNT(*) FROM "{name}"')).scalar()
                samples[name] = int(count or 0)
            except Exception:
                samples[name] = -1
    return len(tables), samples


def _schema_version(engine: Engine) -> Optional[str]:
    try:
        with engine.connect() as conn:
            tables = set(inspect(engine).get_table_names())
            if "schema_migrations" not in tables:
                return None
            row = conn.execute(
                text(
                    "SELECT filename FROM schema_migrations "
                    "ORDER BY id DESC LIMIT 1"
                )
            ).fetchone()
            return row[0] if row else None
    except Exception:
        return None


def _backup_sqlite(url: str, payload_path: Path) -> None:
    src = _sqlite_path_from_url(url)
    if not src.exists():
        raise FileNotFoundError(f"SQLite 文件不存在: {src}")
    payload_path.parent.mkdir(parents=True, exist_ok=True)
    with src.open("rb") as fin, gzip.open(payload_path, "wb") as fout:
        shutil.copyfileobj(fin, fout)


def _backup_mysql(url: str, payload_path: Path) -> None:
    parsed = urlparse(url)
    db_name = (parsed.path or "/").lstrip("/")
    if not db_name:
        raise ValueError("MySQL DATABASE_URL 缺少数据库名")
    cmd = [
        "mysqldump",
        "--single-transaction",
        "--routines",
        "--triggers",
        "-h",
        parsed.hostname or "127.0.0.1",
        "-P",
        str(parsed.port or 3306),
        "-u",
        parsed.username or "root",
        db_name,
    ]
    env = None
    if parsed.password:
        import os

        env = {**os.environ, "MYSQL_PWD": parsed.password}
    payload_path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(payload_path, "wb") as fout:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        if proc.returncode != 0:
            raise RuntimeError(
                f"mysqldump 失败: {proc.stderr.decode('utf-8', errors='replace')}"
            )
        fout.write(proc.stdout)


def _backup_postgresql(url: str, payload_path: Path) -> None:
    cmd = ["pg_dump", "--format=plain", "--no-owner", "--dbname", url]
    payload_path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(payload_path, "wb") as fout:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if proc.returncode != 0:
            raise RuntimeError(
                f"pg_dump 失败: {proc.stderr.decode('utf-8', errors='replace')}"
            )
        fout.write(proc.stdout)


def _pack_archive(backup_dir: Path, archive_path: Path) -> str:
    with tarfile.open(archive_path, "w:gz") as tar:
        for item in sorted(backup_dir.iterdir()):
            if item.name.endswith(".tar.gz"):
                continue
            tar.add(item, arcname=item.name)
    return sha256_file(archive_path)


def rotate_backups(
    backup_root: Path,
    *,
    retain_days: int = 7,
    retain_count: int = 14,
) -> List[str]:
    """按保留天数与份数清理旧备份目录。"""
    if not backup_root.exists():
        return []
    dirs = sorted(
        [p for p in backup_root.iterdir() if p.is_dir() and p.name.startswith("pms_")],
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    removed: List[str] = []
    cutoff = datetime.now() - timedelta(days=max(retain_days, 0))
    for idx, path in enumerate(dirs):
        too_old = datetime.fromtimestamp(path.stat().st_mtime) < cutoff
        over_count = idx >= max(retain_count, 1)
        if too_old or over_count:
            shutil.rmtree(path, ignore_errors=True)
            # 同步清理同名归档
            archive = backup_root / f"{path.name}.tar.gz"
            if archive.exists():
                archive.unlink(missing_ok=True)
            removed.append(str(path))
    return removed


def create_backup(
    *,
    database_url: Optional[str] = None,
    backup_root: Path | str = "data/backups",
    retain_days: int = 7,
    retain_count: int = 14,
    pack_archive: bool = True,
) -> BackupResult:
    """
    创建带时间戳的备份目录：payload + manifest.json（可选 tar.gz）。
    """
    url = resolve_database_url(database_url)
    dialect = detect_dialect(url)
    root = Path(backup_root)
    root.mkdir(parents=True, exist_ok=True)

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    backup_dir = root / f"pms_{dialect}_{stamp}"
    backup_dir.mkdir(parents=True, exist_ok=False)

    if dialect == "sqlite":
        payload_name = "database.sqlite.gz"
        payload_path = backup_dir / payload_name
        _backup_sqlite(url, payload_path)
    elif dialect == "mysql":
        payload_name = "dump.sql.gz"
        payload_path = backup_dir / payload_name
        _backup_mysql(url, payload_path)
    elif dialect == "postgresql":
        payload_name = "dump.sql.gz"
        payload_path = backup_dir / payload_name
        _backup_postgresql(url, payload_path)
    else:
        raise ValueError(f"不支持的方言: {dialect}")

    engine = create_engine(url)
    try:
        table_count, row_samples = _sample_row_counts(engine)
        schema_version = _schema_version(engine)
    finally:
        engine.dispose()

    payload_sha = sha256_file(payload_path)
    manifest = BackupManifest(
        created_at=datetime.now().isoformat(timespec="seconds"),
        dialect=dialect,
        database_url_redacted=redact_database_url(url),
        payload_file=payload_name,
        payload_sha256=payload_sha,
        table_count=table_count,
        row_samples=row_samples,
        schema_version=schema_version,
        backup_dir=str(backup_dir),
    )

    if pack_archive:
        archive_path = root / f"{backup_dir.name}.tar.gz"
        archive_sha = _pack_archive(backup_dir, archive_path)
        manifest.archive_file = archive_path.name
        manifest.archive_sha256 = archive_sha

    write_json(backup_dir / "manifest.json", manifest.to_dict())
    removed = rotate_backups(root, retain_days=retain_days, retain_count=retain_count)

    return BackupResult(
        ok=True,
        backup_dir=backup_dir,
        manifest=manifest,
        rotated_removed=removed,
        message="backup ok",
    )
