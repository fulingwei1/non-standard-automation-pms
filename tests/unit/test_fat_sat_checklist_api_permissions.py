# -*- coding: utf-8 -*-
"""FAT/SAT 点检 API 路由与权限依赖冒烟测试。"""

import ast
from pathlib import Path

from app.api.v1.endpoints.fat_sat_checklist import router as fat_sat_router

ENDPOINT_DIR = Path(__file__).resolve().parents[2] / "app/api/v1/endpoints/fat_sat_checklist"


def test_router_exposes_expected_paths():
    paths = {route.path for route in fat_sat_router.routes}
    assert "/fat-sat-checklist/templates" in paths
    assert "/fat-sat-checklist/runs" in paths
    assert "/fat-sat-checklist/defects" in paths
    assert "/fat-sat-checklist/gate/shipment/{project_id}" in paths
    assert "/fat-sat-checklist/gate/final/{project_id}" in paths
    assert "/fat-sat-checklist/runs/{run_id}/sign/internal" in paths
    assert "/fat-sat-checklist/runs/{run_id}/sign/customer" in paths


def test_endpoints_declare_permission_dependencies():
    """每个业务端点源码应挂 fat_sat_checklist:* 权限，避免 AUTH_ONLY/NONE。"""
    permission_hits = []
    for path in ENDPOINT_DIR.glob("*.py"):
        if path.name == "__init__.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if isinstance(func, ast.Attribute) and func.attr == "require_permission":
                if node.args and isinstance(node.args[0], ast.Constant):
                    code = node.args[0].value
                    if isinstance(code, str) and code.startswith("fat_sat_checklist:"):
                        permission_hits.append((path.name, code))
    codes = {code for _, code in permission_hits}
    assert "fat_sat_checklist:read" in codes
    assert "fat_sat_checklist:manage" in codes
    assert "fat_sat_checklist:sign" in codes
    assert "fat_sat_checklist:create" in codes
    assert "fat_sat_checklist:update" in codes
    assert len(permission_hits) >= 10
