# -*- coding: utf-8 -*-
"""飞书消息通知配置与测试发送 API。"""

from typing import Any, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.common.query_filters import apply_pagination
from app.core import security
from app.models.feishu_integration import FeishuSendLog
from app.models.user import User
from app.schemas.common import ResponseModel
from app.schemas.feishu_integration import FeishuSettingsUpdate, FeishuTestSendRequest
from app.services.feishu_integration.card_builder import build_card_for_scenario
from app.services.feishu_integration.constants import SCENARIO_LABELS, SCENARIO_TEST
from app.services.feishu_integration.sender import FeishuSenderService
from app.services.feishu_integration.settings_service import FeishuSettingsService

router = APIRouter(prefix="/integrations/feishu", tags=["feishu-integration"])


def _tenant_id(user: User) -> int:
    if not user.tenant_id:
        from fastapi import HTTPException

        raise HTTPException(400, "当前用户缺少 tenant_id")
    return int(user.tenant_id)


@router.get("/settings", response_model=ResponseModel, summary="获取飞书通知配置（脱敏）")
def get_settings(
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("feishu:config")),
) -> Any:
    svc = FeishuSettingsService(db)
    settings = svc.get_or_default(_tenant_id(user))
    return ResponseModel(code=200, message="ok", data=svc.to_public_dict(settings))


@router.put("/settings", response_model=ResponseModel, summary="更新飞书通知配置")
def update_settings(
    body: FeishuSettingsUpdate,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("feishu:config")),
) -> Any:
    svc = FeishuSettingsService(db)
    row = svc.update(
        _tenant_id(user),
        body.model_dump(exclude_unset=True),
        operator_id=user.id,
    )
    return ResponseModel(code=200, message="已保存", data=svc.to_public_dict(row))


@router.get("/scenarios", response_model=ResponseModel, summary="场景列表")
def list_scenarios(
    user: User = Depends(security.require_permission("feishu:config")),
) -> Any:
    items = [
        {"key": k, "label": v}
        for k, v in SCENARIO_LABELS.items()
        if k != SCENARIO_TEST
    ]
    return ResponseModel(code=200, message="ok", data={"items": items})


@router.post("/preview-card", response_model=ResponseModel, summary="预览交互卡片")
def preview_card(
    body: FeishuTestSendRequest,
    user: User = Depends(security.require_permission("feishu:config")),
) -> Any:
    context = dict(body.context or {})
    if body.scenario == "test" and not context:
        context = {
            "title": "飞书通知测试",
            "content": "这是一张测试卡片预览，不会发送到外网。",
            "fields": [{"label": "租户", "value": str(user.tenant_id)}],
        }
    card = build_card_for_scenario(body.scenario, context)
    return ResponseModel(code=200, message="ok", data={"payload": card})


@router.post("/test-send", response_model=ResponseModel, summary="测试发送（支持 dry_run）")
def test_send(
    body: FeishuTestSendRequest,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("feishu:config")),
) -> Any:
    context = dict(body.context or {})
    if not context:
        context = {
            "title": "飞书通知测试",
            "content": "测试发送：若 dry_run=true 则仅生成预览不发外网。",
        }
    result = FeishuSenderService(db).send_scenario(
        _tenant_id(user),
        body.scenario or SCENARIO_TEST,
        context,
        dry_run=bool(body.dry_run),
        force=bool(body.force),
        triggered_by=user.id,
        source_type="test",
    )
    return ResponseModel(code=200, message="ok", data=result)


@router.get("/logs", response_model=ResponseModel, summary="发送日志（脱敏）")
def list_logs(
    scenario: Optional[str] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("feishu:config")),
) -> Any:
    q = db.query(FeishuSendLog).filter(FeishuSendLog.tenant_id == _tenant_id(user))
    if scenario:
        q = q.filter(FeishuSendLog.scenario == scenario)
    q = q.order_by(FeishuSendLog.id.desc())
    total = q.count()
    rows = apply_pagination(q, pagination.offset, pagination.limit).all()
    items = [
        {
            "id": r.id,
            "scenario": r.scenario,
            "channel": r.channel,
            "dry_run": r.dry_run,
            "success": r.success,
            "http_status": r.http_status,
            "response_code": r.response_code,
            "error_message": r.error_message,
            "title": r.title,
            "target_masked": r.target_masked,
            "retry_count": r.retry_count,
            "duration_ms": r.duration_ms,
            "created_at": r.created_at,
            "sent_at": r.sent_at,
        }
        for r in rows
    ]
    return ResponseModel(
        code=200,
        message="ok",
        data={"items": items, "total": total},
    )
