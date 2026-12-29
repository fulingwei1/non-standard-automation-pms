# -*- coding: utf-8 -*-
"""备份恢复演练：校验 SHA-256 后恢复到隔离目标库。"""

from __future__ import annotations

import gzip
import shutil
import subprocess
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from app.common.db_migration.dialect import detect_dialect
from app.common.db_migration.verify import verify_schema
from app.common.ops.hashing import read_json, sha256_file, verify_file_checksum


@dataclass
class RestoreVerifyReport:
    ok: bool
    integrity_ok: bool
    schema_ok: bool
    backup_dir: str
    target_url_redacted: str
    dialect: str
    missing_tables: List[str] = field(default_factory=list)
    missing_columns: Dict[str, List[str]] = field(default_factory=dict)
    message: str = ""
    overwritten: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _load_manifest(backup_dir: Path) -> Dict[str, Any]:
    manifest_path = backup_dir / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"缺少 manifest.json: {manifest_path}")
    return read_json(manifest_path)


def verify_backup_integrity(backup_dir: Path) -> tuple[bool, Dict[str, Any], str]:
    """校验备份 payload SHA-256，返回 (ok, manifest, message)。"""
    manifest = _load_manifest(backup_dir)
    payload = backup_dir / manifest["payload_file"]
    if not payload.exists():
        return False, manifest, f"payload 不存在: {payload}"
    expected = str(manifest.get("payload_sha256") or "").lower()
    actual = sha256_file(payload)
    if actual != expected:
        return False, manifest, f"SHA-256 不匹配: expected={expected} actual={actual}"
    archive_name = manifest.get("archive_file")
    archive_sha = manifest.get("archive_sha256")
    if archive_name and archive_sha:
        archive_path = backup_dir.parent / archive_name
        if archive_path.exists() and not verify_file_checksum(archive_path, archive_sha):
            return False, manifest, f"归档 SHA-256 不匹配: {archive_path}"
    return True, manifest, "integrity ok"


def _default_isolated_target(dialect: str, work_dir: Path) -> str:
    if dialect == "sqlite":
        return f"sqlite:///{work_dir / 'restore_verify.db'}"
    raise ValueError(
        f"{dialect} 恢复演练必须显式传入 --target（隔离临时库 URL），"
        "禁止默认落到生产连接串"
    )


def _restore_sqlite(payload: Path, target_url: str) -> None:
    target_path = Path(target_url.replace("sqlite:///", "", 1))
    target_path.parent.mkdir(parents=True, exist_ok=True)
    if target_path.exists():
        target_path.unlink()
    with gzip.open(payload, "rb") as fin, target_path.open("wb") as fout:
        shutil.copyfileobj(fin, fout)


def _restore_mysql(payload: Path, target_url: str) -> None:
    parsed = urlparse(target_url)
    db_name = (parsed.path or "/").lstrip("/")
    cmd = [
        "mysql",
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
    with gzip.open(payload, "rb") as fin:
        proc = subprocess.run(cmd, input=fin.read(), stderr=subprocess.PIPE, env=env)
    if proc.returncode != 0:
        raise RuntimeError(
            f"mysql 恢复失败: {proc.stderr.decode('utf-8', errors='replace')}"
        )


def _restore_postgresql(payload: Path, target_url: str) -> None:
    cmd = ["psql", "--dbname", target_url, "--quiet", "--set", "ON_ERROR_STOP=1"]
    with gzip.open(payload, "rb") as fin:
        proc = subprocess.run(cmd, input=fin.read(), stderr=subprocess.PIPE)
    if proc.returncode != 0:
        raise RuntimeError(
            f"psql 恢复失败: {proc.stderr.decode('utf-8', errors='replace')}"
        )


def _is_same_target(source_redacted: str, target_url: str) -> bool:
    """粗判目标是否可能覆盖线上库（sqlite 路径精确比较）。"""
    if target_url.startswith("sqlite:///"):
        src = source_redacted
        if src.startswith("sqlite:///"):
            return Path(src.replace("sqlite:///", "", 1)).resolve() == Path(
                target_url.replace("sqlite:///", "", 1)
            ).resolve()
        # redacted may be bare path
        return Path(src).resolve() == Path(
            target_url.replace("sqlite:///", "", 1)
        ).resolve()
    return False


def restore_and_verify(
    backup_dir: Path | str,
    *,
    target_url: Optional[str] = None,
    allow_overwrite: bool = False,
    run_schema_verify: bool = True,
) -> RestoreVerifyReport:
    """
    恢复演练：
    1. 校验 SHA-256
    2. 恢复到隔离临时库（默认）或显式 --target
    3. 联动 verify_schema
    """
    backup_path = Path(backup_dir)
    integrity_ok, manifest, integrity_msg = verify_backup_integrity(backup_path)
    dialect = manifest.get("dialect") or "sqlite"
    if not integrity_ok:
        return RestoreVerifyReport(
            ok=False,
            integrity_ok=False,
            schema_ok=False,
            backup_dir=str(backup_path),
            target_url_redacted="",
            dialect=dialect,
            message=integrity_msg,
        )

    work_dir = Path(tempfile.mkdtemp(prefix="pms_restore_"))
    try:
        if target_url is None:
            target_url = _default_isolated_target(dialect, work_dir)
            overwritten = False
        else:
            # 显式目标：要求确认覆盖标志，防止误写生产库
            source_hint = str(manifest.get("database_url_redacted") or "")
            looks_like_prod = _is_same_target(source_hint, target_url)
            if looks_like_prod and not allow_overwrite:
                return RestoreVerifyReport(
                    ok=False,
                    integrity_ok=True,
                    schema_ok=False,
                    backup_dir=str(backup_path),
                    target_url_redacted=target_url,
                    dialect=dialect,
                    message=(
                        "拒绝覆盖疑似线上库：请使用隔离临时 --target，"
                        "或同时传入 --i-understand-overwrite"
                    ),
                )
            if not allow_overwrite and dialect != "sqlite":
                return RestoreVerifyReport(
                    ok=False,
                    integrity_ok=True,
                    schema_ok=False,
                    backup_dir=str(backup_path),
                    target_url_redacted=target_url,
                    dialect=dialect,
                    message="非 SQLite 显式恢复必须传入 --i-understand-overwrite",
                )
            overwritten = bool(allow_overwrite)

        payload = backup_path / manifest["payload_file"]
        if dialect == "sqlite":
            _restore_sqlite(payload, target_url)
        elif dialect == "mysql":
            _restore_mysql(payload, target_url)
        elif dialect == "postgresql":
            _restore_postgresql(payload, target_url)
        else:
            raise ValueError(f"不支持的方言: {dialect}")

        schema_ok = True
        missing_tables: List[str] = []
        missing_columns: Dict[str, List[str]] = {}
        message = "PASS"
        if run_schema_verify:
            from app.common.db_migration.engine_utils import get_upgrade_engine

            engine, _ = get_upgrade_engine(target_url)
            report = verify_schema(engine)
            schema_ok = report.ok
            missing_tables = report.missing_tables
            missing_columns = report.missing_columns
            message = "PASS" if schema_ok else "FAIL: schema mismatch"
            engine.dispose()

        redacted = target_url
        if "@" in target_url:
            redacted = target_url.split("@")[-1]

        return RestoreVerifyReport(
            ok=integrity_ok and schema_ok,
            integrity_ok=integrity_ok,
            schema_ok=schema_ok,
            backup_dir=str(backup_path),
            target_url_redacted=redacted,
            dialect=dialect,
            missing_tables=missing_tables,
            missing_columns=missing_columns,
            message=message,
            overwritten=overwritten,
        )
    finally:
        # 隔离目录仅清理未作为目标的临时 sqlite 父目录外的工作区元数据；
        # 若目标落在 work_dir 内，保留文件供排查，由系统 tmp 清理。
        pass
