# -*- coding: utf-8 -*-
"""MISC-04 legacy best_practice endpoint guardrails."""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
LEGACY_SOURCE = ROOT / "app" / "api" / "v1" / "endpoints" / "best_practice.py"
API_SOURCE = ROOT / "app" / "api" / "v1" / "api.py"
PROJECTS_INIT_SOURCE = ROOT / "app" / "api" / "v1" / "endpoints" / "projects" / "__init__.py"
SERVICE_SOURCE = ROOT / "app" / "services" / "best_practice_service.py"

LEGACY_WRITE_METHODS = (
    "abc_classification",
    "shortage_escalation",
    "set_kitting_targets",
    "supplier_reclassify",
)


def test_legacy_best_practice_http_module_is_removed():
    """旧写接口文件已删除，避免未挂权限的历史路由重新暴露。"""
    assert not LEGACY_SOURCE.exists()


def test_legacy_best_practice_service_methods_remain_internal():
    service_source = SERVICE_SOURCE.read_text(encoding="utf-8")
    for method_name in LEGACY_WRITE_METHODS:
        assert f"def {method_name}(" in service_source


def test_legacy_best_practice_module_is_not_mounted_in_main_router():
    api_source = API_SOURCE.read_text(encoding="utf-8")

    assert "app.api.v1.endpoints.best_practice" not in api_source
    assert "best_practice.material_router" not in api_source
    assert "best_practice.supplier_router" not in api_source
    assert "best_practice.project_router" not in api_source


def test_real_project_best_practices_route_stays_mounted():
    projects_source = PROJECTS_INIT_SOURCE.read_text(encoding="utf-8")

    assert "ext_best_practices" in projects_source
    assert "router.include_router(ext_best_practices.router" in projects_source
