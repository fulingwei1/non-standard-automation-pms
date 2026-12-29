# -*- coding: utf-8 -*-
"""飞书消息通知集成单元测试。"""

from unittest.mock import MagicMock, patch

import pytest

from app.models.feishu_integration import FeishuTenantSettings
from app.services.feishu_integration.card_builder import (
    build_approval_todo_card,
    build_card_for_scenario,
)
from app.services.feishu_integration.masking import mask_secret, mask_webhook_url
from app.services.feishu_integration.sender import FeishuSenderService
from app.services.feishu_integration.settings_service import FeishuSettingsService


@pytest.fixture
def db_session():
    session = MagicMock()
    session.query.return_value.filter.return_value.first.return_value = None
    session.query.return_value.filter.return_value.count.return_value = 0
    return session


class TestFeishuMasking:
    def test_mask_secret_short(self):
        assert mask_secret("abc") == "****"

    def test_mask_secret_long(self):
        assert mask_secret("abcdefghijklmnop") == "abcd****mnop"

    def test_mask_webhook_url(self):
        masked = mask_webhook_url(
            "https://open.feishu.cn/open-apis/bot/v2/hook/abcdef-secret-token-xyz"
        )
        assert "****" in masked
        assert "abcdef-secret-token-xyz" not in masked
        assert masked.startswith("https://open.feishu.cn")


class TestFeishuSettings:
    def test_default_disabled(self, db_session):
        svc = FeishuSettingsService(db_session)
        settings = svc.get_or_default(1)
        assert settings.enabled is False
        assert settings.approval_todo_enabled is False
        assert not svc.is_scenario_enabled(1, "approval_todo")

    def test_public_dict_masks_secrets(self, db_session):
        row = FeishuTenantSettings(
            tenant_id=1,
            enabled=True,
            webhook_url="https://open.feishu.cn/open-apis/bot/v2/hook/super-secret-path-001",
            webhook_secret="mywebhooksecretvalue",
            app_secret="myappsecretvalue12",
            connection_mode="webhook",
        )
        svc = FeishuSettingsService(db_session)
        public = svc.to_public_dict(row)
        assert "super-secret-path-001" not in public["webhook_url"]
        assert public["webhook_secret"] == mask_secret("mywebhooksecretvalue")
        assert public["app_secret"] == mask_secret("myappsecretvalue12")
        assert public["webhook_secret_configured"] is True


class TestFeishuCards:
    def test_approval_card_structure(self):
        card = build_approval_todo_card(
            title="待审批",
            content="请处理",
            instance_id=12,
            link_url="/approvals/12",
        )
        assert card["msg_type"] == "interactive"
        assert card["card"]["header"]["title"]["content"] == "待审批"
        assert any(el.get("tag") == "action" for el in card["card"]["elements"])

    def test_all_scenarios_build(self):
        for scenario in (
            "approval_todo",
            "project_overdue",
            "acceptance_payment",
            "ipo_control",
        ):
            payload = build_card_for_scenario(
                scenario, {"title": "t", "content": "c", "message": "m"}
            )
            assert payload["msg_type"] == "interactive"


class TestFeishuSender:
    def test_skip_when_disabled(self, db_session):
        svc = FeishuSenderService(db_session)
        result = svc.send_scenario(1, "approval_todo", {"title": "x", "content": "y"})
        assert result["skipped"] is True
        assert result["reason"] in {"scenario_disabled", "disabled"}

    def test_dry_run_preview(self, db_session):
        settings = FeishuTenantSettings(
            tenant_id=7,
            enabled=True,
            approval_todo_enabled=True,
            webhook_url="https://open.feishu.cn/open-apis/bot/v2/hook/abc",
            connection_mode="webhook",
        )
        db_session.query.return_value.filter.return_value.first.return_value = settings

        with patch.object(FeishuSenderService, "_write_log", return_value=MagicMock(id=1)):
            svc = FeishuSenderService(db_session)
            result = svc.send_scenario(
                7,
                "approval_todo",
                {"title": "审批", "content": "请处理", "instance_id": 1},
                dry_run=True,
                force=True,
            )
        assert result["success"] is True
        assert result["dry_run"] is True
        assert result["payload"]["msg_type"] == "interactive"

    def test_mock_send_success(self, db_session):
        settings = FeishuTenantSettings(
            tenant_id=8,
            enabled=True,
            approval_todo_enabled=True,
            webhook_url="https://open.feishu.cn/open-apis/bot/v2/hook/abc",
            webhook_secret="secret12345678",
            connection_mode="webhook",
        )
        db_session.query.return_value.filter.return_value.first.return_value = settings

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"code": 0, "msg": "success"}

        with patch("app.services.feishu_integration.sender.requests") as req:
            req.post.return_value = mock_resp
            with patch.object(
                FeishuSenderService, "_write_log", return_value=MagicMock(id=9)
            ):
                svc = FeishuSenderService(db_session)
                result = svc.send_scenario(
                    8,
                    "approval_todo",
                    {"title": "审批", "content": "请处理"},
                    force=True,
                )
        assert result["success"] is True
        assert result["skipped"] is False
        assert result["dry_run"] is False
        req.post.assert_called()


class TestFeishuRouterNoDuplicate:
    def test_router_prefix_unique(self):
        from app.api.v1.endpoints.feishu_integration import router as r1
        from app.api.v1.endpoints.finance_voucher_export import router as r2

        assert r1.prefix != r2.prefix
        paths = {getattr(route, "path", None) for route in r1.routes}
        assert "/settings" in paths or any(
            "/settings" in (getattr(route, "path", "") or "") for route in r1.routes
        )
