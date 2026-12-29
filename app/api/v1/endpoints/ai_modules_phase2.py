# -*- coding: utf-8 -*-
"""标准模块库 Phase 2：售前配置器 + 复用门禁。"""

from typing import Any, Optional

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import get_pagination_query
from app.core import security
from app.models.user import User
from app.schemas.common import ResponseModel
from app.schemas.standard_module import (
    ApplyBaselineToProjectRequest,
    ConfiguratorSelectionPatch,
    ConfiguratorSelectionRequest,
    ReuseGateSettingsUpdate,
    ReuseOverrideRequest,
)
from app.services.standard_module.configurator_service import PresaleConfiguratorService
from app.services.standard_module.feedback_service import ModuleFeedbackService
from app.services.standard_module.reuse_gate_service import ReuseGateService
from app.services.standard_module.tenant import require_tenant_id
from app.services.standard_module.usage_service import ModuleUsageService

router = APIRouter(prefix="/ai-modules", tags=["AI标准模块库"])


def _configurator(db: Session, user: User) -> PresaleConfiguratorService:
    return PresaleConfiguratorService(db, require_tenant_id(user))


def _reuse_gate(db: Session, user: User) -> ReuseGateService:
    return ReuseGateService(db, require_tenant_id(user))


@router.get(
    "/configurator/modules",
    response_model=ResponseModel,
    summary="配置器：检索已发布标准模块",
)
def configurator_search_modules(
    category: Optional[str] = Query(None),
    industry: Optional[str] = Query(None),
    keyword: Optional[str] = Query(None),
    pagination=Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("presale_configurator:read")),
) -> Any:
    data = _configurator(db, current_user).search_published_modules(
        category=category,
        industry=industry,
        keyword=keyword,
        pagination=pagination,
    )
    return ResponseModel(code=200, message="ok", data=data)


@router.get(
    "/configurator/flows/{flow_id}/selections",
    response_model=ResponseModel,
    summary="配置器：工位选型列表",
)
def configurator_list_selections(
    flow_id: int = Path(..., description="售前流程ID"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("presale_configurator:read")),
) -> Any:
    data = _configurator(db, current_user).list_selections(flow_id)
    return ResponseModel(code=200, message="ok", data=data)


@router.post(
    "/configurator/flows/{flow_id}/selections",
    response_model=ResponseModel,
    summary="配置器：新增或覆盖工位选型",
)
def configurator_upsert_selection(
    flow_id: int,
    body: ConfiguratorSelectionRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("presale_configurator:write")),
) -> Any:
    data = _configurator(db, current_user).upsert_selection(
        flow_id, body.model_dump(exclude_none=True), current_user.id
    )
    return ResponseModel(code=200, message="选型已保存", data=data)


@router.patch(
    "/configurator/selections/{usage_id}",
    response_model=ResponseModel,
    summary="配置器：更新选型",
)
def configurator_patch_selection(
    usage_id: int,
    body: ConfiguratorSelectionPatch,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("presale_configurator:write")),
) -> Any:
    data = _configurator(db, current_user).update_selection(
        usage_id, body.model_dump(exclude_none=True)
    )
    return ResponseModel(code=200, message="选型已更新", data=data)


@router.delete(
    "/configurator/selections/{usage_id}",
    response_model=ResponseModel,
    summary="配置器：删除选型",
)
def configurator_delete_selection(
    usage_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("presale_configurator:write")),
) -> Any:
    _configurator(db, current_user).delete_selection(usage_id)
    return ResponseModel(code=200, message="选型已删除", data={"id": usage_id})


@router.get(
    "/configurator/flows/{flow_id}/summary",
    response_model=ResponseModel,
    summary="配置器：复用率汇总",
)
def configurator_flow_summary(
    flow_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("presale_configurator:read")),
) -> Any:
    data = _configurator(db, current_user).flow_summary(flow_id)
    return ResponseModel(code=200, message="ok", data=data)


@router.post(
    "/configurator/flows/{flow_id}/freeze-baseline",
    response_model=ResponseModel,
    summary="配置器：冻结售前选型基线",
)
def configurator_freeze_baseline(
    flow_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("presale_configurator:write")),
) -> Any:
    data = _configurator(db, current_user).freeze_baseline(flow_id, current_user.id)
    return ResponseModel(code=200, message="选型基线已冻结", data=data)


@router.post(
    "/configurator/flows/{flow_id}/apply-to-project",
    response_model=ResponseModel,
    summary="配置器：将基线用法带入项目",
)
def configurator_apply_to_project(
    flow_id: int,
    body: ApplyBaselineToProjectRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("presale_configurator:write")),
) -> Any:
    data = _configurator(db, current_user).apply_baseline_to_project(
        flow_id, body.project_id, current_user.id
    )
    return ResponseModel(code=200, message="ok", data=data)


@router.get(
    "/reuse-gate/settings",
    response_model=ResponseModel,
    summary="复用门禁：租户阈值",
)
def reuse_gate_get_settings(
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("standard_module:read")),
) -> Any:
    data = _reuse_gate(db, current_user).get_settings()
    return ResponseModel(code=200, message="ok", data=data)


@router.put(
    "/reuse-gate/settings",
    response_model=ResponseModel,
    summary="复用门禁：更新租户阈值",
)
def reuse_gate_put_settings(
    body: ReuseGateSettingsUpdate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("standard_module:reuse_override")),
) -> Any:
    data = _reuse_gate(db, current_user).update_settings(body.model_dump(exclude_none=True))
    return ResponseModel(code=200, message="门禁配置已更新", data=data)


@router.get(
    "/reuse-gate/projects/{project_id}",
    response_model=ResponseModel,
    summary="复用门禁：项目状态",
)
def reuse_gate_project_status(
    project_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("standard_module:read")),
) -> Any:
    data = _reuse_gate(db, current_user).get_project_gate(project_id)
    return ResponseModel(code=200, message="ok", data=data)


@router.post(
    "/reuse-gate/projects/{project_id}/override",
    response_model=ResponseModel,
    summary="复用门禁：提交放行审批",
)
def reuse_gate_submit_override(
    project_id: int,
    body: ReuseOverrideRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("standard_module:reuse_override")),
) -> Any:
    data = _reuse_gate(db, current_user).submit_override(
        project_id,
        technical_reason=body.technical_reason,
        bom_id=body.bom_id,
        actor_id=current_user.id,
    )
    return ResponseModel(code=200, message="放行申请已提交", data=data)


@router.get(
    "/reuse-gate/projects/{project_id}/evaluate",
    response_model=ResponseModel,
    summary="复用门禁：评估是否可发布",
)
def reuse_gate_evaluate(
    project_id: int,
    bom_id: Optional[int] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("standard_module:read")),
) -> Any:
    data = _reuse_gate(db, current_user).evaluate(project_id, bom_id=bom_id)
    return ResponseModel(code=200, message="ok", data=data)


@router.get("/usages", response_model=ResponseModel, summary="模块用法列表")
def list_module_usages(
    project_id: Optional[int] = Query(None),
    flow_id: Optional[int] = Query(None),
    pagination=Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("standard_module:read")),
) -> Any:
    data = ModuleUsageService(db, require_tenant_id(current_user)).list_usages(
        project_id=project_id,
        flow_id=flow_id,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    return ResponseModel(code=200, message="ok", data=data)


@router.post(
    "/usages/{usage_id}/feedback-candidate",
    response_model=ResponseModel,
    summary="一键标记候选反馈入库",
)
def usage_feedback_candidate(
    usage_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("standard_module:write")),
) -> Any:
    data = ModuleFeedbackService(db, require_tenant_id(current_user)).mark_feedback_candidate(
        usage_id, current_user.id
    )
    return ResponseModel(code=200, message="已标记为候选反馈", data=data)