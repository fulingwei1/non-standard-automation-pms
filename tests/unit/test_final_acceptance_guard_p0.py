# -*- coding: utf-8 -*-
"""P0：终验后硬拦截新建工单与领料发料（含售后/特批例外）。"""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException


def _query_side_effect(project, final_row):
    def _query(model):
        result = MagicMock()
        # Project lookup or AcceptanceOrder filter chain
        name = getattr(model, "__name__", str(model))
        if name == "Project" or model is project.__class__:
            result.filter.return_value.first.return_value = project
        else:
            result.filter.return_value.first.return_value = final_row
        return result

    return _query


@pytest.mark.unit
class TestFinalAcceptanceGuard:
    def test_blocks_regular_work_order_after_final(self):
        from app.services.project_final_acceptance_guard import (
            assert_can_create_work_order,
        )

        project = SimpleNamespace(id=1, stage="S8")
        db = MagicMock()
        db.query.side_effect = _query_side_effect(project, (99,))

        # is_project_finally_accepted uses AcceptanceOrder query
        # Simplify: patch helper
        from app.services import project_final_acceptance_guard as guard

        guard.is_project_finally_accepted = MagicMock(return_value=True)

        with pytest.raises(HTTPException) as exc:
            assert_can_create_work_order(
                db, project, task_type="ASSEMBLY", exception_reason=None
            )
        assert exc.value.status_code == 409
        assert "终验" in exc.value.detail

    def test_allows_after_sales_work_order(self):
        from app.services.project_final_acceptance_guard import (
            assert_can_create_work_order,
        )
        from app.services import project_final_acceptance_guard as guard

        project = SimpleNamespace(id=1, stage="S9")
        db = MagicMock()
        guard.is_project_finally_accepted = MagicMock(return_value=True)

        assert_can_create_work_order(
            db,
            project,
            task_type="WARRANTY_REPAIR",
            exception_reason="质保期内现场维修",
        )

    def test_blocks_regular_requisition_and_allows_special_approval(self):
        from app.services.project_final_acceptance_guard import (
            assert_can_create_or_issue_requisition,
        )
        from app.services import project_final_acceptance_guard as guard

        project = SimpleNamespace(id=2, stage="S9")
        db = MagicMock()
        guard.is_project_finally_accepted = MagicMock(return_value=True)

        with pytest.raises(HTTPException) as blocked:
            assert_can_create_or_issue_requisition(db, project)
        assert blocked.value.status_code == 409

        assert_can_create_or_issue_requisition(
            db,
            project,
            exception_type="SPECIAL_APPROVAL",
            special_approval_no="SP-20261229-001",
            exception_reason="返工特批领料",
        )

    def test_is_project_finally_accepted_uses_final_or_s9(self):
        from app.services.project_final_acceptance_guard import (
            is_project_finally_accepted,
        )

        # Reload module function without prior monkeypatch pollution
        import importlib
        import app.services.project_final_acceptance_guard as guard_mod

        importlib.reload(guard_mod)

        s9_project = SimpleNamespace(id=3, stage="S9")
        db = MagicMock()
        assert guard_mod.is_project_finally_accepted(db, s9_project) is True

        open_project = SimpleNamespace(id=4, stage="S5")
        chain = db.query.return_value.filter.return_value
        chain.first.return_value = None
        assert guard_mod.is_project_finally_accepted(db, open_project) is False

        chain.first.return_value = (1,)
        assert guard_mod.is_project_finally_accepted(db, open_project) is True


@pytest.mark.unit
class TestSignedEvidenceSqliteMigrationIdempotent:
    def test_sqlite_migration_idempotent(self, tmp_path):
        import sqlite3
        from pathlib import Path

        db_path = tmp_path / "evidence_mig.db"
        conn = sqlite3.connect(db_path)
        try:
            conn.executescript(
                """
                CREATE TABLE tenants (id INTEGER PRIMARY KEY);
                CREATE TABLE users (id INTEGER PRIMARY KEY);
                CREATE TABLE projects (id INTEGER PRIMARY KEY);
                CREATE TABLE acceptance_orders (
                    id INTEGER PRIMARY KEY,
                    order_no TEXT,
                    project_id INTEGER,
                    acceptance_type TEXT,
                    status TEXT
                );
                CREATE TABLE material_requisition (
                    id INTEGER PRIMARY KEY,
                    requisition_no TEXT
                );
                CREATE TABLE work_order (
                    id INTEGER PRIMARY KEY,
                    work_order_no TEXT,
                    task_name TEXT,
                    task_type TEXT
                );
                """
            )
            script = Path("migrations/20261229_acceptance_signed_evidence_sqlite.sql")
            sql = script.read_text(encoding="utf-8")

            def _run(text: str):
                try:
                    conn.executescript(text)
                except sqlite3.OperationalError as exc:
                    if "duplicate column" not in str(exc).lower():
                        raise

            _run(sql)
            _run(sql)

            order_cols = {
                row[1]
                for row in conn.execute("PRAGMA table_info(acceptance_orders)").fetchall()
            }
            assert "evidence_type" in order_cols
            assert "seal_type" in order_cols
            assert "pending_signed_document" in order_cols

            req_cols = {
                row[1]
                for row in conn.execute("PRAGMA table_info(material_requisition)").fetchall()
            }
            assert "special_approval_no" in req_cols
            assert "exception_reason" in req_cols

            wo_cols = {
                row[1] for row in conn.execute("PRAGMA table_info(work_order)").fetchall()
            }
            assert "special_approval_no" in wo_cols

            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            assert "acceptance_evidence_audit_logs" in tables
        finally:
            conn.close()
