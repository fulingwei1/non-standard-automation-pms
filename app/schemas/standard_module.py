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
