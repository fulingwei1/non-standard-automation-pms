# -*- coding: utf-8 -*-
"""飞书消息发送引擎：同步安全调用、指数退避重试、发送日志。"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import time
from datetime import datetime
from typing import Any, Dict, Optional
from urllib.parse import quote_plus

from sqlalchemy.orm import Session

from app.models.feishu_integration import FeishuSendLog, FeishuTenantSettings
from app.services.feishu_integration.card_builder import build_card_for_scenario
from app.services.feishu_integration.constants import (
    BACKOFF_BASE_SECONDS,
    CONNECTION_APP,
    CONNECTION_WEBHOOK,
    DEFAULT_TIMEOUT_SECONDS,
    MAX_RETRIES,
    SCENARIO_TEST,
)
from app.services.feishu_integration.masking import (
    mask_webhook_url,
    scrub_payload_for_log,
)
from app.services.feishu_integration.settings_service import FeishuSettingsService

logger = logging.getLogger(__name__)

try:
    import requests
except ImportError:  # pragma: no cover
    requests = None


def _gen_sign(secret: str, timestamp: int) -> str:
    """飞书自定义机器人加签。"""
    string_to_sign = f"{timestamp}\n{secret}"
    hmac_code = hmac.new(
        string_to_sign.encode("utf-8"), digestmod=hashlib.sha256
    ).digest()
    return base64.b64encode(hmac_code).decode("utf-8")


class FeishuSenderService:
    """统一发送入口。未启用/未配置时静默跳过，不抛异常阻塞主业务。"""

    def __init__(self, db: Session):
        self.db = db
        self.settings_svc = FeishuSettingsService(db)

    def send_scenario(
        self,
        tenant_id: Optional[int],
        scenario: str,
        context: Optional[Dict[str, Any]] = None,
        *,
        dry_run: bool = False,
        force: bool = False,
        triggered_by: Optional[int] = None,
        source_type: Optional[str] = None,
        source_id: Optional[Any] = None,
    ) -> Dict[str, Any]:
        context = dict(context or {})
        settings = self.settings_svc.get_or_default(tenant_id)

        if tenant_id is None:
            return self._skip("missing_tenant", scenario, dry_run=dry_run)

        if not force and scenario != SCENARIO_TEST:
            if not self.settings_svc.is_scenario_enabled(tenant_id, scenario):
                return self._skip("scenario_disabled", scenario, dry_run=dry_run)

        if not force and not settings.enabled and scenario != SCENARIO_TEST:
            return self._skip("disabled", scenario, dry_run=dry_run)

        if not self.settings_svc.is_configured(settings) and not dry_run:
            return self._skip("not_configured", scenario, dry_run=dry_run)

        # 补全跳转链接
        link_url = context.get("link_url")
        if link_url and settings.link_base_url and link_url.startswith("/"):
            context["link_url"] = settings.link_base_url.rstrip("/") + link_url

        card_payload = build_card_for_scenario(scenario, context)
        return self._deliver(
            settings=settings,
            scenario=scenario,
            payload=card_payload,
            dry_run=dry_run,
            triggered_by=triggered_by,
            source_type=source_type,
            source_id=str(source_id) if source_id is not None else None,
            title=context.get("title")
            or card_payload.get("card", {}).get("header", {}).get("title", {}).get(
                "content"
            ),
        )

    def _deliver(
        self,
        *,
        settings: FeishuTenantSettings,
        scenario: str,
        payload: Dict[str, Any],
        dry_run: bool,
        triggered_by: Optional[int],
        source_type: Optional[str],
        source_id: Optional[str],
        title: Optional[str],
    ) -> Dict[str, Any]:
        channel = settings.connection_mode or CONNECTION_WEBHOOK
        target_masked = (
            mask_webhook_url(settings.webhook_url)
            if channel == CONNECTION_WEBHOOK
            else f"app:{settings.app_id or ''}"
        )
        safe_preview = scrub_payload_for_log(payload)

        if dry_run:
            log = self._write_log(
                tenant_id=settings.tenant_id,
                scenario=scenario,
                channel=channel,
                dry_run=True,
                success=True,
                http_status=None,
                response_code="DRY_RUN",
                error_message=None,
                title=title,
                payload_preview=json.dumps(safe_preview, ensure_ascii=False),
                target_masked=target_masked,
                retry_count=0,
                duration_ms=0,
                triggered_by=triggered_by,
                source_type=source_type,
                source_id=source_id,
            )
            return {
                "success": True,
                "skipped": False,
                "dry_run": True,
                "scenario": scenario,
                "payload": payload,
                "log_id": log.id if log else None,
            }

        if requests is None:
            return self._fail_result(
                settings,
                scenario,
                channel,
                target_masked,
                title,
                safe_preview,
                "requests_not_installed",
                triggered_by,
                source_type,
                source_id,
            )

        started = time.time()
        last_error = None
        http_status = None
        response_code = None
        retry_count = 0

        for attempt in range(MAX_RETRIES):
            retry_count = attempt
            try:
                if channel == CONNECTION_APP:
                    http_status, response_code, body = self._send_via_app(
                        settings, payload
                    )
                else:
                    http_status, response_code, body = self._send_via_webhook(
                        settings, payload
                    )
                ok = http_status == 200 and str(response_code) in ("0", "ok", "None", "")
                # 飞书 webhook 成功通常 code=0
                if http_status == 200 and (
                    response_code in (0, "0", None) or body.get("StatusCode") == 0
                ):
                    ok = True
                if ok:
                    duration_ms = int((time.time() - started) * 1000)
                    log = self._write_log(
                        tenant_id=settings.tenant_id,
                        scenario=scenario,
                        channel=channel,
                        dry_run=False,
                        success=True,
                        http_status=http_status,
                        response_code=str(response_code) if response_code is not None else "0",
                        error_message=None,
                        title=title,
                        payload_preview=json.dumps(safe_preview, ensure_ascii=False)[
                            :4000
                        ],
                        target_masked=target_masked,
                        retry_count=retry_count,
                        duration_ms=duration_ms,
                        triggered_by=triggered_by,
                        source_type=source_type,
                        source_id=source_id,
                        sent_at=datetime.now(),
                    )
                    return {
                        "success": True,
                        "skipped": False,
                        "dry_run": False,
                        "scenario": scenario,
                        "http_status": http_status,
                        "response_code": response_code,
                        "retry_count": retry_count,
                        "log_id": log.id if log else None,
                    }
                last_error = f"http={http_status} code={response_code} body={body}"
            except Exception as exc:  # noqa: BLE001 - 网络异常需吞掉并重试
                last_error = str(exc)
                logger.warning("飞书发送失败 attempt=%s: %s", attempt + 1, exc)

            if attempt < MAX_RETRIES - 1:
                time.sleep(BACKOFF_BASE_SECONDS * (2**attempt))

        duration_ms = int((time.time() - started) * 1000)
        log = self._write_log(
            tenant_id=settings.tenant_id,
            scenario=scenario,
            channel=channel,
            dry_run=False,
            success=False,
            http_status=http_status,
            response_code=str(response_code) if response_code is not None else None,
            error_message=(last_error or "send_failed")[:500],
            title=title,
            payload_preview=json.dumps(safe_preview, ensure_ascii=False)[:4000],
            target_masked=target_masked,
            retry_count=retry_count,
            duration_ms=duration_ms,
            triggered_by=triggered_by,
            source_type=source_type,
            source_id=source_id,
        )
        return {
            "success": False,
            "skipped": False,
            "dry_run": False,
            "scenario": scenario,
            "error": last_error,
            "http_status": http_status,
            "retry_count": retry_count,
            "log_id": log.id if log else None,
        }

    def _send_via_webhook(
        self, settings: FeishuTenantSettings, payload: Dict[str, Any]
    ):
        body = dict(payload)
        if settings.webhook_secret:
            ts = int(time.time())
            body["timestamp"] = str(ts)
            body["sign"] = _gen_sign(settings.webhook_secret, ts)
        resp = requests.post(
            settings.webhook_url,
            json=body,
            timeout=DEFAULT_TIMEOUT_SECONDS,
        )
        try:
            data = resp.json()
        except Exception:
            data = {"raw": resp.text[:200]}
        code = data.get("code", data.get("StatusCode"))
        return resp.status_code, code, data if isinstance(data, dict) else {"raw": data}

    def _send_via_app(self, settings: FeishuTenantSettings, payload: Dict[str, Any]):
        """自建应用：先取 tenant_access_token，再发消息。"""
        token_resp = requests.post(
            "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
            json={"app_id": settings.app_id, "app_secret": settings.app_secret},
            timeout=DEFAULT_TIMEOUT_SECONDS,
        )
        token_data = token_resp.json() if token_resp.content else {}
        token = token_data.get("tenant_access_token")
        if not token:
            return token_resp.status_code, token_data.get("code"), token_data

        receive_id = settings.default_receive_id
        receive_id_type = settings.default_receive_id_type or "chat_id"
        if not receive_id:
            return 400, "missing_receive_id", {"msg": "未配置 default_receive_id"}

        card = payload.get("card") or payload
        msg_resp = requests.post(
            f"https://open.feishu.cn/open-apis/im/v1/messages"
            f"?receive_id_type={quote_plus(receive_id_type)}",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "receive_id": receive_id,
                "msg_type": "interactive",
                "content": json.dumps(card, ensure_ascii=False),
            },
            timeout=DEFAULT_TIMEOUT_SECONDS,
        )
        try:
            data = msg_resp.json()
        except Exception:
            data = {"raw": msg_resp.text[:200]}
        return msg_resp.status_code, data.get("code"), data if isinstance(data, dict) else {}

    def _write_log(self, **kwargs) -> Optional[FeishuSendLog]:
        try:
            log = FeishuSendLog(**kwargs)
            self.db.add(log)
            self.db.commit()
            self.db.refresh(log)
            return log
        except Exception as exc:  # noqa: BLE001
            logger.warning("飞书发送日志写入失败: %s", exc)
            try:
                self.db.rollback()
            except Exception:
                pass
            return None

    def _skip(self, reason: str, scenario: str, dry_run: bool = False) -> Dict[str, Any]:
        return {
            "success": True,
            "skipped": True,
            "reason": reason,
            "scenario": scenario,
            "dry_run": dry_run,
        }

    def _fail_result(
        self,
        settings,
        scenario,
        channel,
        target_masked,
        title,
        safe_preview,
        error,
        triggered_by,
        source_type,
        source_id,
    ):
        log = self._write_log(
            tenant_id=settings.tenant_id,
            scenario=scenario,
            channel=channel,
            dry_run=False,
            success=False,
            http_status=None,
            response_code=None,
            error_message=error,
            title=title,
            payload_preview=json.dumps(safe_preview, ensure_ascii=False)[:4000],
            target_masked=target_masked,
            retry_count=0,
            duration_ms=0,
            triggered_by=triggered_by,
            source_type=source_type,
            source_id=source_id,
        )
        return {
            "success": False,
            "skipped": False,
            "error": error,
            "scenario": scenario,
            "log_id": log.id if log else None,
        }
