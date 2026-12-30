"""升级脚本劫持全局引擎后，后续用例必须回到共享内存库。"""

from sqlalchemy import inspect, text

from app.models.approval import ApprovalTemplate
from app.models.base import get_engine, get_session
from tests.helpers.db_isolation import (
    ensure_shared_pytest_database,
    restore_shared_pytest_database,
    shared_pytest_database_active,
)


def test_restore_rebuilds_startup_tables_and_sales_approval(tmp_path, monkeypatch):
    db_path = tmp_path / "hijacked.db"
    url = f"sqlite:///{db_path}"
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("SQLITE_DB_PATH", str(db_path))

    from app.common.db_migration.engine_utils import get_upgrade_engine

    get_upgrade_engine(url)
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS stage_templates"))

    assert shared_pytest_database_active() is False

    monkeypatch.undo()
    restore_shared_pytest_database()

    assert shared_pytest_database_active() is True
    restored = get_engine()
    assert "stage_templates" in inspect(restored).get_table_names()

    db = get_session()
    try:
        template = (
            db.query(ApprovalTemplate)
            .filter_by(template_code="SALES_QUOTE_APPROVAL")
            .one()
        )
        assert template.template_code == "SALES_QUOTE_APPROVAL"
    finally:
        db.close()

    from app.utils.init_data import SessionLocal as imported_session

    stale_check = imported_session()
    try:
        count = stale_check.execute(text("SELECT COUNT(*) FROM stage_templates")).scalar()
        assert count >= 1
    finally:
        stale_check.close()


def test_ensure_skips_modules_that_own_the_temporary_engine(monkeypatch):
    called = {"restore": False}

    def _fake_restore() -> None:
        called["restore"] = True

    monkeypatch.setattr(
        "tests.helpers.db_isolation.shared_pytest_database_active",
        lambda: False,
    )
    monkeypatch.setattr(
        "tests.helpers.db_isolation.restore_shared_pytest_database",
        _fake_restore,
    )

    class _Module:
        __name__ = "tests.integration.test_ops_backup_and_security"

    class _Request:
        module = _Module()

    ensure_shared_pytest_database(_Request())
    assert called["restore"] is False

    class _Other:
        __name__ = "tests.integration.test_presale_lifecycle_rechecks"

    class _OtherRequest:
        module = _Other()

    ensure_shared_pytest_database(_OtherRequest())
    assert called["restore"] is True
