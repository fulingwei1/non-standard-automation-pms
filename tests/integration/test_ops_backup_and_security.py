# -*- coding: utf-8 -*-
"""运维加固：备份/恢复演练、上线自检、审计归档防篡改。"""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta
from pathlib import Path

import pytest

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def ops_sqlite_url(tmp_path_factory: pytest.TempPathFactory):
    db_path = tmp_path_factory.mktemp("ops_db") / "ops.db"
    url = f"sqlite:///{db_path}"
    os.environ["DATABASE_URL"] = url
    os.environ["SQLITE_DB_PATH"] = str(db_path)
    os.environ["DEBUG"] = "true"
    os.environ["ENABLE_SCHEDULER"] = "false"
    os.environ["STRICT_API_ROUTER"] = "false"
    os.environ.setdefault(
        "SECRET_KEY",
        "integration-test-secret-key-32chars-min!!",
    )
    try:
        yield url
    finally:
        from tests.helpers.db_isolation import restore_shared_pytest_database

        restore_shared_pytest_database()


@pytest.fixture(scope="module")
def upgraded_ops_db(ops_sqlite_url: str) -> str:
    from app.common.db_migration.engine_utils import get_upgrade_engine
    from app.common.db_migration.upgrade import run_upgrade
    from app.common.db_migration.baseline import run_production_baseline
    from app.models.base import get_db_session, reset_engine

    engine, url = get_upgrade_engine(ops_sqlite_url)
    report = run_upgrade(engine, database_url=url)
    assert report.to_dict()["ok"], report.to_dict().get("failed")
    reset_engine()
    get_upgrade_engine(url)
    with get_db_session() as db:
        run_production_baseline(db, force_password_change=True)
    return url


def test_sqlite_backup_restore_and_tamper_detection(
    upgraded_ops_db: str, tmp_path: Path
) -> None:
    from app.common.ops.backup_core import create_backup
    from app.common.ops.restore_core import restore_and_verify, verify_backup_integrity

    backup_root = tmp_path / "backups"
    result = create_backup(
        database_url=upgraded_ops_db,
        backup_root=backup_root,
        retain_days=7,
        retain_count=5,
        pack_archive=True,
    )
    assert result.ok
    assert result.manifest.payload_sha256
    assert result.manifest.table_count > 0
    assert (result.backup_dir / "manifest.json").exists()

    ok, _manifest, msg = verify_backup_integrity(result.backup_dir)
    assert ok, msg

    restore = restore_and_verify(result.backup_dir)
    assert restore.integrity_ok
    assert restore.schema_ok
    assert restore.ok
    assert restore.message == "PASS"
    assert restore.missing_tables == []
    assert restore.missing_columns == {}

    # 篡改 payload 任一字节 → 完整性失败
    payload = result.backup_dir / result.manifest.payload_file
    raw = bytearray(payload.read_bytes())
    raw[min(16, len(raw) - 1)] ^= 0xFF
    payload.write_bytes(bytes(raw))

    tampered = restore_and_verify(result.backup_dir)
    assert not tampered.integrity_ok
    assert not tampered.ok
    assert "SHA-256" in tampered.message


def test_restore_refuses_overwrite_without_flag(
    upgraded_ops_db: str, tmp_path: Path
) -> None:
    from app.common.ops.backup_core import create_backup
    from app.common.ops.restore_core import restore_and_verify

    backup_root = tmp_path / "backups2"
    result = create_backup(
        database_url=upgraded_ops_db,
        backup_root=backup_root,
        pack_archive=False,
    )
    # 指向同一 sqlite 文件应被拒绝
    blocked = restore_and_verify(
        result.backup_dir,
        target_url=upgraded_ops_db,
        allow_overwrite=False,
        run_schema_verify=False,
    )
    assert not blocked.ok
    assert "拒绝覆盖" in blocked.message or "overwrite" in blocked.message.lower()


def test_prod_preflight_strict_and_dev_branches(
    upgraded_ops_db: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.common.ops.preflight import run_preflight

    monkeypatch.setenv("DEBUG", "true")
    monkeypatch.setenv("CORS_ORIGINS", "*")
    monkeypatch.setenv("SECRET_KEY", "short")
    report = run_preflight(strict=True, database_url=upgraded_ops_db)
    assert not report.ok
    levels = {i.name: i.level for i in report.items}
    assert levels.get("DEBUG") == "CRITICAL"
    assert levels.get("CORS") == "CRITICAL"
    assert levels.get("SECRET_KEY") == "CRITICAL"

    monkeypatch.setenv("DEBUG", "false")
    monkeypatch.setenv(
        "SECRET_KEY",
        "production-grade-secret-key-value-32+",
    )
    monkeypatch.setenv("CORS_ORIGINS", "https://pms.example.com")
    monkeypatch.setenv("FORCE_HTTPS", "true")
    monkeypatch.setenv("SECURE_COOKIE", "true")
    # 管理员使用默认弱口令 admin123 → CRITICAL
    report2 = run_preflight(strict=True, database_url=upgraded_ops_db)
    assert any(i.name == "AdminPassword" and i.level == "CRITICAL" for i in report2.items)

    # 跳过 DB 时，配置达标应 PASS
    report3 = run_preflight(strict=True, skip_db=True)
    assert report3.ok
    assert report3.to_dict()["critical_count"] == 0


def test_archive_audit_logs_and_tamper_verify(
    upgraded_ops_db: str, tmp_path: Path
) -> None:
    from app.common.db_migration.engine_utils import get_upgrade_engine
    from app.common.ops.audit_archive import archive_audit_logs, verify_audit_archive
    from app.models.base import get_db_session, reset_engine
    from app.models.login_attempt import LoginAttempt
    from app.models.user import PermissionAudit, User

    reset_engine()
    get_upgrade_engine(upgraded_ops_db)

    now = datetime.now()
    with get_db_session() as db:
        admin = db.query(User).filter(User.username == "admin").first()
        assert admin is not None
        db.add(
            PermissionAudit(
                operator_id=admin.id,
                action="role.assign",
                target_type="user",
                target_id=admin.id,
                detail=json.dumps({"test": True}),
                ip_address="127.0.0.1",
                user_agent="pytest",
            )
        )
        db.add(
            LoginAttempt(
                username="admin",
                ip_address="127.0.0.1",
                user_agent="pytest",
                success=True,
                created_at=now,
            )
        )
        db.commit()

        start = (now - timedelta(days=1)).strftime("%Y-%m-%d")
        end = (now + timedelta(days=1)).strftime("%Y-%m-%d")
        archived = archive_audit_logs(
            db,
            output_root=tmp_path / "audit",
            start=start,
            end=end,
        )

    assert archived.ok
    assert archived.status == "ARCHIVED"
    assert archived.manifest["record_count"] >= 2

    verified = verify_audit_archive(archived.archive_dir)
    assert verified.ok
    assert verified.status == "VALID"

    # 单字节篡改
    payload = Path(archived.archive_dir) / archived.manifest["payload_file"]
    data = bytearray(payload.read_bytes())
    data[min(32, len(data) - 1)] ^= 0x01
    payload.write_bytes(bytes(data))

    tampered = verify_audit_archive(archived.archive_dir)
    assert not tampered.ok
    assert tampered.status == "TAMPERED"


def test_force_password_change_flag_on_baseline(upgraded_ops_db: str) -> None:
    from app.common.db_migration.engine_utils import get_upgrade_engine
    from app.models.base import get_db_session, reset_engine
    from app.models.user import User

    reset_engine()
    get_upgrade_engine(upgraded_ops_db)
    with get_db_session() as db:
        admin = db.query(User).filter(User.username == "admin").first()
        assert admin is not None
        assert bool(admin.must_change_password) is True


def test_backup_rotation(tmp_path: Path, upgraded_ops_db: str) -> None:
    from app.common.ops.backup_core import create_backup, rotate_backups

    root = tmp_path / "rot"
    # 连续创建多份，retain_count=2
    for _ in range(3):
        create_backup(
            database_url=upgraded_ops_db,
            backup_root=root,
            retain_days=30,
            retain_count=2,
            pack_archive=False,
        )
    dirs = [p for p in root.iterdir() if p.is_dir()]
    assert len(dirs) <= 2
    removed = rotate_backups(root, retain_days=0, retain_count=1)
    assert isinstance(removed, list)
    assert len([p for p in root.iterdir() if p.is_dir()]) <= 1
