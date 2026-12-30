# -*- coding: utf-8 -*-
"""标准模块 Phase 3 M5：看板聚合、红黑榜费用口径、贡献积分防刷与 CSV。"""

import os

os.environ.setdefault("DEBUG", "true")
os.environ.setdefault("STRICT_API_ROUTER", "false")
os.environ.setdefault("ENABLE_SCHEDULER", "false")
os.environ.setdefault("REDIS_URL", "")
os.environ.setdefault("SQLITE_DB_PATH", ":memory:")

from datetime import date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.models.project import Project
from app.models.standard_module import (
    AiModuleCandidate,
    AiModuleVersion,
    AiStandardModule,
    ModuleContributionLedger,
    ModuleCostAllocation,
    ModuleIncentiveRule,
    ModuleIssueLink,
    ModuleUsage,
    ModuleUsageHistoryItem,
)
from app.services.standard_module.analytics_service import ModuleAnalyticsService
from app.services.standard_module.incentive_service import ModuleIncentiveService
from app.services.standard_module.issue_link_service import ModuleIssueLinkService
from app.services.standard_module.usage_service import ModuleUsageService
from app.services.standard_module.version_service import ModuleVersionService


def _session():
    engine = create_engine("sqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def _disable_fk(dbapi_conn, _connection_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=OFF")
        cursor.close()

    for table in (
        Project.__table__,
        AiStandardModule.__table__,
        AiModuleVersion.__table__,
        AiModuleCandidate.__table__,
        ModuleUsage.__table__,
        ModuleUsageHistoryItem.__table__,
        ModuleIssueLink.__table__,
        ModuleCostAllocation.__table__,
        ModuleIncentiveRule.__table__,
        ModuleContributionLedger.__table__,
    ):
        table.create(bind=engine, checkfirst=True)
    return sessionmaker(bind=engine)()


def _project(db, *, tenant_id, code, name, contract=100000, cost=60000, dept=None):
    p = Project(
        tenant_id=tenant_id,
        project_code=code,
        project_name=name,
        contract_amount=Decimal(str(contract)),
        actual_cost=Decimal(str(cost)),
        budget_amount=Decimal(str(cost)),
        dept_id=dept,
        planned_end_date=date(2026, 6, 30),
        actual_end_date=date(2026, 6, 20),
        contract_date=date(2026, 1, 10),
    )
    db.add(p)
    db.flush()
    return p


def _module(db, *, tenant_id, name, owner_id=1, category="机械", source_project_id=None):
    mod = AiStandardModule(
        tenant_id=tenant_id,
        module_name=name,
        category=category,
        source_count=1,
        owner_id=owner_id,
        created_by=owner_id,
    )
    db.add(mod)
    db.flush()
    ver = AiModuleVersion(
        tenant_id=tenant_id,
        module_id=mod.id,
        version="v1.0",
        status="DRAFT",
        submitted_by=owner_id,
        source_project_id=source_project_id,
        labor_json={"机械设计": {"first_design_hours": 1, "reuse_hours": 0}},
    )
    db.add(ver)
    db.flush()
    return mod, ver


class TestIncentiveLedger:
    def test_publish_and_cross_project_reuse_dedupe(self):
        db = _session()
        src = _project(db, tenant_id=1, code="PJ260101001", name="源项目")
        other = _project(db, tenant_id=1, code="PJ260101002", name="复用项目", contract=200000, cost=90000)
        mod, ver = _module(db, tenant_id=1, name="上料模组", owner_id=7, source_project_id=src.id)
        db.commit()

        vs = ModuleVersionService(db, 1)
        ver.status = "REVIEWED"
        db.commit()
        vs.transition(ver.id, target_status="RECOMMENDED", actor_id=99)

        ledgers = (
            db.query(ModuleContributionLedger)
            .filter(ModuleContributionLedger.tenant_id == 1)
            .all()
        )
        assert any(r.score_type == "PUBLISH" and float(r.points) == 50 for r in ledgers)

        us = ModuleUsageService(db, 1)
        us.create_usage(
            {
                "module_id": mod.id,
                "module_version_id": ver.id,
                "project_id": other.id,
                "quantity": 1,
            }
        )
        us.create_usage(
            {
                "module_id": mod.id,
                "module_version_id": ver.id,
                "project_id": other.id,
                "quantity": 2,
            }
        )
        reuse_rows = (
            db.query(ModuleContributionLedger)
            .filter(
                ModuleContributionLedger.tenant_id == 1,
                ModuleContributionLedger.score_type == "CROSS_PROJECT_REUSE",
            )
            .all()
        )
        assert len(reuse_rows) == 1
        assert float(reuse_rows[0].points) == 10
        assert reuse_rows[0].engineer_id == 7

        # 同源项目不记跨项目复用分
        before = (
            db.query(ModuleContributionLedger)
            .filter(ModuleContributionLedger.tenant_id == 1)
            .count()
        )
        us.create_usage(
            {
                "module_id": mod.id,
                "module_version_id": ver.id,
                "project_id": src.id,
                "quantity": 1,
            }
        )
        after = (
            db.query(ModuleContributionLedger)
            .filter(ModuleContributionLedger.tenant_id == 1)
            .count()
        )
        assert after == before

    def test_quality_deduct_traceable_and_tenant_isolation(self):
        db = _session()
        mod, ver = _module(db, tenant_id=1, name="视觉模组", owner_id=3)
        mod2, ver2 = _module(db, tenant_id=2, name="他租户模组", owner_id=8)
        db.commit()

        ModuleIssueLinkService(db, 1).link_source(
            source_type="FIELD_ISSUE",
            source_id=101,
            module_id=mod.id,
            module_version_id=ver.id,
            severity="HIGH",
            symptom="卡料",
        )
        ModuleIssueLinkService(db, 1).link_source(
            source_type="ECN",
            source_id=55,
            module_id=mod.id,
            module_version_id=ver.id,
            severity="critical",
            symptom="批量返工",
        )
        # 租户2 不应污染租户1
        ModuleIssueLinkService(db, 2).link_source(
            source_type="FIELD_ISSUE",
            source_id=101,
            module_id=mod2.id,
            module_version_id=ver2.id,
            severity="HIGH",
        )

        t1 = (
            db.query(ModuleContributionLedger)
            .filter(
                ModuleContributionLedger.tenant_id == 1,
                ModuleContributionLedger.score_type == "QUALITY_DEDUCT",
            )
            .all()
        )
        assert len(t1) == 2
        assert any(r.source_ref_type == "ISSUE_LINK" for r in t1)
        assert any(r.source_ref_type == "ECN" and r.source_ref_id == 55 for r in t1)
        assert all(r.engineer_id == 3 for r in t1)

        t2 = (
            db.query(ModuleContributionLedger)
            .filter(ModuleContributionLedger.tenant_id == 2)
            .count()
        )
        assert t2 == 1

    def test_get_or_create_rules_recovers_from_unique_race(self):
        """并发 insert 命中 tenant_id UNIQUE 时应回滚并返回已有规则，避免 500。"""
        db = _session()
        winner = ModuleIncentiveRule(
            tenant_id=1,
            publish_points=Decimal("50"),
            cross_project_reuse_points=Decimal("10"),
            quality_deduct_high=Decimal("-30"),
            quality_deduct_critical=Decimal("-50"),
            high_reuse_threshold=Decimal("0.4"),
            is_active=True,
        )
        db.add(winner)
        db.commit()

        svc = ModuleIncentiveService(db, 1)
        finds = {"n": 0}
        real_find = svc._find_rules

        def flaky_find():
            finds["n"] += 1
            if finds["n"] == 1:
                return None
            return real_find()

        svc._find_rules = flaky_find
        row = svc.get_or_create_rules()
        assert row.id == winner.id
        assert finds["n"] >= 2

    def test_csv_export_and_rules(self):
        db = _session()
        svc = ModuleIncentiveService(db, 1)
        rules = svc.update_rules({"publish_points": 80, "high_reuse_threshold": 0.5})
        assert float(rules.publish_points) == 80
        assert float(rules.high_reuse_threshold) == 0.5

        svc._insert_ledger(
            engineer_id=1,
            score_type="PUBLISH",
            points=Decimal("80"),
            module_id=None,
            module_version_id=None,
            source_project_id=None,
            source_ref_type="VERSION",
            source_ref_id=1,
            dedupe_key="PUBLISH:VERSION:1",
            event_at=datetime(2026, 3, 15),
            remark="单元测试",
        )
        fname, csv_text = svc.export_csv(period="month", year=2026, month=3)
        assert "module_incentive_ledger_202603.csv" == fname
        assert "PUBLISH" in csv_text
        assert "80" in csv_text
        board = svc.leaderboard(period="month", year=2026, month=3)
        assert board["items"][0]["total_points"] == 80.0


class TestAnalyticsBoard:
    def test_overview_reuse_comparison_and_red_black(self):
        db = _session()
        high_p = _project(
            db, tenant_id=1, code="PJ260201001", name="高复用项目", contract=300000, cost=120000
        )
        low_p = _project(
            db, tenant_id=1, code="PJ260201002", name="低复用项目", contract=300000, cost=220000
        )
        late = _project(
            db,
            tenant_id=1,
            code="PJ260201003",
            name="迟到低复用",
            contract=100000,
            cost=90000,
        )
        late.actual_end_date = date(2026, 8, 1)
        db.add(late)

        star, star_ver = _module(db, tenant_id=1, name="明星模组", owner_id=1)
        bad, bad_ver = _module(db, tenant_id=1, name="高危模组", owner_id=2)
        star_ver.status = "RECOMMENDED"
        star.current_version_id = star_ver.id
        bad_ver.status = "RECOMMENDED"
        bad.current_version_id = bad_ver.id
        db.add(
            AiModuleCandidate(
                tenant_id=1,
                job_id="job-1",
                status="PENDING",
                support_count=2,
            )
        )
        db.commit()

        us = ModuleUsageService(db, 1)
        # 高复用项目：全部复用明星模组
        for _ in range(5):
            us.create_usage(
                {
                    "module_id": star.id,
                    "module_version_id": star_ver.id,
                    "project_id": high_p.id,
                }
            )
        # 低复用：1 复用 + 若干未关联模块用法
        us.create_usage(
            {
                "module_id": bad.id,
                "module_version_id": bad_ver.id,
                "project_id": low_p.id,
            }
        )
        for _ in range(4):
            us.create_usage({"project_id": low_p.id, "decision": "NON_REUSE"})
        us.create_usage({"project_id": late.id, "decision": "NON_REUSE"})
        us.create_usage({"project_id": late.id, "decision": "NON_REUSE"})

        link_svc = ModuleIssueLinkService(db, 1)
        link = link_svc.link_source(
            source_type="FIELD_ISSUE",
            source_id=9,
            module_id=bad.id,
            module_version_id=bad_ver.id,
            severity="HIGH",
        )
        link_svc.allocate_cost(
            issue_link_id=link.id,
            cost_source_type="REWORK",
            cost_source_id=1,
            canonical_cost_key="REWORK-1",
            ratio=Decimal("1"),
            amount=Decimal("15000"),
            post_acceptance=False,
        )
        link2 = link_svc.link_source(
            source_type="ECN",
            source_id=77,
            module_id=bad.id,
            module_version_id=bad_ver.id,
            severity="HIGH",
        )
        link_svc.allocate_cost(
            issue_link_id=link2.id,
            cost_source_type="WARRANTY",
            cost_source_id=2,
            canonical_cost_key="WARRANTY-2",
            ratio=Decimal("1"),
            amount=Decimal("8000"),
            post_acceptance=True,
        )

        analytics = ModuleAnalyticsService(db, 1)
        overview = analytics.overview()
        assert overview["asset_inventory"]["published_module_count"] == 2
        assert overview["asset_inventory"]["pending_candidate_count"] == 1
        assert overview["asset_inventory"]["active_reuse_rate"] > 0

        # 阈值默认 40%：高复用项目 reuse_rate=1，低复用=0.2
        cmp = analytics.reuse_comparison()
        assert cmp["high_reuse_project_count"] >= 1
        assert cmp["low_reuse_project_count"] >= 1
        assert cmp["high_reuse"]["avg_gross_margin_rate"] > cmp["low_reuse"]["avg_gross_margin_rate"]

        ranks = analytics.rankings()
        assert ranks["red_list"][0]["module_name"] == "明星模组"
        black = ranks["black_list"][0]
        assert black["module_name"] == "高危模组"
        assert black["pre_acceptance_loss"] == 15000.0
        assert black["post_acceptance_loss"] == 8000.0
        assert black["needs_upgrade"] is True

        # 多租户隔离：租户2 看板为空资产
        empty = ModuleAnalyticsService(db, 2).overview()
        assert empty["asset_inventory"]["published_module_count"] == 0


class TestIncentiveApiHelpers:
    def test_dedupe_key_idempotent_insert(self):
        db = _session()
        svc = ModuleIncentiveService(db, 1)
        a = svc._insert_ledger(
            engineer_id=1,
            score_type="CROSS_PROJECT_REUSE",
            points=Decimal("10"),
            module_id=1,
            module_version_id=1,
            source_project_id=2,
            source_ref_type="USAGE",
            source_ref_id=9,
            dedupe_key="REUSE:MODULE:1:PROJECT:2",
            event_at=None,
            remark="x",
        )
        b = svc._insert_ledger(
            engineer_id=1,
            score_type="CROSS_PROJECT_REUSE",
            points=Decimal("10"),
            module_id=1,
            module_version_id=1,
            source_project_id=2,
            source_ref_type="USAGE",
            source_ref_id=10,
            dedupe_key="REUSE:MODULE:1:PROJECT:2",
            event_at=None,
            remark="y",
        )
        assert a.id == b.id
        assert db.query(ModuleContributionLedger).count() == 1

    def test_non_reuse_decision_skips_points(self):
        db = _session()
        src = _project(db, tenant_id=1, code="PJ260301001", name="源")
        other = _project(db, tenant_id=1, code="PJ260301002", name="他项")
        mod, ver = _module(db, tenant_id=1, name="拒复用模组", owner_id=4, source_project_id=src.id)
        db.commit()
        ModuleUsageService(db, 1).create_usage(
            {
                "module_id": mod.id,
                "module_version_id": ver.id,
                "project_id": other.id,
                "decision": "NON_REUSE",
            }
        )
        assert (
            db.query(ModuleContributionLedger)
            .filter(ModuleContributionLedger.score_type == "CROSS_PROJECT_REUSE")
            .count()
            == 0
        )

    def test_merge_field_to_ecn_does_not_double_deduct(self):
        db = _session()
        mod, ver = _module(db, tenant_id=1, name="合并模组", owner_id=5)
        db.commit()
        svc = ModuleIssueLinkService(db, 1)
        svc.link_source(
            source_type="FIELD_ISSUE",
            source_id=21,
            module_id=mod.id,
            module_version_id=ver.id,
            severity="HIGH",
        )
        svc.merge_field_to_ecn(field_issue_id=21, ecn_id=88)
        rows = (
            db.query(ModuleContributionLedger)
            .filter(ModuleContributionLedger.score_type == "QUALITY_DEDUCT")
            .all()
        )
        assert len(rows) == 1
        assert rows[0].source_ref_type == "ISSUE_LINK"

    def test_csv_exports_beyond_list_page_cap(self):
        db = _session()
        svc = ModuleIncentiveService(db, 1)
        for i in range(12):
            svc._insert_ledger(
                engineer_id=1,
                score_type="PUBLISH",
                points=Decimal("1"),
                module_id=None,
                module_version_id=None,
                source_project_id=None,
                source_ref_type="VERSION",
                source_ref_id=i + 1,
                dedupe_key=f"PUBLISH:VERSION:{i + 1}",
                event_at=None,
                remark="bulk",
            )
        _, csv_text = svc.export_csv(period="year")
        assert csv_text.count("\n") >= 13

    def test_accounting_margin_normalized_to_fraction(self):
        db = _session()
        proj = _project(db, tenant_id=1, code="PJ260301003", name="毛利")
        analytics = ModuleAnalyticsService(db, 1)
        from unittest.mock import patch

        with patch(
            "app.services.project_profit_accounting.calculate_project_profit",
            return_value={"gross_margin_rate": 40.0},
        ):
            assert analytics._project_margin_rate(proj) == 0.4
