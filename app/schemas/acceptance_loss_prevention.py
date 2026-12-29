# -*- coding: utf-8 -*-
"""验收止损闭环 Pydantic schemas。"""

from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class TenantConfigUpdate(BaseModel):
    burn_yellow_pct: Optional[Decimal] = Field(None, ge=0, le=200)
    burn_red_pct: Optional[Decimal] = Field(None, ge=0, le=200)
    fat_hard_gate_enabled: Optional[bool] = None
    default_free_commissioning_man_days: Optional[Decimal] = Field(None, ge=0)
    default_acceptance_cycle_days: Optional[int] = Field(None, ge=0)
    default_deemed_acceptance_trigger_days: Optional[int] = Field(None, ge=0)


class TenantConfigResponse(BaseModel):
    id: int
    tenant_id: int
    burn_yellow_pct: Decimal
    burn_red_pct: Decimal
    fat_hard_gate_enabled: bool
    default_free_commissioning_man_days: Optional[Decimal] = None
    default_acceptance_cycle_days: Optional[int] = None
    default_deemed_acceptance_trigger_days: Optional[int] = None

    model_config = ConfigDict(from_attributes=True)


class ProjectTermsUpsert(BaseModel):
    contract_id: Optional[int] = None
    free_commissioning_man_days: Optional[Decimal] = Field(None, ge=0)
    overage_daily_rate: Optional[Decimal] = Field(None, ge=0)
    acceptance_cycle_days: Optional[int] = Field(None, ge=0)
    deemed_acceptance_trigger_days: Optional[int] = Field(None, ge=0)
    deemed_acceptance_clause: Optional[str] = None
    equipment_arrival_date: Optional[date] = None
    trial_production_date: Optional[date] = None
    remark: Optional[str] = None


class ProjectTermsResponse(BaseModel):
    id: int
    tenant_id: int
    project_id: int
    contract_id: Optional[int] = None
    free_commissioning_man_days: Optional[Decimal] = None
    overage_daily_rate: Optional[Decimal] = None
    acceptance_cycle_days: Optional[int] = None
    deemed_acceptance_trigger_days: Optional[int] = None
    deemed_acceptance_clause: Optional[str] = None
    equipment_arrival_date: Optional[date] = None
    trial_production_date: Optional[date] = None
    remark: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class StandbyCreate(BaseModel):
    project_id: int
    task_id: Optional[int] = None
    machine_id: Optional[int] = None
    reason_code: str
    reason_detail: Optional[str] = None
    started_at: datetime
    ended_at: Optional[datetime] = None
    standby_hours: Optional[Decimal] = Field(None, ge=0)
    travel_expense_amount: Optional[Decimal] = Field(Decimal("0"), ge=0)
    photo_urls: Optional[str] = None
    remark: Optional[str] = None


class StandbyConfirm(BaseModel):
    customer_signer_name: str = Field(..., min_length=1)
    signature_image: str = Field(..., min_length=1)
    ended_at: Optional[datetime] = None
    standby_hours: Optional[Decimal] = Field(None, ge=0)
    travel_expense_amount: Optional[Decimal] = Field(None, ge=0)
    remark: Optional[str] = None


class StandbyResponse(BaseModel):
    id: int
    standby_no: str
    project_id: int
    task_id: Optional[int] = None
    reason_code: str
    reason_detail: Optional[str] = None
    started_at: datetime
    ended_at: Optional[datetime] = None
    standby_hours: Optional[Decimal] = None
    standby_man_days: Optional[Decimal] = None
    travel_expense_amount: Optional[Decimal] = None
    status: str
    is_customer_cause: bool
    excluded_from_internal_overrun: bool
    period_expense_routed: bool
    customer_signer_name: Optional[str] = None
    customer_signed_at: Optional[datetime] = None
    photo_urls: Optional[str] = None
    remark: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class OverageVoCreate(BaseModel):
    project_id: int
    daily_rate: Optional[Decimal] = Field(None, ge=0)
    remark: Optional[str] = None
    customer_contact: Optional[str] = None


class BurnAlertHandle(BaseModel):
    intervention_note: Optional[str] = None
    stop_loss_action: Optional[str] = None
    status: str = Field(..., pattern="^(ACKNOWLEDGED|RESOLVED)$")


class BurnAlertResponse(BaseModel):
    id: int
    project_id: int
    alert_level: str
    burn_rate_pct: Decimal
    budget_amount: Decimal
    actual_amount: Decimal
    predicted_overrun: Optional[Decimal] = None
    customer_standby_ratio_pct: Optional[Decimal] = None
    open_issue_count: Optional[int] = None
    budget_source: Optional[str] = None
    status: str
    intervention_note: Optional[str] = None
    stop_loss_action: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class TechMetricCreate(BaseModel):
    project_id: Optional[int] = None
    template_id: Optional[int] = None
    metric_code: str
    metric_name: str
    standard_value: Optional[str] = None
    unit: Optional[str] = None
    premise_text: Optional[str] = None
    is_exclusion: bool = False
    is_core: bool = True
    acceptance_phase: str = "FAT"
    sort_order: int = 0
    remark: Optional[str] = None


class TechMetricResponse(BaseModel):
    id: int
    project_id: Optional[int] = None
    template_id: Optional[int] = None
    metric_code: str
    metric_name: str
    standard_value: Optional[str] = None
    unit: Optional[str] = None
    premise_text: Optional[str] = None
    is_exclusion: bool
    is_core: bool
    acceptance_phase: Optional[str] = None
    sort_order: int

    model_config = ConfigDict(from_attributes=True)


class ReminderCreate(BaseModel):
    project_id: int
    machine_id: Optional[int] = None
    reminder_type: str = "OVERDUE_ACCEPTANCE"
    action_note: Optional[str] = None


class ReminderResponse(BaseModel):
    id: int
    project_id: int
    machine_id: Optional[int] = None
    reminder_type: str
    days_running: Optional[int] = None
    risk_level: Optional[str] = None
    summary_text: str
    action_note: Optional[str] = None
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class FatGateOverrideCreate(BaseModel):
    project_id: int
    delivery_order_id: Optional[int] = None
    reason: str
    conditions: Optional[str] = None


class OverdueLedgerItem(BaseModel):
    project_id: int
    project_code: Optional[str] = None
    project_name: Optional[str] = None
    baseline_date: Optional[date] = None
    baseline_type: Optional[str] = None
    days_running: int
    acceptance_cycle_days: Optional[int] = None
    deemed_acceptance_trigger_days: Optional[int] = None
    risk_level: str
    status_label: str
    has_final_acceptance: bool
    deemed_acceptance_clause: Optional[str] = None
    reminder_count: int = 0


class BurnDashboardItem(BaseModel):
    project_id: int
    project_code: Optional[str] = None
    project_name: Optional[str] = None
    burn_rate_pct: Decimal
    alert_level: Optional[str] = None
    budget_amount: Decimal
    actual_amount: Decimal
    predicted_overrun: Decimal
    customer_standby_ratio_pct: Decimal
    open_issue_count: int
    budget_source: Optional[str] = None
    alert_id: Optional[int] = None
    alert_status: Optional[str] = None


class CostStripSummary(BaseModel):
    """成本剥离口径摘要：客户窝工 vs 内部超支 vs 终验后期间费用。"""

    project_id: int
    internal_field_cost: Decimal
    customer_standby_cost: Decimal
    period_expense_standby_cost: Decimal
    excluded_from_margin: Decimal
