# -*- coding: utf-8 -*-
"""
ECN 成本/交期/呆滞料联动影响评估 Schema
"""

from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class LinkedImpactAssessRequest(BaseModel):
    """一键触发联动影响测算"""

    change_origin: Optional[str] = Field(
        default=None,
        description="变更来源: CUSTOMER_REQUIREMENT/DESIGN_OPTIMIZATION/MATERIAL_SUBSTITUTION/FIELD_REWORK",
    )
    responsibility_party: Optional[str] = Field(
        default=None,
        description=(
            "责任归属: CUSTOMER_REQUEST/DESIGN_ERROR/SUPPLIER_CHANGE/SITE_CONDITION "
            "(兼容 CUSTOMER/INTERNAL_DESIGN/SUPPLIER 等旧值)"
        ),
    )
    claimable_to_customer: Optional[bool] = Field(
        default=None, description="是否可向客户签证追款"
    )
    rework_hours: Optional[float] = Field(default=None, description="返工工时估算")
    rework_hourly_rate: Optional[float] = Field(default=None, description="返工时薪")
    schedule_impact_days: Optional[int] = Field(default=None, description="交期影响天数")
    cost_threshold: Optional[float] = Field(
        default=None, description="升级审批成本阈值，默认10000"
    )
    schedule_threshold_days: Optional[int] = Field(
        default=None, description="升级审批交期阈值(天)，默认7"
    )
    persist: bool = Field(default=True, description="是否持久化评估快照")


class MilestoneSyncRequest(BaseModel):
    """审批通过后同步里程碑"""

    assessment_id: Optional[int] = None
    apply: bool = Field(default=True, description="是否真正写入里程碑计划日期")


class CustomerVisaCreate(BaseModel):
    """创建客户签证记录"""

    visa_amount: Decimal = Field(default=0, description="签证金额")
    customer_contact: Optional[str] = None
    written_confirmation_ref: Optional[str] = None
    confirmation_note: Optional[str] = None
    assessment_id: Optional[int] = None
    visa_no: Optional[str] = None
    status: str = Field(default="PENDING", description="PENDING/SUBMITTED/SIGNED/REJECTED/WAIVED")


class CustomerVisaUpdate(BaseModel):
    """更新客户签证"""

    status: Optional[str] = None
    visa_amount: Optional[Decimal] = None
    customer_contact: Optional[str] = None
    written_confirmation_ref: Optional[str] = None
    confirmation_note: Optional[str] = None
    rejection_reason: Optional[str] = None
    signed_date: Optional[date] = None


class LinkedImpactAssessmentResponse(BaseModel):
    """联动影响评估响应"""

    assessment_id: Optional[int] = None
    ecn_id: int
    project_id: Optional[int] = None
    status: Optional[str] = None
    impact_summary: Optional[str] = None
    requires_escalation: bool = False
    escalation_reasons: List[str] = Field(default_factory=list)
    claimable_to_customer: bool = False
    change_origin: Optional[str] = None
    change_origin_label: Optional[str] = None
    responsibility_party: Optional[str] = None
    milestones_synced: Optional[bool] = None
    milestone_sync_detail: Optional[Any] = None
    cost: Dict[str, Any] = Field(default_factory=dict)
    schedule: Dict[str, Any] = Field(default_factory=dict)
    obsolete: Dict[str, Any] = Field(default_factory=dict)
    assessed_at: Optional[str] = None
    assessed_by: Optional[int] = None


class CustomerVisaResponse(BaseModel):
    """客户签证响应"""

    id: int
    ecn_id: int
    assessment_id: Optional[int] = None
    project_id: Optional[int] = None
    visa_no: Optional[str] = None
    visa_amount: float = 0
    currency: str = "CNY"
    status: str = "PENDING"
    customer_contact: Optional[str] = None
    submitted_at: Optional[str] = None
    signed_at: Optional[str] = None
    signed_date: Optional[str] = None
    rejection_reason: Optional[str] = None
    written_confirmation_ref: Optional[str] = None
    confirmation_note: Optional[str] = None
    created_by: Optional[int] = None
    remark: Optional[str] = None


class LinkedImpactExportResponse(BaseModel):
    """变更影响评估单导出"""

    report_title: str
    ecn_no: Optional[str] = None
    ecn_title: Optional[str] = None
    ecn_status: Optional[str] = None
    generated_at: Optional[str] = None
    assessment: Dict[str, Any] = Field(default_factory=dict)
    customer_visas: List[Dict[str, Any]] = Field(default_factory=list)
