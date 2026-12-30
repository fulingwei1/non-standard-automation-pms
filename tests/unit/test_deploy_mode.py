# -*- coding: utf-8 -*-
"""部署模式配置与公开 runtime-config 接口测试。"""

import os

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.deploy_mode import (
    DEFAULT_BRAND_FULL,
    DEFAULT_BRAND_IPO_STANDALONE,
    DEPLOY_MODE_FULL,
    DEPLOY_MODE_IPO_STANDALONE,
    IPO_STANDALONE_DEFAULT_ROUTE,
    IPO_STANDALONE_MODULES,
    build_runtime_config,
    normalize_deploy_mode,
    resolve_brand_name,
)


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch):
    for key in list(os.environ):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    monkeypatch.setenv("DEBUG", "true")


class TestDeployModeHelpers:
    def test_normalize_unknown_falls_back_to_full(self):
        assert normalize_deploy_mode("weird") == DEPLOY_MODE_FULL
        assert normalize_deploy_mode(None) == DEPLOY_MODE_FULL
        assert normalize_deploy_mode("IPO_STANDALONE") == DEPLOY_MODE_IPO_STANDALONE

    def test_resolve_brand_defaults(self):
        assert (
            resolve_brand_name(DEPLOY_MODE_IPO_STANDALONE)
            == DEFAULT_BRAND_IPO_STANDALONE
        )
        assert resolve_brand_name(DEPLOY_MODE_FULL) == DEFAULT_BRAND_FULL
        assert (
            resolve_brand_name(DEPLOY_MODE_IPO_STANDALONE, brand_name="自定义品牌")
            == "自定义品牌"
        )

    def test_build_runtime_config_full(self):
        settings = Settings(APP_DEPLOY_MODE="full", DEBUG=True)
        cfg = build_runtime_config(settings)
        assert cfg["deploy_mode"] == DEPLOY_MODE_FULL
        assert cfg["default_route"] == "/"
        assert cfg["enabled_modules"] == []
        assert cfg["brand_name"] == DEFAULT_BRAND_FULL

    def test_build_runtime_config_ipo_standalone(self):
        settings = Settings(APP_DEPLOY_MODE="ipo_standalone", DEBUG=True)
        cfg = build_runtime_config(settings)
        assert cfg["deploy_mode"] == DEPLOY_MODE_IPO_STANDALONE
        assert cfg["default_route"] == IPO_STANDALONE_DEFAULT_ROUTE
        assert cfg["brand_name"] == DEFAULT_BRAND_IPO_STANDALONE
        paths = {m["path"] for m in cfg["enabled_modules"]}
        assert "/finance/ipo-workpaper-hub" in paths
        assert "/finance/erp-connector" in paths
        assert "/system/external-audit-access" in paths
        assert len(cfg["enabled_modules"]) == len(IPO_STANDALONE_MODULES)


class TestSettingsDeployMode:
    def test_default_is_full(self):
        settings = Settings(DEBUG=True)
        assert settings.APP_DEPLOY_MODE == DEPLOY_MODE_FULL
        assert settings.APP_BRAND_NAME is None

    def test_env_override_ipo_standalone(self, monkeypatch):
        monkeypatch.setenv("APP_DEPLOY_MODE", "ipo_standalone")
        monkeypatch.setenv("APP_BRAND_NAME", "测试品牌")
        settings = Settings(DEBUG=True)
        assert settings.APP_DEPLOY_MODE == DEPLOY_MODE_IPO_STANDALONE
        assert settings.APP_BRAND_NAME == "测试品牌"

    def test_empty_brand_becomes_none(self):
        settings = Settings(APP_BRAND_NAME="  ", DEBUG=True)
        assert settings.APP_BRAND_NAME is None


class TestRuntimeConfigEndpoint:
    def test_runtime_config_public_full(self, monkeypatch):
        monkeypatch.setenv("APP_DEPLOY_MODE", "full")
        # 延迟导入，确保环境变量已注入后再加载 settings 相关模块
        from app.core import config as config_mod

        monkeypatch.setattr(
            config_mod,
            "settings",
            Settings(APP_DEPLOY_MODE="full", DEBUG=True),
        )
        from app import main as main_mod

        monkeypatch.setattr(
            main_mod,
            "settings",
            Settings(APP_DEPLOY_MODE="full", DEBUG=True),
        )
        client = TestClient(main_mod.app)
        resp = client.get("/api/runtime-config")
        assert resp.status_code == 200
        data = resp.json()
        assert data["deploy_mode"] == "full"
        assert data["default_route"] == "/"
        assert data["enabled_modules"] == []

    def test_runtime_config_public_ipo_standalone(self, monkeypatch):
        from app.core import config as config_mod
        from app import main as main_mod

        standalone = Settings(APP_DEPLOY_MODE="ipo_standalone", DEBUG=True)
        monkeypatch.setattr(config_mod, "settings", standalone)
        monkeypatch.setattr(main_mod, "settings", standalone)
        client = TestClient(main_mod.app)
        resp = client.get("/api/runtime-config")
        assert resp.status_code == 200
        data = resp.json()
        assert data["deploy_mode"] == "ipo_standalone"
        assert data["brand_name"] == DEFAULT_BRAND_IPO_STANDALONE
        assert data["default_route"] == IPO_STANDALONE_DEFAULT_ROUTE
        assert any(
            m["path"] == "/finance/ipo-workpaper-hub" for m in data["enabled_modules"]
        )
