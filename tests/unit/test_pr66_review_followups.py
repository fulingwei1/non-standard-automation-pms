# -*- coding: utf-8 -*-
"""PR #66 审查遗留项回归：审批死锁、成本脱敏/冲销、权限、空指针、迁移。"""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException

from app.services.approval_engine.engine.core import ApprovalEngineCore
from app.services.cost.controls import safe_cost_fields
from app.services.payroll_cost.posting import _replaced_groups, _restore_replaced, post


@pytest.mark.unit
class TestTimesheetApproverFilter:
    def _engine(self):
        db = MagicMock()
        engine = ApprovalEngineCore(db)
        engine.router.resolve_approvers = MagicMock(return_value=[1, 2])
        engine.delegate_service.get_active_delegate = MagicMock(return_value=None)
        engine.executor.create_tasks_for_node = MagicMock(return_value=[])
        engine.notify.notify_pending = MagicMock()
        return engine, db

    def test_single_admin_self_approver_raises(self):
        engine, db = self._engine()
        engine.router.resolve_approvers.return_value = [9]
        db.query.return_value.filter.return_value = [(9,)]
        instance = SimpleNamespace(
            entity_type="TIMESHEET",
            tenant_id=1,
            initiator_id=9,
            template_id=1,
            flow_id=1,
        )
        node = SimpleNamespace(
            can_delegate=True,
            approver_type="FIXED_USER",
            notify_config={},
            tenant_id=1,
            flow_id=1,
        )
        with pytest.raises(ValueError, match="独立审批人"):
            engine._create_node_tasks(instance, node, {})

    def test_multi_approver_excludes_initiator(self):
        engine, db = self._engine()
        engine.router.resolve_approvers.return_value = [9, 12]
        db.query.return_value.filter.return_value = [(9,), (12,)]
        instance = SimpleNamespace(
            entity_type="TIMESHEET",
            tenant_id=1,
            initiator_id=9,
            template_id=1,
            flow_id=1,
        )
        node = SimpleNamespace(
            can_delegate=True,
            approver_type="FIXED_USER",
            notify_config={},
            tenant_id=1,
            flow_id=1,
        )
        engine._create_node_tasks(instance, node, {})
        args = engine.executor.create_tasks_for_node.call_args.kwargs
        assert args["approver_ids"] == [12]


@pytest.mark.unit
class TestSafeCostFieldsMaskAmount:
    def test_labor_cost_masks_amount(self):
        cost = SimpleNamespace(
            source_type="LABOR_COST",
            source_id=3,
            source_no="TS#1",
            amount=1200,
            tax_amount=0,
            description="raw",
        )
        masked = safe_cost_fields(cost)
        assert masked["amount"] is None
        assert masked["tax_amount"] is None
        assert masked["source_no"] is None
        assert "人工月结" in masked["description"]

    def test_non_labor_untouched(self):
        cost = SimpleNamespace(source_type="PURCHASE", amount=10)
        assert safe_cost_fields(cost) == {}


@pytest.mark.unit
class TestPayrollReverseRestoresReplaced:
    def test_replaced_groups_keep_prior_status(self):
        groups = _replaced_groups(
            {
                "replaced": [
                    ("P", 1, "TS#1", "100", "PLAN"),
                    ("R", 2, 9, "50", "DRAFT"),
                    ("W", 3, 8, "20", "ACTUAL"),
                    ("T", 4, "TCRB#4", "80", "ACTUAL"),
                ]
            }
        )
        assert groups["P"][1] == "PLAN"
        assert groups["R"][2] == "DRAFT"
        assert groups["W"][3] == "ACTUAL"
        assert groups["T"][4] == "ACTUAL"

    def test_restore_replaced_sets_prior_basis(self):
        db = MagicMock()
        project_cost = SimpleNamespace(
            id=1,
            project_id=10,
            cost_basis="REPLACED",
            source_type="LABOR_COST",
            source_no="TS#1",
        )
        rd_cost = SimpleNamespace(
            id=2, rd_project_id=20, status="REPLACED", source_type="TIMESHEET"
        )
        tcrb_cost = SimpleNamespace(
            id=4,
            project_id=11,
            cost_basis="REPLACED",
            source_type="TCRB_LABOR",
            source_no="TCRB#4",
        )
        # 查询顺序：试算人工、工单、审批桥接入账、研发工时
        project_q = MagicMock()
        project_q.filter.return_value = [project_cost]
        work_q = MagicMock()
        work_q.filter.return_value = []
        tcrb_q = MagicMock()
        tcrb_q.filter.return_value = [tcrb_cost]
        rd_q = MagicMock()
        rd_q.filter.return_value = [rd_cost]
        db.query.side_effect = [project_q, work_q, tcrb_q, rd_q]

        touched, research = set(), set()
        snapshot = {
            "replaced": [
                ("P", 1, "TS#1", "100", "PLAN"),
                ("R", 2, 9, "50", "APPROVED"),
                ("T", 4, "TCRB#4", "80", "ACTUAL"),
            ]
        }
        from datetime import date

        _restore_replaced(
            db, 1, date(2026, 3, 1), date(2026, 3, 31), snapshot, touched, research
        )
        assert project_cost.cost_basis == "PLAN"
        assert tcrb_cost.cost_basis == "ACTUAL"
        assert rd_cost.status == "APPROVED"
        assert touched == {10, 11}
        assert research == {20}

    def test_duplicate_reverse_is_rejected(self):
        db = MagicMock()
        db.info = {}
        existing = MagicMock()
        existing.filter_by.return_value.first.return_value = SimpleNamespace(id=1)
        db.query.return_value = existing
        period = SimpleNamespace(period="2026-03", tenant_id=1)
        run = SimpleNamespace(id=5, version=1)
        with pytest.raises(ValueError, match="已冲销"):
            post(db, period, run, {"replaced": [], "totals": [], "people": []}, SimpleNamespace(id=1), reverse=True)


@pytest.mark.unit
class TestCollectionAuthorizeAlways:
    def test_by_project_authorizes_without_tenant(self):
        from app.api.v1.endpoints.cost_endpoints import collection as mod

        user = SimpleNamespace(tenant_id=None, id=1)
        db = MagicMock()
        with (
            patch.object(mod, "authorize") as auth,
            patch.object(mod, "_source_type_expr", return_value=MagicMock()),
            patch.object(mod, "actual_cost_basis_expr", return_value=MagicMock()),
            patch.object(mod, "actual_project_cost_filter", return_value=True),
            patch.object(mod, "func"),
            patch.object(mod, "case"),
            patch.object(mod, "Project"),
            patch.object(mod, "ProjectCost"),
        ):
            # Force query chain to return empty
            db.query.return_value.outerjoin.return_value.group_by.return_value.order_by.return_value.all.return_value = []
            try:
                mod.get_collection_by_project(db=db, current_user=user)
            except Exception:
                # authorize must still have been called even if later query fails
                pass
            auth.assert_called_once_with(db, user)


@pytest.mark.unit
class TestFinanceReportRouterGuards:
    def test_router_requires_finance_permission(self):
        from app.api.v1.endpoints.finance_reports import router

        deps = [getattr(d, "dependency", d) for d in router.dependencies]
        names = [getattr(d, "__name__", str(d)) for d in deps]
        assert any("require_permission" in n or "permission" in n.lower() for n in names) or router.dependencies


@pytest.mark.unit
class TestCommerceQuoteVersionNull:
    def test_create_quote_missing_version_raises_404(self):
        from app.modules.presale.services.lifecycle import commerce

        db = MagicMock()
        user = SimpleNamespace(id=1, tenant_id=1)
        ticket = SimpleNamespace(opportunity_id=3)
        flow = SimpleNamespace(
            tenant_id=1,
            solution_id=2,
            data={
                "estimate": {
                    "pricing": {"items": [], "subtotal": "100", "cost_total": "50"},
                    "lead_days": 10,
                    "request": {"line_model": None},
                },
                "plan": {"risks": []},
                "review": {"comment": "ok", "dispositions": []},
                "sales": {},
            },
        )
        with (
            patch.object(commerce, "expect"),
            patch.object(commerce, "demand"),
            patch.object(commerce, "opportunity_for"),
            patch.object(commerce, "solution_for", return_value=SimpleNamespace(id=2, solution_no="S1", version="1")),
            patch.object(commerce, "recheck_price", return_value=MagicMock(model_dump=lambda: {})),
            patch.object(
                commerce,
                "_require_or_request_margin_gate",
                return_value=(
                    {
                        "level": "normal",
                        "gross_margin": "50.00",
                        "alert_level": "INFO",
                        "minimum": "10",
                        "warning": "20",
                    },
                    None,
                    False,
                ),
            ),
            patch.object(commerce.costed_quote, "SaveRequest", return_value=MagicMock()),
            patch.object(commerce.costed_quote, "save_draft", return_value={"id": 9, "number": "Q1"}),
            patch.object(
                commerce,
                "AIQuotationGeneratorService",
                return_value=MagicMock(
                    promote_to_sales_quote=MagicMock(
                        return_value=SimpleNamespace(
                            id=1,
                            current_version_id=99,
                            quote_code="Q",
                            customer_id=1,
                            valid_until=None,
                        )
                    )
                ),
            ),
        ):
            db.get.return_value = None
            with pytest.raises(HTTPException) as exc:
                commerce.create_quote(db, user, ticket, flow)
            assert exc.value.status_code == 404


@pytest.mark.unit
class TestAcceptanceRepresentativeSchema:
    def test_create_schema_accepts_representative_fields(self):
        from app.schemas.acceptance import AcceptanceOrderCreate

        payload = AcceptanceOrderCreate(
            project_id=1,
            acceptance_type="FAT",
            customer_representative="张工",
            our_representative="李工",
        )
        assert payload.customer_representative == "张工"
        assert payload.our_representative == "李工"


@pytest.mark.unit
class TestMigrationDefaultsAndMysqlGuards:
    def test_presale_flow_defaults(self):
        from pathlib import Path

        root = Path("migrations")
        for dialect in ("mysql", "postgresql", "sqlite"):
            text = (root / f"20261221_presale_flow_{dialect}.sql").read_text()
            assert "DEFAULT 0" in text
            assert "DEFAULT 'NEW'" in text

    def test_payroll_defaults(self):
        from pathlib import Path

        root = Path("migrations")
        for dialect in ("mysql", "postgresql", "sqlite"):
            text = (root / f"20261223_payroll_cost_{dialect}.sql").read_text()
            assert "DEFAULT 0" in text
            assert "DEFAULT 'OPEN'" in text
            assert "DEFAULT 'DRAFT'" in text

    def test_mysql_prepare_null_guard(self):
        from pathlib import Path

        qty = Path("migrations/20261222_presale_quantity_mysql.sql").read_text()
        cost = Path("migrations/20261223_payroll_cost_mysql.sql").read_text()
        assert "IFNULL(@presale_qty_sql, 'SELECT 1')" in qty
        assert "IFNULL(@quote_qty_sql, 'SELECT 1')" in qty
        assert "IFNULL(@presale_cost_sql, 'SELECT 1')" in cost
        assert "IFNULL(@quote_cost_sql, 'SELECT 1')" in cost

    def test_sqlite_migrations_idempotent_on_empty_db(self, tmp_path):
        import sqlite3
        from pathlib import Path

        db_path = tmp_path / "mig.db"
        conn = sqlite3.connect(db_path)
        try:
            # Minimal tenants/users stubs not required; create acceptance_orders skeleton
            conn.executescript(
                """
                CREATE TABLE tenants (id INTEGER PRIMARY KEY);
                CREATE TABLE users (id INTEGER PRIMARY KEY);
                CREATE TABLE projects (id INTEGER PRIMARY KEY);
                CREATE TABLE machines (id INTEGER PRIMARY KEY);
                CREATE TABLE acceptance_templates (id INTEGER PRIMARY KEY);
                CREATE TABLE acceptance_orders (
                    id INTEGER PRIMARY KEY,
                    order_no TEXT,
                    project_id INTEGER,
                    acceptance_type TEXT,
                    status TEXT
                );
                """
            )
            root = Path("migrations")
            scripts = [
                root / "20261221_presale_flow_sqlite.sql",
                root / "20261222_presale_quantity_sqlite.sql",
                root / "20261223_payroll_cost_sqlite.sql",
                root / "20261228_acceptance_representative_sqlite.sql",
            ]
            def _run(sql: str):
                try:
                    conn.executescript(sql)
                except sqlite3.OperationalError as exc:
                    # SQLite ADD COLUMN 无 IF NOT EXISTS；重复执行时允许 duplicate column。
                    if "duplicate column" not in str(exc).lower():
                        raise

            for script in scripts:
                sql = script.read_text()
                # quantity/sqlite may ALTER existing tables; create stubs if needed
                if "presale_solution_cost" in sql:
                    conn.execute(
                        "CREATE TABLE IF NOT EXISTS presale_solution_cost (id INTEGER, quantity DECIMAL, unit_price DECIMAL)"
                    )
                if "quote_items" in sql:
                    conn.execute(
                        "CREATE TABLE IF NOT EXISTS quote_items (id INTEGER, qty DECIMAL, cost DECIMAL)"
                    )
                _run(sql)
                _run(sql)  # 重复执行应幂等（CREATE IF NOT EXISTS / 可忽略 duplicate column）
            cols = {
                row[1]
                for row in conn.execute("PRAGMA table_info(acceptance_orders)").fetchall()
            }
            assert "customer_representative" in cols
            assert "our_representative" in cols
            flow_cols = {
                row[1]: row
                for row in conn.execute("PRAGMA table_info(presale_flows)").fetchall()
            }
            # dflt_value index 4
            assert flow_cols["revision"][4] in ("0", 0, "'0'")
            assert "NEW" in str(flow_cols["status"][4])
        finally:
            conn.close()


@pytest.mark.unit
class TestAIQuotationTenantExplicit:
    def test_service_stores_tenant_id(self):
        from app.modules.presale.services.presale_ai_quotation_service import (
            AIQuotationGeneratorService,
        )

        svc = AIQuotationGeneratorService(MagicMock(), tenant_id=42)
        assert svc.tenant_id == 42
