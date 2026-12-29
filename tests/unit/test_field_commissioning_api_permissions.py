# -*- coding: utf-8 -*-
"""现场调试闭环 API 权限覆盖检查。"""

from pathlib import Path

from app.api.v1.endpoints.field_commissioning import router as field_router

ENDPOINT_DIR = (
    Path(__file__).resolve().parents[2] / "app/api/v1/endpoints/field_commissioning"
)


def test_field_commissioning_endpoints_require_permissions():
    """每个业务端点源码应挂 field_commissioning:* 权限，避免 AUTH_ONLY/NONE。"""
    codes = set()
    for path in ENDPOINT_DIR.glob("*.py"):
        if path.name == "__init__.py":
            continue
        text = path.read_text(encoding="utf-8")
        for line in text.splitlines():
            if "require_permission(" in line:
                start = line.find('require_permission("')
                if start >= 0:
                    code = line[start + len('require_permission("') :]
                    code = code.split('"', 1)[0]
                    if code.startswith("field_commissioning:"):
                        codes.add(code)

    assert "field_commissioning:read" in codes
    assert "field_commissioning:create" in codes
    assert "field_commissioning:update" in codes
    assert "field_commissioning:sign" in codes

    # 路由树上应挂载新闭环前缀
    paths = {getattr(r, "path", "") for r in field_router.routes}
    assert any("/field-commissioning/tasks" in p for p in paths)
    assert any("/field/tasks" in p for p in paths)
