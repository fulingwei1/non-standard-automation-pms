# -*- coding: utf-8 -*-
"""立项预算基线 API：细粒度权限绑定门禁。"""

from pathlib import Path

import pytest

from scripts.audit_permission_coverage import extract_endpoints_from_file

ROOT = Path(__file__).resolve().parents[2]


def _by_function(rel_path: str) -> dict:
    endpoints = extract_endpoints_from_file(str(ROOT / rel_path))
    return {ep["function"]: ep for ep in endpoints}


@pytest.mark.api
def test_initiation_endpoints_have_fine_grained_permissions():
    """新接口必须绑定细粒度 budget:*，禁止调高基线绕过。"""
    by_function = _by_function("app/api/v1/endpoints/budget/initiation.py")
    assert by_function["get_presale_snapshot"]["perm_code"] == "budget:read"
    assert by_function["get_project_initiation_budget"]["perm_code"] == "budget:read"
    assert by_function["adjust_initiation_budget"]["perm_code"] == "budget:update"
    assert by_function["lock_initiation"]["perm_code"] == "budget:approve"
    assert all(ep["protection"] == "PERMISSION" for ep in by_function.values())


@pytest.mark.api
def test_quote_compare_keeps_cost_authorization():
    """三算对比仍走成本授权，不降权。"""
    by_function = _by_function(
        "app/api/v1/endpoints/cost_endpoints/quote_actual_compare.py"
    )
    assert by_function["compare_list"]["protection"] == "PERMISSION"
    assert by_function["compare_detail"]["protection"] == "PERMISSION"
