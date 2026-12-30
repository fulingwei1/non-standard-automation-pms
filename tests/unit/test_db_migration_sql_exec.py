# -*- coding: utf-8 -*-
"""迁移分句、原文执行与 PostgreSQL 兼容性回归。"""

from unittest.mock import MagicMock

from sqlalchemy import create_engine, text

from app.common.db_migration.dialect import split_sql_statements
from app.common.db_migration.upgrade import _execute_sql_file


def test_split_keeps_dollar_quoted_blocks():
    script = (
        "SELECT 1;\n"
        "DO $$ BEGIN PERFORM 1; PERFORM 2; END $$;\n"
        "DO $body$ BEGIN RAISE NOTICE '$$'; END $body$;\n"
        "SELECT 2;"
    )
    assert list(split_sql_statements(script)) == [
        "SELECT 1",
        "DO $$ BEGIN PERFORM 1; PERFORM 2; END $$",
        "DO $body$ BEGIN RAISE NOTICE '$$'; END $body$",
        "SELECT 2",
    ]


def test_split_keeps_trigger_body():
    script = "CREATE TRIGGER t AFTER INSERT ON a BEGIN SELECT 1; SELECT 2; END; SELECT 3;"
    assert len(list(split_sql_statements(script))) == 2


def test_execute_sql_file_preserves_percent_and_colon(tmp_path):
    value = '{"rate":"80%","n":24}'
    path = tmp_path / "x_sqlite.sql"
    path.write_text(f"CREATE TABLE t (v TEXT); INSERT INTO t VALUES ('{value}');", encoding="utf-8")
    engine = create_engine("sqlite://")

    assert _execute_sql_file(engine, path, "sqlite") == (2, 0, [])
    with engine.connect() as conn:
        assert conn.execute(text("SELECT v FROM t")).scalar() == value


def test_execute_sql_file_disables_driver_parameters(tmp_path):
    path = tmp_path / "x_postgresql.sql"
    path.write_text("SELECT 'a%';", encoding="utf-8")
    engine = MagicMock()
    conn = engine.begin.return_value.__enter__.return_value

    _execute_sql_file(engine, path, "postgresql")
    conn.exec_driver_sql.assert_called_once_with(
        "SELECT 'a%'", execution_options={"no_parameters": True}
    )


def test_blacklist_ddl_uses_timestamp_on_postgresql():
    from app.core.auth import _ensure_persistent_blacklist_table

    conn = MagicMock()
    conn.dialect.name = "postgresql"
    _ensure_persistent_blacklist_table(conn)
    ddl = str(conn.execute.call_args_list[0].args[0])
    assert "TIMESTAMP" in ddl and "DATETIME" not in ddl


def test_permission_sql_avoids_integer_boolean_compare():
    from app.core.permission_engine import _load_permissions_from_db

    db = MagicMock()
    db.execute.return_value.fetchall.return_value = [("a:read", True)]
    assert _load_permissions_from_db(1, db, 1) == {"a:read"}
    assert "inherit_permissions = 1" not in str(db.execute.call_args.args[0])
