# -*- coding: utf-8 -*-
"""标准模块库 Phase 1 Pydantic schemas。"""

from datetime import datetime
from decimal import Decimal
from typing import Any, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class ExtractRequest(BaseModel):
    project_ids: Optional[List[int]] = None
    top_n: int = Field(default=20, ge=1, le=100)
    years: int = Field(default=5, ge=1, le=20)


class AdoptCandidateRequest(BaseModel):
    merge_module_id: Optional[int] = None
    module_code: Optional[str] = Field(None, max_length=64)
    version: str = Field(default="v1.0", max_length=40)


class CreateVersionRequest(BaseModel):
    version: str = Field(..., max_length=40)
    interface_spec_json: Optional[Any] = None
    parameters_json: Optional[Any] = None
    conditions_json: Optional[Any] = None
    labor_json: Optional[Any] = None
    acceptance_json: Optional[Any] = None
    child_versions_json: Optional[Any] = None
    cost_snapshot_json: Optional[Any] = None
    change_note: Optional[str] = None
    source_project_id: Optional[int] = None
    contributors_json: Optional[Any] = None


class TransitionVersionRequest(BaseModel):
    target_status: str = Field(..., max_length=20)
    replacement_module_id: Optional[int] = None


class ModuleLinkRequest(BaseModel):
    module_id: Optional[int] = None
    module_version_id: Optional[int] = None
    module_usage_id: Optional[int] = None
    cause_code: Optional[str] = None
    severity: Optional[str] = None
    symptom: Optional[str] = None
    prevention: Optional[str] = None
    conditions_json: Optional[Any] = None
    mark_non_module: bool = False


class CostAllocationRequest(BaseModel):
    cost_source_type: str
    cost_source_id: int
    canonical_cost_key: str
    ratio: Decimal = Field(..., gt=0, le=1)
    amount: Decimal = Field(..., ge=0)
    post_acceptance: bool = False


class VerifyLessonRequest(BaseModel):
    sync_pitfall: bool = True


class IncentiveRulesUpdateRequest(BaseModel):
    """租户级复用激励积分规则更新。"""

    publish_points: Optional[Decimal] = None
    cross_project_reuse_points: Optional[Decimal] = None
    quality_deduct_high: Optional[Decimal] = None
    quality_deduct_critical: Optional[Decimal] = None
    high_reuse_threshold: Optional[Decimal] = Field(None, gt=0, le=1)
    is_active: Optional[bool] = None


class ModuleVersionOut(BaseModel):
    id: int
    module_id: int
    version: str
    status: str
    submitted_at: Optional[datetime] = None
    submitted_by: Optional[int] = None
    approved_by: Optional[int] = None
    approved_at: Optional[datetime] = None
    change_note: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class ConfiguratorSelectionRequest(BaseModel):
    station_code: str = Field(..., max_length=40)
    module_id: Optional[int] = None
    module_version_id: Optional[int] = None
    decision: Optional[str] = Field(None, max_length=40)
    risk_ack_json: Optional[Any] = None
    parameters_json: Optional[Any] = None
    quantity: Optional[Decimal] = None
    nonreuse_reason: Optional[str] = None


class ConfiguratorSelectionPatch(BaseModel):
    module_id: Optional[int] = None
    module_version_id: Optional[int] = None
    decision: Optional[str] = Field(None, max_length=40)
    risk_ack_json: Optional[Any] = None
    parameters_json: Optional[Any] = None
    quantity: Optional[Decimal] = None
    nonreuse_reason: Optional[str] = None


class ApplyBaselineToProjectRequest(BaseModel):
    project_id: int


class ReuseGateSettingsUpdate(BaseModel):
    enabled: Optional[bool] = None
    station_threshold_pct: Optional[Decimal] = None
    amount_threshold_pct: Optional[Decimal] = None
    require_reason_for_custom_new: Optional[bool] = None


class ReuseOverrideRequest(BaseModel):
    technical_reason: str = Field(..., min_length=10)
    bom_id: Optional[int] = None


class AddSelectionRequest(BaseModel):
    flow_id: int
    station_code: Optional[str] = Field(None, max_length=40)
    decision: str = Field(..., max_length=40)
    module_id: Optional[int] = None
    module_version_id: Optional[int] = None
    project_id: Optional[int] = None
    machine_id: Optional[int] = None
    quantity: Optional[Decimal] = Field(default=Decimal("1"), gt=0)
    parameters_json: Optional[Any] = None
    nonreuse_reason: Optional[str] = None
    risk_ack_json: Optional[Any] = None
    delta_json: Optional[Any] = None
    snapshot_json: Optional[Any] = None
    candidate_for_library: bool = False


class UpdateSelectionRequest(BaseModel):
    decision: Optional[str] = Field(None, max_length=40)
    module_version_id: Optional[int] = None
    parameters_json: Optional[Any] = None
    nonreuse_reason: Optional[str] = None
    risk_ack_json: Optional[Any] = None
    delta_json: Optional[Any] = None
    quantity: Optional[Decimal] = Field(None, gt=0)
    station_code: Optional[str] = Field(None, max_length=40)


class FreezeBaselineRequest(BaseModel):
    flow_id: int


class ApplyBaselineRequest(BaseModel):
    flow_id: int
    project_id: int


class PublishedModuleSearchQuery(BaseModel):
    category: Optional[str] = None
    industry: Optional[str] = None
    keyword: Optional[str] = None
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=50, ge=1, le=100)


class UpdateGateSettingsRequest(BaseModel):
    enabled: Optional[bool] = None
    station_threshold_pct: Optional[Decimal] = Field(None, ge=0, le=100)
    amount_threshold_pct: Optional[Decimal] = Field(None, ge=0, le=100)
    require_reason_for_custom_new: Optional[bool] = None


class SubmitOverrideRequest(BaseModel):
    project_id: int
    technical_reason: str = Field(..., min_length=1)
    bom_id: Optional[int] = None
    machine_id: Optional[int] = None


class FeedbackRequest(BaseModel):
    usage_id: int


class GateEvaluateRequest(BaseModel):
    project_id: int
    bom_id: Optional[int] = None


class ModuleIssueLinkOut(BaseModel):
    id: int
    source_type: str
    source_id: int
    module_id: Optional[int] = None
    module_version_id: Optional[int] = None
    status: Optional[str] = None
    severity: Optional[str] = None
    pitfall_id: Optional[int] = None

    model_config = ConfigDict(from_attributes=True)
