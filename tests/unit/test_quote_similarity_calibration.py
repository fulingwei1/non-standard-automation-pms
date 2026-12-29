# -*- coding: utf-8 -*-
"""相似历史项目匹配与报价校准 — 单元测试。

覆盖：相似度匹配、成本偏差校准、漏项识别、多租户隔离、权限控制。
不修改全局 conftest。
"""
from __future__ import annotations

import uuid
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException

from app.modules.presale.services import quote_calibration_engine as engine
from app.modules.presale.services import quote_similarity_matching as matching


def _unique(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8].upper()}"


# ---------------------------------------------------------------------------
# 纯函数：相似度打分
# ---------------------------------------------------------------------------


def test_score_project_exact_equipment_and_industry():
    project = SimpleNamespace(
        product_category="FCT",
        project_type="销售",
        industry="汽车电子",
        tags="视觉,FCT",
        requirements="8工位双轴",
        description="",
        customer_id=1,
    )
    customer = SimpleNamespace(customer_type="OEM", customer_level="A")
    scores = matching.score_project(
        {
            "equipment_type": "FCT",
            "industry": "汽车电子",
            "customer_type": "OEM",
            "station_count": 8,
            "delivery_days": 90,
            "budget_min": 800000,
            "budget_max": 1200000,
        },
        project,
        customer,
        machine_count=2,
    )
    assert scores["equipment_score"] == 100.0
    assert scores["industry_score"] >= 80.0
    assert scores["total_score"] >= 60.0


def test_score_project_handles_missing_fields_with_neutral_defaults():
    project = SimpleNamespace(
        product_category=None,
        project_type=None,
        industry=None,
        tags=None,
        requirements=None,
        description=None,
        customer_id=None,
    )
    scores = matching.score_project({}, project, None, machine_count=0)
    assert scores["equipment_score"] == 50.0
    assert scores["customer_score"] == 50.0
    assert 40 <= scores["total_score"] <= 60


def test_classify_cost_bucket_keywords():
    assert matching.classify_cost_bucket("TRAVEL", "差旅", "现场调试") == "travel"
    assert matching.classify_cost_bucket("LABOR", "人工", "装配调试工时") == "assembly_debug"
    assert matching.classify_cost_bucket("OUTSOURCE", None, "外协加工") == "outsourcing"
    assert matching.classify_cost_bucket("OTHER", "质保准备金", None) == "warranty"


# ---------------------------------------------------------------------------
# 纯函数：漏项 / 偏低 / 毛利
# ---------------------------------------------------------------------------


def test_detect_missing_items_flags_common_required_costs():
    similar = [
        {
            "cost_breakdown": {
                "travel": 30000,
                "packaging": 12000,
                "warranty": 25000,
                "outsourcing": 80000,
                "assembly_debug": 90000,
                "material": 400000,
                "total": 637000,
            }
        },
        {
            "cost_breakdown": {
                "travel": 28000,
                "packaging": 10000,
                "warranty": 22000,
                "outsourcing": 70000,
                "assembly_debug": 85000,
                "material": 380000,
                "total": 595000,
            }
        },
    ]
    items = [
        {"item_name": "标准机台", "cost_category": "material", "qty": 1, "unit_price": 500000, "cost": 400000},
    ]
    missing = engine.detect_missing_items(items, similar, quote_total=500000)
    codes = {m["code"] for m in missing}
    assert "SITE_DEBUG_TRAVEL" in codes
    assert "PACKAGING_SHIPPING" in codes
    assert "WARRANTY_RESERVE" in codes


def test_detect_underpriced_when_below_historical_mean_by_15pct():
    similar = [
        {"cost_breakdown": {"material": 100000, "total": 100000}},
        {"cost_breakdown": {"material": 120000, "total": 120000}},
    ]
    items = [
        {
            "item_name": "物料包",
            "cost_category": "material",
            "item_type": "MATERIAL",
            "qty": 1,
            "unit_price": 50000,
            "cost": 50000,
        }
    ]
    warnings = engine.detect_underpriced(items, similar, threshold=0.15)
    assert any(w["key"] == "material" and w["gap_pct"] > 15 for w in warnings)


def test_predict_margin_bands_and_approval_floor():
    similar = [
        {"actual_margin_pct": 32},
        {"actual_margin_pct": 28},
        {"actual_margin_pct": 36},
    ]
    bands = engine.predict_margin_bands(
        total_price=1000000,
        cost_total=780000,
        similar=similar,
        project_level="A",
    )
    assert bands["approval_floor_pct"] == 35.0
    assert bands["quoted_margin_pct"] == 22.0
    assert bands["below_approval_floor"] is True
    assert bands["neutral_pct"] == 32.0


def test_run_local_calibration_works_without_llm():
    result = engine.run_local_calibration(
        items=[{"item_name": "机台", "cost_category": "material", "qty": 1, "cost": 100000, "unit_price": 150000}],
        similar=[
            {
                "actual_margin_pct": 30,
                "cost_breakdown": {
                    "material": 200000,
                    "travel": 20000,
                    "warranty": 15000,
                    "packaging": 8000,
                    "total": 243000,
                },
            }
        ],
        total_price=150000,
        cost_total=100000,
    )
    assert result["mode"] == "local"
    assert "missing_items" in result
    assert "margin_bands" in result
    assert result["risk_score"] >= 0


def test_try_ai_enrich_falls_back_when_no_key():
    local = engine.run_local_calibration([], [], 100000, 70000)
    with patch("app.services.ai_client_service.AIClientService") as mock_cls:
        mock_cls.return_value = SimpleNamespace(
            qwen_api_key="",
            openai_api_key="",
            zhipu_api_key="",
            kimi_api_key="",
        )
        enriched = engine.try_ai_enrich(local, {"x": 1})
    assert enriched["ai_available"] is False
    assert enriched["mode"] == "local"


# ---------------------------------------------------------------------------
# DB：相似项目检索 + 租户隔离
# ---------------------------------------------------------------------------


def _seed_completed_project(db, *, tenant_id, code, name, equipment, industry, contract, actual):
    from app.models.project import Project, ProjectCost
    from app.models.project.customer import Customer

    customer = Customer(
        tenant_id=tenant_id,
        customer_code=_unique("CUST"),
        customer_name=f"客户-{code}",
        customer_type="OEM",
        industry=industry,
        customer_level="A",
        status="ACTIVE",
    )
    db.add(customer)
    db.flush()
    project = Project(
        tenant_id=tenant_id,
        project_code=code,
        project_name=name,
        customer_id=customer.id,
        product_category=equipment,
        industry=industry,
        stage="S9",
        status="COMPLETED",
        is_active=True,
        is_archived=False,
        contract_amount=Decimal(str(contract)),
        budget_amount=Decimal(str(contract)),
        actual_cost=Decimal(str(actual)),
        tags="8工位",
    )
    db.add(project)
    db.flush()
    db.add(
        ProjectCost(
            tenant_id=tenant_id,
            project_id=project.id,
            cost_type="MATERIAL",
            cost_category="物料",
            amount=Decimal(str(actual * 0.6)),
            cost_basis="ACTUAL",
            description="物料",
        )
    )
    db.add(
        ProjectCost(
            tenant_id=tenant_id,
            project_id=project.id,
            cost_type="TRAVEL",
            cost_category="差旅",
            amount=Decimal(str(actual * 0.05)),
            cost_basis="ACTUAL",
            description="现场调试差旅",
        )
    )
    db.commit()
    return project


def test_find_similar_projects_tenant_isolation(db_session):
    from tests.conftest import _get_or_create_user

    user_a = _get_or_create_user(
        db_session,
        username=_unique("cal-a").lower(),
        password="test123",
        real_name="租户A",
        department="售前",
    )
    tenant_a = user_a.tenant_id
    assert tenant_a is not None

    # 另一租户
    from app.models.tenant import Tenant

    other = Tenant(
        tenant_code=_unique("t").lower(),
        tenant_name=_unique("T"),
        status="ACTIVE",
    )
    db_session.add(other)
    db_session.flush()

    _seed_completed_project(
        db_session,
        tenant_id=tenant_a,
        code=_unique("PJ"),
        name="本租户FCT项目",
        equipment="FCT",
        industry="汽车电子",
        contract=1000000,
        actual=700000,
    )
    _seed_completed_project(
        db_session,
        tenant_id=other.id,
        code=_unique("PJ"),
        name="外租户FCT项目",
        equipment="FCT",
        industry="汽车电子",
        contract=1000000,
        actual=700000,
    )

    results = matching.find_similar_projects(
        db_session,
        tenant_a,
        {"equipment_type": "FCT", "industry": "汽车电子"},
        top_n=10,
        min_similarity=10,
    )
    names = {r["project_name"] for r in results}
    assert "本租户FCT项目" in names
    assert "外租户FCT项目" not in names
    assert all(r["actual_cost_total"] >= 0 for r in results)


def test_service_requires_tenant_and_quote_permission(db_session):
    from app.modules.presale.services.quote_similarity_calibration_service import (
        QuoteSimilarityCalibrationService,
    )

    bare = SimpleNamespace(tenant_id=None, is_superuser=False, id=1)
    with pytest.raises(HTTPException) as exc:
        QuoteSimilarityCalibrationService(db_session, bare)
    assert exc.value.status_code == 403

    from tests.conftest import _get_or_create_user

    user = _get_or_create_user(
        db_session,
        username=_unique("cal-u").lower(),
        password="test123",
        real_name="报价用户",
        department="销售",
    )
    svc = QuoteSimilarityCalibrationService(db_session, user)

    with patch("app.core.security.check_sales_data_permission", return_value=False):
        fake_quote = SimpleNamespace(id=99999, tenant_id=user.tenant_id, owner_id=user.id)
        with patch.object(svc.db, "query") as q:
            q.return_value.options.return_value.filter.return_value.first.return_value = fake_quote
            with pytest.raises(HTTPException) as denied:
                svc.get_quote_for_user(99999)
            assert denied.value.status_code == 403


def test_api_calibrate_endpoint_permission_dependency_is_quote_read():
    from app.modules.presale.api.quotes import quote_similarity_calibration as api_mod

    route = next(
        r
        for r in api_mod.router.routes
        if getattr(r, "path", "") == "/quotes/calibrate"
    )
    dep_names = []
    for dep in route.dependant.dependencies:
        call = dep.call
        name = getattr(call, "__name__", "") or str(call)
        dep_names.append(name)
    assert any("permission" in n.lower() or "quote" in n.lower() for n in dep_names)


def test_apply_calibration_adds_missing_and_adjusts_underpriced():
    from app.modules.presale.services.quote_similarity_calibration_service import (
        QuoteSimilarityCalibrationService,
    )

    user = SimpleNamespace(tenant_id=1, is_superuser=True, id=1)
    svc = QuoteSimilarityCalibrationService(MagicMock(), user)
    calibration = {
        "missing_items": [
            {
                "code": "SITE_DEBUG_TRAVEL",
                "label": "现场调试差旅",
                "bucket": "travel",
                "suggested_amount": 20000,
            }
        ],
        "underpriced_warnings": [
            {
                "key": "material",
                "suggested_range": {"target": 150000},
            }
        ],
    }
    items = [
        {
            "item_name": "物料",
            "item_type": "MATERIAL",
            "cost_category": "material",
            "qty": 1,
            "unit_price": 80000,
            "cost": 80000,
        }
    ]
    result = svc.apply_calibration_suggestions(
        calibration=calibration,
        items=items,
        quote_id=None,
        add_missing_items=True,
        adjust_underpriced=True,
    )
    assert "SITE_DEBUG_TRAVEL" in result["added_missing_codes"]
    assert "material" in result["adjusted_keys"]
    assert any(i["item_name"] == "现场调试差旅" for i in result["items"])
