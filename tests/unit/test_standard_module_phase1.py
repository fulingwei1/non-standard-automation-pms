# -*- coding: utf-8 -*-
"""标准模块 Phase 1：租户隔离、版本生命周期、挖掘、成本、问题关联、兼容字段。"""

import os

os.environ.setdefault("DEBUG", "true")
os.environ.setdefault("STRICT_API_ROUTER", "false")
os.environ.setdefault("ENABLE_SCHEDULER", "false")
os.environ.setdefault("REDIS_URL", "")
os.environ.setdefault("SQLITE_DB_PATH", ":memory:")

import json
from decimal import Decimal
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.models.material import BomHeader, BomItem, Material
from app.models.project import Project
from app.models.standard_module import (
    AiModuleAsset,
    AiModuleAvlItem,
    AiModuleBomItem,
    AiModuleCandidate,
    AiModuleVersion,
    AiStandardModule,
    ModuleCostAllocation,
    ModuleIssueLink,
    ModuleUsage,
    ModuleUsageHistoryItem,
)
from app.services.standard_module.category import normalize_category
from app.services.standard_module.cost_service import ModuleCostService
from app.services.standard_module.extract_service import ModuleExtractService
from app.services.standard_module.issue_link_service import ModuleIssueLinkService
from app.services.standard_module.module_service import StandardModuleService
from app.services.standard_module.tenant import assert_same_tenant, ensure_module_tenant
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
        BomHeader.__table__,
        BomItem.__table__,
        Material.__table__,
        AiStandardModule.__table__,
        AiModuleVersion.__table__,
        AiModuleBomItem.__table__,
        AiModuleAvlItem.__table__,
        AiModuleAsset.__table__,
        AiModuleCandidate.__table__,
        ModuleUsage.__table__,
        ModuleUsageHistoryItem.__table__,
        ModuleIssueLink.__table__,
        ModuleCostAllocation.__table__,
    ):
        table.create(bind=engine, checkfirst=True)
    return sessionmaker(bind=engine)()


def _module_with_version(
    db,
    *,
    tenant_id: int,
    module_name: str,
    version_status: str,
    version_payload: dict,
    module_extra: dict | None = None,
) -> tuple[AiStandardModule, AiModuleVersion]:
    mod_kwargs = {
        "tenant_id": tenant_id,
        "module_name": module_name,
        "category": "机械",
        "source_count": 1,
    }
    if module_extra:
        mod_kwargs.update(module_extra)
    mod = AiStandardModule(**mod_kwargs)
    db.add(mod)
    db.flush()
    ver = AiModuleVersion(
        tenant_id=tenant_id,
        module_id=mod.id,
        version="v1.0",
        status=version_status,
        interface_spec_json=version_payload.get("interface_spec_json"),
        parameters_json=version_payload.get("parameters_json"),
        labor_json=version_payload.get("labor_json") or {"机械设计": {"first_design_hours": 1, "reuse_hours": 0}},
    )
    db.add(ver)
    db.flush()
    if version_status == "RECOMMENDED":
        mod.current_version_id = ver.id
    db.commit()
    db.refresh(mod)
    db.refresh(ver)
    return mod, ver


# ---------------------------------------------------------------------------
# 租户隔离
# ---------------------------------------------------------------------------


class TestCrossTenantIsolation:
    def test_list_modules_scoped_by_tenant(self):
        db = _session()
        db.add(
            AiStandardModule(
                tenant_id=1, module_name="A-模块", category="机械", source_count=1
            )
        )
        db.add(
            AiStandardModule(
                tenant_id=2, module_name="B-模块", category="电气", source_count=1
            )
        )
        db.commit()

        result = StandardModuleService(db, tenant_id=1).list_modules()
        names = {m["module_name"] for m in result["modules"]}
        assert names == {"A-模块"}
        assert result["total"] == 1

    def test_get_module_other_tenant_not_visible(self):
        db = _session()
        mod = AiStandardModule(
            tenant_id=2, module_name="隐藏模块", category="机械", source_count=0
        )
        db.add(mod)
        db.commit()

        svc = StandardModuleService(db, tenant_id=1)
        with pytest.raises(ValueError, match="不存在"):
            svc.get_module(mod.id)

    def test_ensure_module_tenant_rejects_wrong_tenant(self):
        db = _session()
        mod = AiStandardModule(
            tenant_id=99, module_name="跨租户", category="机械", source_count=0
        )
        db.add(mod)
        db.commit()

        with pytest.raises(HTTPException) as exc:
            ensure_module_tenant(db, mod.id, tenant_id=1)
        assert exc.value.status_code == 403

    def test_assert_same_tenant_helper(self):
        with pytest.raises(HTTPException) as exc:
            assert_same_tenant(2, 1)
        assert exc.value.status_code == 403

    def test_extract_writes_candidate_with_tenant_id(self):
        db = _session()
        project = Project(
            tenant_id=5,
            project_code="PJ-EX-001",
            project_name="挖掘项目",
            stage="S9",
            status="ST20",
            health="H1",
        )
        db.add(project)
        db.flush()
        bh = BomHeader(
            tenant_id=5,
            bom_no="BOM-EX-1",
            bom_name="测试BOM",
            project_id=project.id,
            status="RELEASED",
        )
        db.add(bh)
        db.flush()
        db.add(
            BomItem(
                tenant_id=5,
                bom_id=bh.id,
                item_no=1,
                material_code="EX-CODE-001",
                material_name="挖掘候选模块名",
                quantity=1,
                unit_price=100,
            )
        )
        db.commit()

        out = ModuleExtractService(db, tenant_id=5).extract(
            project_ids=[project.id], top_n=5
        )
        assert out["candidates"] >= 1
        cand = (
            db.query(AiModuleCandidate)
            .filter(AiModuleCandidate.tenant_id == 5)
            .first()
        )
        assert cand is not None
        assert cand.status == "PENDING"
        assert cand.tenant_id == 5
        wrong = (
            db.query(AiModuleCandidate)
            .filter(AiModuleCandidate.tenant_id != 5)
            .count()
        )
        assert wrong == 0


# ---------------------------------------------------------------------------
# Top20 挖掘不覆盖已发布版本
# ---------------------------------------------------------------------------


class TestExtractDoesNotOverwritePublished:
    def test_recommended_version_unchanged_candidate_pending(self):
        db = _session()
        published_spec = {"interface": "published-only", "revision": 3}
        mod, ver = _module_with_version(
            db,
            tenant_id=10,
            module_name="挖掘候选模块名",
            version_status="RECOMMENDED",
            version_payload={"interface_spec_json": published_spec},
        )
        original_params = ver.parameters_json

        project = Project(
            tenant_id=10,
            project_code="PJ-MINE-01",
            project_name="来源项目",
            stage="S9",
            status="ST20",
            health="H1",
        )
        db.add(project)
        db.flush()
        bh = BomHeader(
            tenant_id=10,
            bom_no="BOM-MINE",
            bom_name="来源BOM",
            project_id=project.id,
            status="RELEASED",
        )
        db.add(bh)
        db.flush()
        db.add(
            BomItem(
                tenant_id=10,
                bom_id=bh.id,
                item_no=1,
                material_code="EX-CODE-001",
                material_name="挖掘候选模块名",
                quantity=2,
                unit_price=50,
            )
        )
        db.commit()
        ver_id = ver.id

        ModuleExtractService(db, tenant_id=10).extract(project_ids=[project.id])

        db.refresh(ver)
        assert ver.interface_spec_json == published_spec
        assert ver.parameters_json == original_params
        assert ver.status == "RECOMMENDED"

        pending = (
            db.query(AiModuleCandidate)
            .filter(
                AiModuleCandidate.tenant_id == 10,
                AiModuleCandidate.status == "PENDING",
            )
            .all()
        )
        assert len(pending) >= 1
        db.refresh(mod)
        assert mod.current_version_id == ver_id


# ---------------------------------------------------------------------------
# 版本生命周期
# ---------------------------------------------------------------------------


class TestVersionLifecycle:
    def test_draft_submit_and_recommend_by_different_user(self):
        db = _session()
        mod, _ = _module_with_version(
            db,
            tenant_id=1,
            module_name="生命周期模块",
            version_status="DRAFT",
            version_payload={},
        )
        svc = ModuleVersionService(db, tenant_id=1)
        ver = svc.create_version(mod.id, version="v2.0", actor_id=1)
        submitted = svc.submit(ver.id, actor_id=10)
        assert submitted.status == "REVIEWED"
        assert submitted.submitted_by == 10

        approved = svc.transition(
            ver.id, target_status="RECOMMENDED", actor_id=20
        )
        assert approved.status == "RECOMMENDED"
        db.refresh(mod)
        assert mod.current_version_id == ver.id

    def test_reviewer_cannot_be_submitter(self):
        db = _session()
        mod, ver = _module_with_version(
            db,
            tenant_id=1,
            module_name="同人审核",
            version_status="DRAFT",
            version_payload={},
        )
        svc = ModuleVersionService(db, tenant_id=1)
        svc.submit(ver.id, actor_id=5)
        with pytest.raises(HTTPException) as exc:
            svc.transition(ver.id, target_status="RECOMMENDED", actor_id=5)
        assert exc.value.status_code == 403

    def test_cannot_submit_after_recommended(self):
        db = _session()
        _, ver = _module_with_version(
            db,
            tenant_id=1,
            module_name="已发布",
            version_status="RECOMMENDED",
            version_payload={"interface_spec_json": {"x": 1}},
        )
        svc = ModuleVersionService(db, tenant_id=1)
        with pytest.raises(HTTPException) as exc:
            svc.submit(ver.id, actor_id=1)
        assert exc.value.status_code == 400
        assert "草稿" in exc.value.detail

    def test_deprecated_sets_replacement_module(self):
        db = _session()
        mod_a, ver_a = _module_with_version(
            db,
            tenant_id=1,
            module_name="旧模块",
            version_status="RECOMMENDED",
            version_payload={},
        )
        mod_b = AiStandardModule(
            tenant_id=1,
            module_name="新模块",
            category="机械",
            source_count=0,
        )
        db.add(mod_b)
        db.commit()

        svc = ModuleVersionService(db, tenant_id=1)
        svc.transition(
            ver_a.id,
            target_status="DEPRECATED",
            actor_id=30,
            replacement_module_id=mod_b.id,
        )
        db.refresh(mod_a)
        assert mod_a.replacement_module_id == mod_b.id
        assert mod_a.current_version_id is None


# ---------------------------------------------------------------------------
# 成本定价
# ---------------------------------------------------------------------------


class TestModuleCostPricing:
    def test_no_price_pending_quote_not_zero_total(self):
        db = _session()
        mat = Material(
            tenant_id=1,
            material_code="M-ZERO",
            material_name="无价物料",
            last_price=0,
            standard_price=0,
        )
        db.add(mat)
        db.flush()
        mod, ver = _module_with_version(
            db,
            tenant_id=1,
            module_name="成本模块",
            version_status="DRAFT",
            version_payload={},
        )
        db.add(
            AiModuleBomItem(
                tenant_id=1,
                module_version_id=ver.id,
                line_no=1,
                material_id=mat.id,
                material_code=mat.material_code,
                quantity=Decimal("2"),
                is_optional=False,
            )
        )
        db.commit()

        snap = ModuleCostService(db, tenant_id=1).get_version_cost(ver.id)
        assert snap["price_status"] == "PENDING_QUOTE"
        assert snap["total_amount"] is None
        assert snap["pending_quote_lines"] >= 1
        assert snap["lines"][0]["unit_price"] is None

    def test_last_price_positive_yields_priced_total(self):
        db = _session()
        mat = Material(
            tenant_id=1,
            material_code="M-OK",
            material_name="有价物料",
            last_price=Decimal("12.5"),
            standard_price=0,
        )
        db.add(mat)
        db.flush()
        _, ver = _module_with_version(
            db,
            tenant_id=1,
            module_name="有价模块",
            version_status="DRAFT",
            version_payload={},
        )
        db.add(
            AiModuleBomItem(
                tenant_id=1,
                module_version_id=ver.id,
                line_no=1,
                material_id=mat.id,
                quantity=Decimal("4"),
                is_optional=False,
            )
        )
        db.commit()

        snap = ModuleCostService(db, tenant_id=1).get_version_cost(ver.id)
        assert snap["price_status"] == "OK"
        assert snap["total_amount"] == 50.0

    def test_mock_purchase_price_never_uses_zero(self):
        db = _session()
        mat = Material(
            tenant_id=1,
            material_code="M-PUR",
            material_name="采购价物料",
            last_price=0,
            standard_price=0,
        )
        db.add(mat)
        db.flush()
        _, ver = _module_with_version(
            db,
            tenant_id=1,
            module_name="采购模块",
            version_status="DRAFT",
            version_payload={},
        )
        db.add(
            AiModuleBomItem(
                tenant_id=1,
                module_version_id=ver.id,
                line_no=1,
                material_id=mat.id,
                quantity=Decimal("1"),
                is_optional=False,
            )
        )
        db.commit()

        svc = ModuleCostService(db, tenant_id=1)
        with patch.object(
            svc,
            "_latest_received_purchase_price",
            return_value={
                "unit_price": Decimal("99"),
                "source": "RECEIVED_PURCHASE",
                "price_date": "2026-01-01",
            },
        ):
            snap = svc.get_version_cost(ver.id)
        assert snap["total_amount"] == 99.0
        assert snap["lines"][0]["price_source"] == "RECEIVED_PURCHASE"


# ---------------------------------------------------------------------------
# ECN / 现场问题 / 成本分摊
# ---------------------------------------------------------------------------


class TestIssueLinkAndCostAllocation:
    def _link(self, db):
        mod, ver = _module_with_version(
            db,
            tenant_id=1,
            module_name="问题模块",
            version_status="RECOMMENDED",
            version_payload={},
        )
        svc = ModuleIssueLinkService(db, tenant_id=1)
        link = svc.link_source(
            source_type="FIELD_ISSUE",
            source_id=1001,
            module_id=mod.id,
            module_version_id=ver.id,
            symptom="异响",
        )
        return svc, link, mod, ver

    def test_link_source_creates_row(self):
        db = _session()
        svc, link, _, _ = self._link(db)
        assert link.source_type == "FIELD_ISSUE"
        assert link.status == "OPEN"
        listed = svc.list_links_for_module(link.module_id)
        assert len(listed) == 1

    def test_allocate_cost_duplicate_key_rejected(self):
        db = _session()
        svc, link, _, _ = self._link(db)
        svc.allocate_cost(
            issue_link_id=link.id,
            cost_source_type="PROJECT_COST",
            cost_source_id=1,
            canonical_cost_key="TRAVEL:1001",
            ratio=Decimal("0.5"),
            amount=Decimal("500"),
        )
        with pytest.raises(HTTPException) as exc:
            svc.allocate_cost(
                issue_link_id=link.id,
                cost_source_type="PROJECT_COST",
                cost_source_id=2,
                canonical_cost_key="TRAVEL:1001",
                ratio=Decimal("0.2"),
                amount=Decimal("200"),
            )
        assert "重复" in exc.value.detail

    def test_allocate_cost_ratio_sum_over_one_rejected(self):
        db = _session()
        svc, link, _, _ = self._link(db)
        svc.allocate_cost(
            issue_link_id=link.id,
            cost_source_type="PROJECT_COST",
            cost_source_id=1,
            canonical_cost_key="LABOR:A",
            ratio=Decimal("0.6"),
            amount=Decimal("600"),
        )
        with pytest.raises(HTTPException) as exc:
            svc.allocate_cost(
                issue_link_id=link.id,
                cost_source_type="PROJECT_COST",
                cost_source_id=2,
                canonical_cost_key="LABOR:B",
                ratio=Decimal("0.5"),
                amount=Decimal("500"),
            )
        assert "100%" in exc.value.detail or "不得超过" in exc.value.detail

    def test_post_acceptance_key_prefix(self):
        db = _session()
        svc, link, _, _ = self._link(db)
        row = svc.allocate_cost(
            issue_link_id=link.id,
            cost_source_type="PROJECT_COST",
            cost_source_id=9,
            canonical_cost_key="WARRANTY:9",
            ratio=Decimal("1"),
            amount=Decimal("100"),
            post_acceptance=True,
        )
        assert row.canonical_cost_key.startswith("POST_ACCEPTANCE:")

    def test_merge_field_to_ecn_avoids_duplicate_and_marks_merged(self):
        db = _session()
        svc, field_link, mod, ver = self._link(db)
        merged = svc.merge_field_to_ecn(field_issue_id=1001, ecn_id=2002)
        assert merged is not None
        assert merged.source_type == "ECN"
        assert merged.source_id == 2002

        db.refresh(field_link)
        assert field_link.status == "MERGED_TO_ECN"

        ecn_count = (
            db.query(ModuleIssueLink)
            .filter(
                ModuleIssueLink.source_type == "ECN",
                ModuleIssueLink.source_id == 2002,
                ModuleIssueLink.module_version_id == ver.id,
            )
            .count()
        )
        assert ecn_count == 1

        # 再次合并应更新同一条 ECN 链接而非新建
        svc.merge_field_to_ecn(field_issue_id=1001, ecn_id=2002)
        ecn_count_after = (
            db.query(ModuleIssueLink)
            .filter(
                ModuleIssueLink.source_type == "ECN",
                ModuleIssueLink.source_id == 2002,
                ModuleIssueLink.module_version_id == ver.id,
            )
            .count()
        )
        assert ecn_count_after == 1


# ---------------------------------------------------------------------------
# 旧 API 兼容 & 分类映射
# ---------------------------------------------------------------------------


class TestCompatAndCategory:
    def test_list_modules_compat_keys(self):
        db = _session()
        comps = [{"name": "气缸", "qty": 1}]
        db.add(
            AiStandardModule(
                tenant_id=1,
                module_name="兼容模块",
                category="机械",
                typical_components=json.dumps(comps, ensure_ascii=False),
                ref_cost=Decimal("123.45"),
                source_count=7,
            )
        )
        db.commit()

        row = StandardModuleService(db, 1).list_modules()["modules"][0]
        for key in (
            "module_name",
            "category",
            "components",
            "ref_cost",
            "source_count",
        ):
            assert key in row
        assert row["module_name"] == "兼容模块"
        assert row["components"] == comps
        assert row["ref_cost"] == 123.45
        assert row["source_count"] == 7

    @pytest.mark.parametrize(
        "raw,expected",
        [
            ("结构", "机械"),
            ("软件", "上位机"),
            ("电气", "电气"),
        ],
    )
    def test_normalize_category_aliases(self, raw, expected):
        assert normalize_category(raw) == expected