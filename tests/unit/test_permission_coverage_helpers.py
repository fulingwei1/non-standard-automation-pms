# -*- coding: utf-8 -*-
"""权限覆盖审计应识别 helper Depends 与导入别名中的鉴权。"""

from pathlib import Path

from scripts.audit_permission_coverage import extract_endpoints_from_file

ROOT = Path(__file__).resolve().parents[2]


def _by_function(rel_path: str) -> dict:
    endpoints = extract_endpoints_from_file(str(ROOT / rel_path))
    return {ep["function"]: ep for ep in endpoints}


def test_local_service_helper_counts_as_permission():
    endpoints = extract_endpoints_from_file(
        str(ROOT / "app/api/v1/endpoints/rd_cost_isolation.py")
    )
    assert endpoints
    assert all(ep["protection"] == "PERMISSION" for ep in endpoints)
    assert endpoints[0]["perm_code"] == "rd_project:read"


def test_imported_read_user_alias_counts_as_permission():
    by_function = _by_function("app/api/v1/endpoints/shipped_goods_audit/ledgers.py")
    assert by_function["get_summary"]["protection"] == "PERMISSION"
    assert by_function["get_summary"]["perm_code"] == "shipped_goods_audit:read"


def test_actor_writer_helpers_count_as_permission():
    by_function = _by_function("app/api/v1/endpoints/ap_three_way_match.py")
    assert by_function["get_dashboard"]["protection"] == "PERMISSION"
    assert by_function["get_dashboard"]["perm_code"] == "ap_three_way_match:read"
    assert by_function["put_config"]["protection"] == "PERMISSION"
    assert by_function["put_config"]["perm_code"] == "ap_three_way_match:write"


def test_public_health_without_helper_stays_none():
    by_function = _by_function("app/api/v1/endpoints/related_party_control.py")
    assert by_function["health"]["protection"] == "NONE"
