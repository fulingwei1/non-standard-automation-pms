"""车间材料成本桥接 Pydantic Schema。"""

from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field, ConfigDict, field_validator


OVER_ISSUE_REASONS = {
    "DESIGN_CHANGE",
    "ASSEMBLY_DAMAGE",
    "INCOMING_DEFECT",
    "REPLENISH",
}


class QuotaLineIn(BaseModel):
    material_id: int
    material_code: str = Field(..., min_length=1, max_length=64)
    material_name: str = ""
    planned_qty: Decimal = Field(..., gt=0)
    unit: str = "PCS"
    standard_unit_price: Decimal = Field(default=Decimal("0"))
    bom_header_id: Optional[int] = None
    bom_item_id: Optional[int] = None
    loss_rate_limit: Decimal = Field(default=Decimal("0.05"), ge=0, le=1)


class QuotaUpsertIn(BaseModel):
    project_id: int
    work_order_id: Optional[int] = None
    machine_id: Optional[int] = None
    lines: List[QuotaLineIn] = Field(..., min_length=1)


class IssueLineIn(BaseModel):
    material_id: int
    material_code: str = Field(..., min_length=1, max_length=64)
    material_name: str = ""
    qty: Decimal = Field(..., gt=0)
    unit: str = "PCS"
    unit_price: Decimal = Field(..., ge=0)
    batch_no: str = ""
    valuation_method: str = "MOVING_AVG"

    @field_validator("valuation_method")
    @classmethod
    def _method(cls, value: str) -> str:
        allowed = {"MOVING_AVG", "BATCH"}
        if value not in allowed:
            raise ValueError(f"valuation_method 须为 {sorted(allowed)}")
        return value


class IssueCreateIn(BaseModel):
    project_id: int
    work_order_id: Optional[int] = None
    machine_id: Optional[int] = None
    workshop_id: Optional[int] = None
    issue_date: date
    remark: str = ""
    lines: List[IssueLineIn] = Field(..., min_length=1)
    over_issue_reason_code: Optional[str] = None
    over_issue_reason_note: str = ""
    request_key: str = Field(default="", max_length=64)


class ReturnLineIn(BaseModel):
    material_id: int
    material_code: str = Field(..., min_length=1, max_length=64)
    material_name: str = ""
    qty: Decimal = Field(..., gt=0)
    unit: str = "PCS"
    unit_price: Decimal = Field(..., ge=0)
    batch_no: str = ""
    source_issue_line_id: Optional[int] = None


class ReturnCreateIn(BaseModel):
    project_id: int
    work_order_id: Optional[int] = None
    machine_id: Optional[int] = None
    return_date: date
    remark: str = ""
    lines: List[ReturnLineIn] = Field(..., min_length=1)
    request_key: str = Field(default="", max_length=64)


class OverIssueDecideIn(BaseModel):
    approve: bool
    review_note: str = ""
    request_key: str = Field(default="", max_length=64)


class PostingIn(BaseModel):
    project_id: int
    work_order_id: Optional[int] = None
    machine_id: Optional[int] = None
    period: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}$")
    cost_date: Optional[date] = None
    note: str = ""
    request_key: str = Field(default="", max_length=64)


class ReverseIn(BaseModel):
    note: str = ""
    request_key: str = Field(default="", max_length=64)


class IssueLineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    material_id: int
    material_code: str
    material_name: str
    qty: Decimal
    unit: str
    unit_price: Decimal
    amount: Decimal
    batch_no: str
    valuation_method: str


class IssueOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    doc_no: str
    project_id: int
    work_order_id: Optional[int]
    machine_id: Optional[int]
    workshop_id: Optional[int]
    status: str
    issue_date: date
    applicant_id: int
    remark: str
    blocked_reason: Optional[str]
    over_issue_id: Optional[int]
    lines: List[IssueLineOut] = []


class ReturnLineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    material_id: int
    material_code: str
    material_name: str
    qty: Decimal
    unit: str
    unit_price: Decimal
    amount: Decimal
    batch_no: str
    source_issue_line_id: Optional[int]


class ReturnOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    doc_no: str
    project_id: int
    work_order_id: Optional[int]
    machine_id: Optional[int]
    status: str
    return_date: date
    applicant_id: int
    remark: str
    lines: List[ReturnLineOut] = []


class OverIssueOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    doc_no: str
    project_id: int
    work_order_id: Optional[int]
    issue_id: Optional[int]
    material_id: int
    material_code: str
    planned_qty: Decimal
    net_qty_before: Decimal
    request_qty: Decimal
    over_qty: Decimal
    reason_code: str
    reason_note: str
    status: str
    applicant_id: int
    reviewer_id: Optional[int]
    reviewed_at: Optional[datetime]
    review_note: str


class PostingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    posting_no: str
    origin_key: str
    project_id: int
    work_order_id: Optional[int]
    machine_id: Optional[int]
    period: Optional[str]
    kind: str
    status: str
    amount: Decimal
    cost_date: date
    project_cost_id: Optional[int]
    original_id: Optional[int]
    actor_id: int
    note: str


class DashboardOut(BaseModel):
    month: str
    net_issue_cost: Decimal
    pending_over_issues: int
    over_loss_projects: int
    pending_post_work_orders: int


class VarianceRowOut(BaseModel):
    project_id: int
    project_code: str = ""
    project_name: str = ""
    bom_standard_cost: Decimal
    net_issue_cost: Decimal
    booked_direct_material: Decimal
    loss_rate: Decimal
    loss_rate_limit: Decimal
    flags: List[str] = []


class VarianceOut(BaseModel):
    month: Optional[str] = None
    rows: List[VarianceRowOut]
    summary: Dict[str, Any] = {}
