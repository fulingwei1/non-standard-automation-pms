# -*- coding: utf-8 -*-
"""职责分离与权限复核 API。"""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.common.pagination import PaginationParams, get_pagination_query
from app.core.security import require_permission
from app.models.user import User
from app.schemas.common import PaginatedResponse, ResponseModel
from app.schemas.sod_access_review import (
    SodCampaignGenerateRequest,
    SodCampaignResponse,
    SodReviewItemConfirmRequest,
    SodReviewItemResponse,
    SodRolePermissionCheckRequest,
    SodRuleCreate,
    SodRuleResponse,
    SodRuleUpdate,
    SodUserRoleCheckRequest,
)
from app.services.sod_access_review.export_service import SodExportService
from app.services.sod_access_review.guard import SodGuardService
from app.services.sod_access_review.review_service import SodReviewService
from app.services.sod_access_review.rule_service import SodRuleService

router = APIRouter(prefix="/sod-access-review", tags=["sod-access-review"])


def _tenant_id(user: User) -> Optional[int]:
    return getattr(user, "tenant_id", None)


def _stream_export(payload: tuple) -> StreamingResponse:
    content, media_type, filename = payload
    return StreamingResponse(
        iter([content]),
        media_type=media_type,
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@router.get("/rules", response_model=PaginatedResponse[SodRuleResponse])
def list_rules(
    pagination: PaginationParams = Depends(get_pagination_query),
    keyword: Optional[str] = Query(None),
    is_active: Optional[bool] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("sod:read")),
):
    """分页列出互斥规则。"""
    return SodRuleService(db).list_rules(
        _tenant_id(current_user), pagination, keyword=keyword, is_active=is_active
    )


@router.post("/rules", response_model=ResponseModel[SodRuleResponse])
def create_rule(
    data: SodRuleCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("sod:manage")),
):
    """创建租户自定义互斥规则。"""
    rule = SodRuleService(db).create_rule(data, _tenant_id(current_user))
    db.commit()
    db.refresh(rule)
    return ResponseModel(data=rule)


@router.put("/rules/{rule_id}", response_model=ResponseModel[SodRuleResponse])
def update_rule(
    rule_id: int,
    data: SodRuleUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("sod:manage")),
):
    """更新互斥规则。"""
    rule = SodRuleService(db).update_rule(rule_id, data, _tenant_id(current_user))
    db.commit()
    db.refresh(rule)
    return ResponseModel(data=rule)


@router.delete("/rules/{rule_id}", response_model=ResponseModel)
def delete_rule(
    rule_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("sod:manage")),
):
    """删除自定义互斥规则。"""
    SodRuleService(db).delete_rule(rule_id, _tenant_id(current_user))
    db.commit()
    return ResponseModel(message="deleted")


@router.post("/rules/{rule_id}/toggle", response_model=ResponseModel[SodRuleResponse])
def toggle_rule(
    rule_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("sod:manage")),
):
    """启用或停用互斥规则。"""
    rule = SodRuleService(db).toggle_rule(rule_id, _tenant_id(current_user))
    db.commit()
    db.refresh(rule)
    return ResponseModel(data=rule)


@router.post("/check/role-permissions", response_model=ResponseModel)
def check_role_permissions(
    data: SodRolePermissionCheckRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("sod:read")),
):
    """检查角色权限分配是否触发 SOD 冲突。"""
    codes_or_ids = list(data.permission_ids)
    if data.permission_codes:
        codes_or_ids.extend(data.permission_codes)
    conflicts = SodGuardService(db).check_permission_assignment(
        data.role_id, codes_or_ids, _tenant_id(current_user)
    )
    db.commit()
    return ResponseModel(data={"conflicts": conflicts, "has_conflict": bool(conflicts)})


@router.post("/check/user-roles", response_model=ResponseModel)
def check_user_roles(
    data: SodUserRoleCheckRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("sod:read")),
):
    """检查用户角色分配是否触发 SOD 冲突。"""
    conflicts = SodGuardService(db).check_user_role_assignment(
        data.user_id, data.role_ids, _tenant_id(current_user)
    )
    db.commit()
    return ResponseModel(data={"conflicts": conflicts, "has_conflict": bool(conflicts)})


@router.post("/campaigns/generate", response_model=ResponseModel[SodCampaignResponse])
def generate_campaign(
    data: SodCampaignGenerateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("sod:manage")),
):
    """生成季度或半年度复核任务。"""
    campaign = SodReviewService(db).generate_campaign(
        data.period_type, _tenant_id(current_user), current_user.id, data.due_at
    )
    db.commit()
    db.refresh(campaign)
    return ResponseModel(data=campaign)


@router.get("/campaigns", response_model=PaginatedResponse[SodCampaignResponse])
def list_campaigns(
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("sod:read")),
):
    """分页列出复核任务。"""
    return SodReviewService(db).list_campaigns(_tenant_id(current_user), pagination)


@router.get("/campaigns/{campaign_id}/items", response_model=PaginatedResponse[SodReviewItemResponse])
def list_campaign_items(
    campaign_id: int,
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("sod:read")),
):
    """分页列出复核清单项。"""
    return SodReviewService(db).list_items(campaign_id, _tenant_id(current_user), pagination)


@router.post(
    "/campaigns/{campaign_id}/items/{item_id}/confirm",
    response_model=ResponseModel[SodReviewItemResponse],
)
def confirm_item(
    campaign_id: int,
    item_id: int,
    data: SodReviewItemConfirmRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("sod:manage")),
):
    """确认单条复核清单。"""
    item = SodReviewService(db).confirm_item(
        campaign_id, item_id, _tenant_id(current_user), current_user.id, data.remark
    )
    db.commit()
    db.refresh(item)
    return ResponseModel(data=item)


@router.post("/campaigns/{campaign_id}/revoke-redundant", response_model=ResponseModel)
def revoke_redundant(
    campaign_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("sod:manage")),
):
    """一键回收冲突侧权限对应角色。"""
    result = SodReviewService(db).revoke_redundant(
        campaign_id, _tenant_id(current_user), current_user.id
    )
    db.commit()
    return ResponseModel(data=result)


@router.get("/export/matrix")
def export_matrix(
    format: str = Query("csv", pattern="^(csv|xlsx)$"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("sod:read")),
):
    """导出 IPO 权限矩阵。"""
    payload = SodExportService(db).export_matrix(_tenant_id(current_user), format)
    db.commit()
    return _stream_export(payload)


@router.get("/export/audit")
def export_audit(
    format: str = Query("csv", pattern="^(csv|xlsx)$"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("sod:read")),
):
    """导出权限变更审计底稿。"""
    payload = SodExportService(db).export_audit(_tenant_id(current_user), format)
    return _stream_export(payload)


@router.get("/security-policy/admin-2fa")
def get_admin_2fa_policy(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("sod:read")),
):
    """读取租户「管理员强制 TOTP 2FA」开关状态。"""
    from app.services.tenant_security_policy import is_force_admin_2fa_enabled

    tenant_id = _tenant_id(current_user)
    return ResponseModel(
        data={
            "tenant_id": tenant_id,
            "force_admin_2fa": is_force_admin_2fa_enabled(db, tenant_id),
        }
    )


@router.put("/security-policy/admin-2fa")
def set_admin_2fa_policy(
    enabled: bool = Query(..., description="是否强制管理员开启 TOTP 2FA"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("sod:manage")),
):
    """设置租户「管理员强制 TOTP 2FA」开关。"""
    from app.services.tenant_security_policy import set_force_admin_2fa

    tenant_id = _tenant_id(current_user)
    if tenant_id is None:
        from fastapi import HTTPException

        raise HTTPException(status_code=400, detail="当前用户未绑定租户，无法设置租户策略")
    settings = set_force_admin_2fa(db, tenant_id, enabled)
    db.commit()
    return ResponseModel(
        data={"tenant_id": tenant_id, "force_admin_2fa": bool(settings.get("force_admin_2fa"))}
    )
