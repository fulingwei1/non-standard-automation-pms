# -*- coding: utf-8 -*-
"""职责分离与权限复核 Pydantic Schema。"""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class SodRuleCreate(BaseModel):
    """创建互斥规则。"""

    rule_code: str = Field(..., min_length=1, max_length=64)
    rule_name: str = Field(..., min_length=1, max_length=200)
    left_perm_codes: List[str] = Field(default_factory=list)
    right_perm_codes: List[str] = Field(default_factory=list)
    left_role_codes: Optional[List[str]] = None
    right_role_codes: Optional[List[str]] = None
    description: Optional[str] = None
    severity: str = "HIGH"
    is_active: bool = True


class SodRuleUpdate(BaseModel):
    """更新互斥规则。"""

    rule_name: Optional[str] = Field(None, min_length=1, max_length=200)
    left_perm_codes: Optional[List[str]] = None
    right_perm_codes: Optional[List[str]] = None
    left_role_codes: Optional[List[str]] = None
    right_role_codes: Optional[List[str]] = None
    description: Optional[str] = None
    severity: Optional[str] = None
    is_active: Optional[bool] = None


class SodRuleResponse(BaseModel):
    """互斥规则响应。"""

    id: int
    tenant_id: Optional[int] = None
    rule_code: str
    rule_name: str
    left_perm_codes: List[str] = Field(default_factory=list)
    right_perm_codes: List[str] = Field(default_factory=list)
    left_role_codes: Optional[List[str]] = None
    right_role_codes: Optional[List[str]] = None
    description: Optional[str] = None
    is_system: bool = False
    is_active: bool = True
    severity: str = "HIGH"
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class SodRolePermissionCheckRequest(BaseModel):
    """角色权限分配冲突检查。"""

    role_id: int
    permission_ids: List[int] = Field(default_factory=list)
    permission_codes: Optional[List[str]] = None


class SodUserRoleCheckRequest(BaseModel):
    """用户角色分配冲突检查。"""

    user_id: int
    role_ids: List[int] = Field(default_factory=list)


class SodConflictItem(BaseModel):
    """单条冲突结果。"""

    rule_id: int
    rule_code: str
    rule_name: str
    severity: str
    left_hits: List[str] = Field(default_factory=list)
    right_hits: List[str] = Field(default_factory=list)
    exempted: bool = False


class SodCampaignGenerateRequest(BaseModel):
    """生成复核任务。"""

    period_type: Literal["quarterly", "semi_annual"]
    due_at: Optional[datetime] = None


class SodCampaignResponse(BaseModel):
    """复核任务响应。"""

    id: int
    tenant_id: Optional[int] = None
    period_type: str
    period_label: str
    status: str
    started_at: Optional[datetime] = None
    due_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_by: Optional[int] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class SodReviewItemConfirmRequest(BaseModel):
    """确认复核清单项。"""

    remark: Optional[str] = None


class SodReviewItemResponse(BaseModel):
    """复核清单项响应。"""

    id: int
    campaign_id: int
    user_id: int
    role_ids: Optional[List[int]] = None
    permission_codes: Optional[List[str]] = None
    sod_conflicts: Optional[List[Dict[str, Any]]] = None
    status: str
    reviewed_by: Optional[int] = None
    reviewed_at: Optional[datetime] = None
    remark: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class SodExportRequest(BaseModel):
    """导出请求。"""

    format: Literal["csv", "xlsx"] = "csv"
    tenant_id: Optional[int] = None


class SodExemptionCreate(BaseModel):
    """创建特批豁免。"""

    user_id: int
    rule_id: int
    reason: str = Field(..., min_length=1)
    expires_at: Optional[datetime] = None


class SodExemptionResponse(BaseModel):
    """特批豁免响应。"""

    id: int
    tenant_id: Optional[int] = None
    user_id: int
    rule_id: int
    reason: str
    approved_by: int
    expires_at: Optional[datetime] = None
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)
