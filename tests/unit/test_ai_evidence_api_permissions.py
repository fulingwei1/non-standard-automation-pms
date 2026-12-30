# -*- coding: utf-8 -*-
"""AI 证据 API 权限拦截冒烟（路由挂载 + require_permission 装饰）。"""

import ast
from pathlib import Path


ENDPOINT_FILE = (
    Path(__file__).resolve().parents[2]
    / "app"
    / "api"
    / "v1"
    / "endpoints"
    / "ai_evidence.py"
)


def test_all_ai_evidence_routes_have_permission_guard():
    source = ENDPOINT_FILE.read_text(encoding="utf-8")
    tree = ast.parse(source)
    # 收集带 decorator 的函数
    route_funcs = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            deco_names = []
            for d in node.decorator_list:
                if isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute):
                    deco_names.append(d.func.attr)
            if any(a in {"get", "post", "patch", "delete", "put"} for a in deco_names):
                route_funcs.append(node)

    assert route_funcs, "应至少有路由函数"
    for fn in route_funcs:
        src = ast.get_source_segment(source, fn) or ""
        assert "require_permission" in src or "finance:ai_evidence" in src, (
            f"路由 {fn.name} 缺少权限守卫"
        )


def test_permission_codes_present_in_init_data():
    init_file = (
        Path(__file__).resolve().parents[2]
        / "app"
        / "utils"
        / "init_permissions_data.py"
    )
    text = init_file.read_text(encoding="utf-8")
    for code in (
        "finance:ai_evidence:read",
        "finance:ai_evidence:write",
        "finance:ai_evidence:review",
    ):
        assert code in text
