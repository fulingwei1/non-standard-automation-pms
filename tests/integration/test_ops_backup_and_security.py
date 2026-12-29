# -*- coding: utf-8 -*-
"""运维加固：备份/恢复演练、上线自检、审计归档防篡改。"""

from __future__ import annotations

import json
import os
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Iterator, Optional, Tuple

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

pytestmark = pytest.mark.integration

_ENV_KEYS = (
    "DATABASE_URL",
    "SQLITE_DB_PATH",
    "DEBUG",
    "ENABLE_SCHEDULER",
    "STRICT_API_ROUTER",
    "SECRET_KEY",
)


def _snapshot_env() -> Dict[str, Optional[str]]:
    return {key: os.environ.get(key) for key in _ENV_KEYS}


def _restore_env(saved: Dict[str, Optional[str]]) -> None:
    for key, value in saved.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


def _make_ops_engine(database_url: str) -> Engine:
    """为运维演练创建独立 SQLite 引擎，不绑定全局 Session。"""
    engine = create_engine(
        database_url,
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def _enable_fk(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    return engine


@contextmanager
def _ops_session(engine: Engine) -> Iterator[Session]:
    factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = factory()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _restore_shared_pytest_engine(
    saved_env: Dict[str, Optional[str]],
    shared_engine: Engine,
    shared_factory: sessionmaker,
) -> None:
    """恢复 conftest 共享引擎与环境变量，避免污染后续用例。"""
    import app.models.base as base_module

    _restore_env(saved_env)
    current = getattr(base_module, "_engine", None)
    if current is not None and current is not shared_engine:
        current.dispose()
    base_module._engine = shared_engine
    base_module._SessionLocal = shared_factory
    base_module.SessionLocal = shared_factory


@pytest.fixture(scope="module", autouse=True)
def preserve_shared_pytest_db() -> Iterator[Tuple[Dict[str, Optional[str]], Engine, sessionmaker]]:
    """保存共享 pytest 引擎；拦截 reset_engine，避免 dispose 内存库。"""
    import app.models.base as base_module

    saved_env = _snapshot_env()
    shared_engine = base_module.get_engine()
    shared_factory = base_module.get_session_factory()
    original_reset = base_module.reset_engine

    def _safe_reset_engine() -> None:
        current = base_module._engine
        # 共享内存库一旦 dispose 即丢失，只释放运维临时引擎
        if current is not None and current is not shared_engine:
            current.dispose()
        base_module._engine = None
        base_module._SessionLocal = None
        base_module.SessionLocal = None

    base_module.reset_engine = _safe_reset_engine
    try:
        yield saved_env, shared_engine, shared_factory
    finally:
        base_module.reset_engine = original_reset
        _restore_shared_pytest_engine(saved_env, shared_engine, shared_factory)


@pytest.fixture(autouse=True)
def restore_shared_engine_after_test(
    isolate_test_database,
    preserve_shared_pytest_db: Tuple[Dict[str, Optional[str]], Engine, sessionmaker],
) -> Iterator[None]:
    """每个用例结束后立刻还原共享引擎，保证隔离 fixture 回放到正确的库。"""
    del isolate_test_database
    yield
    saved_env, shared_engine, shared_factory = preserve_shared_pytest_db
    _restore_shared_pytest_engine(saved_env, shared_engine, shared_factory)


@pytest.fixture(scope="module")
def ops_sqlite_url(tmp_path_factory: pytest.TempPathFactory) -> str:
    db_path = tmp_path_factory.mktemp("ops_db") / "ops.db"
    return f"sqlite:///{db_path}"


@pytest.fixture(scope="module")
def ops_engine(ops_sqlite_url: str) -> Iterator[Engine]:
    engine = _make_ops_engine(ops_sqlite_url)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture(scope="module")
def upgraded_ops_db(ops_engine: Engine, ops_sqlite_url: str) -> str:
    from app.common.db_migration.baseline import run_production_baseline
    from app.common.db_migration.upgrade import run_upgrade

    report = run_upgrade(ops_engine, database_url=ops_sqlite_url)
    assert report.to_dict()["ok"], report.to_dict().get("failed")
    with _ops_session(ops_engine) as db:
        run_production_baseline(db, force_password_change=True)
    return ops_sqlite_url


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
    upgraded_ops_db: str, ops_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.common.ops.preflight import run_preflight

    # 预检会重建全局引擎并切换 WAL；先释放本模块仍占用的连接，避免锁等待
    ops_engine.dispose()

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
    upgraded_ops_db: str, ops_engine: Engine, tmp_path: Path
) -> None:
    from app.common.ops.audit_archive import archive_audit_logs, verify_audit_archive
    from app.models.login_attempt import LoginAttempt
    from app.models.user import PermissionAudit, User

    del upgraded_ops_db
    now = datetime.now()
    with _ops_session(ops_engine) as db:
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


def test_force_password_change_flag_on_baseline(
    upgraded_ops_db: str, ops_engine: Engine
) -> None:
    from app.models.user import User

    del upgraded_ops_db
    with _ops_session(ops_engine) as db:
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
