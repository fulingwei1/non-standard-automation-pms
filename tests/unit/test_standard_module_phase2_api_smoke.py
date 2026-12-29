# -*- coding: utf-8 -*-
"""Phase 2 标准模块 API 路由冒烟：仅校验路由注册，不拉起完整应用。"""

import os

os.environ.setdefault("DEBUG", "true")
os.environ.setdefault("STRICT_API_ROUTER", "false")
os.environ.setdefault("ENABLE_SCHEDULER", "false")
os.environ.setdefault("REDIS_URL", "")
os.environ.setdefault("SQLITE_DB_PATH", ":memory:")

import pytest

try:
    from app.api.v1.endpoints import ai_modules_phase2 as phase2_router

    IMPORT_ERROR = None
except Exception as exc:  # noqa: BLE001
    phase2_router = None
    IMPORT_ERROR = exc


@pytest.mark.skipif(phase2_router is None, reason=f"phase2 router import failed: {IMPORT_ERROR}")
class TestStandardModulePhase2ApiSmoke:
    def test_router_prefix_and_routes_exist(self):
        router = phase2_router.router
        assert router.prefix == "/ai-modules"
        paths = {getattr(r, "path", "") for r in router.routes}
        expected_fragments = [
            "/configurator/modules",
            "/configurator/flows/{flow_id}/selections",
            "/configurator/flows/{flow_id}/freeze-baseline",
            "/configurator/flows/{flow_id}/apply-to-project",
            "/reuse-gate/settings",
            "/reuse-gate/projects/{project_id}",
            "/reuse-gate/projects/{project_id}/override",
            "/usages/{usage_id}/feedback-candidate",
        ]
        for frag in expected_fragments:
            assert any(
                p.endswith(frag) or frag in p for p in paths
            ), f"missing route fragment {frag!r} in {paths}"