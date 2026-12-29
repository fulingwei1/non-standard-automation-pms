"""各流程动作的入参契约。版本号与请求号用于防止陈旧页面覆盖新审核。"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal, Union
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool

from app.modules.presale.services.costed_quote import CostLine
from app.modules.presale.services.line_cost import LineModel


class Payload(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, allow_inf_nan=False
    )


class Command(Payload):
    revision: int = Field(ge=0)
    key: UUID


class Intake(Command):
    action: Literal["intake"] = "intake"
    inquiry: str = Field(default="", max_length=24000)
    use_local_ai: StrictBool = True
    keep_source_ids: list[Annotated[int, Field(gt=0, strict=True)]] = Field(
        default_factory=list, max_length=8
    )


class Confirm(Command):
    action: Literal["confirm"]
    answers: dict[str, Annotated[str, Field(max_length=1200)]] = Field(max_length=20)
    confirmation: str = Field(min_length=2, max_length=1200)
    backfill: StrictBool = False


class LinkOpportunity(Command):
    action: Literal["link-opportunity"]
    opportunity_id: int = Field(gt=0)
    customer_id: int = Field(gt=0)
    verified: StrictBool


class Plan(Command):
    action: Literal["plan"]
    project_id: int | None = Field(None, gt=0)
    module_ids: list[Annotated[int, Field(gt=0)]] = Field(
        default_factory=list, max_length=30
    )
    effort_factor: Decimal = Field(
        default=Decimal("1"), ge=Decimal("0.1"), le=10, decimal_places=2
    )


class PricedLine(CostLine):
    kind: Literal["material", "labor", "service"]
    origin: int | None = Field(default=None, ge=0, lt=200)


class Cost(Command):
    line_model: LineModel | None = None
    action: Literal["cost"]
    items: list[PricedLine] = Field(min_length=1, max_length=200)
    excluded: dict[str, Annotated[str, Field(min_length=2, max_length=300)]] = Field(
        default_factory=dict, max_length=200
    )
    overview: str = Field(min_length=8, max_length=16000)
    lead_days: int = Field(ge=1, le=3650)
    margin_pct: Decimal = Field(ge=0, lt=100, decimal_places=2)
    tax_pct: Decimal = Field(ge=0, le=100, decimal_places=2)
    tier: Literal["basic", "standard", "premium"] = "standard"
    tier_label: str | None = Field(None, min_length=1, max_length=50)
    highlights: str = Field(default="", max_length=2000)
    config_diff: str = Field(default="", max_length=2000)


class CloneTier(Command):
    action: Literal["clone-tier"]
    source_tier: Literal["basic", "standard", "premium"]
    tier: Literal["basic", "standard", "premium"]
    tier_label: str | None = Field(None, min_length=1, max_length=50)
    config_diff: str = Field(default="", max_length=2000)


class SelectTier(Command):
    action: Literal["select-tier"]
    tier: Literal["basic", "standard", "premium"]
    verified: StrictBool


class ActivateTier(Command):
    action: Literal["activate-tier"]
    tier: Literal["basic", "standard", "premium"]


class Submit(Command):
    action: Literal["review-submit", "quote", "quote-submit", "contract-submit"]
    # 低毛利特批：毛利率低于红线时，可携带理由提交特批申请（替代一刀切拦截）
    request_special_approval: StrictBool = False
    justification: str | None = Field(None, max_length=2000)


class Review(Command):
    action: Literal["engineering"]
    decision: Literal["approve", "reject"]
    comment: str = Field(min_length=2, max_length=1600)
    dispositions: list[Annotated[str, Field(max_length=500)]] = Field(
        default_factory=list, max_length=30
    )
    verified: StrictBool = False


class Change(Command):
    action: Literal["reopen", "withdraw"]
    comment: str = Field(min_length=2, max_length=500)


class Decision(Command):
    action: Literal["decision"]
    task_id: int = Field(gt=0)
    decision: Literal["approve", "reject"]
    comment: str = Field(min_length=2, max_length=1000)


class ContractDraft(Command):
    action: Literal["contract"]
    name: str = Field(min_length=2, max_length=195)
    payment_terms: str = Field(min_length=2, max_length=1500)
    delivery_terms: str = Field(min_length=2, max_length=1200)
    acceptance: str = Field(min_length=2, max_length=2200)


class Sign(Command):
    action: Literal["register-signature"]
    signed_on: date
    customer_reference: str = Field(min_length=1, max_length=100)
    file_reference: str = Field(min_length=2, max_length=250)
    verified: StrictBool


class Handover(Command):
    action: Literal["handover"]
    manager_id: int = Field(gt=0)
    name: str = Field(min_length=2, max_length=180)
    delivery_date: date
    instructions: str = Field(min_length=2, max_length=1600)


class Feedback(Command):
    action: Literal["feedback"]
    basis: str = Field(min_length=64, max_length=64)
    findings: str = Field(min_length=2, max_length=1800)
    verified: StrictBool


class PresaleRfqLineBody(Payload):
    line_index: int = Field(ge=0)
    name: str = Field(min_length=1, max_length=200)
    unit: str = Field(default="件", min_length=1, max_length=20)
    quantity: Decimal = Field(gt=0, max_digits=12, decimal_places=4)
    specification: str = Field(default="", max_length=500)
    material_code: str = Field(default="", max_length=50)
    station_group: str = Field(default="", max_length=100)
    estimated_amount: Decimal = Field(default=Decimal(0), ge=0)
    cost_line_key: str = Field(min_length=1, max_length=120)


class CreatePresaleRfqsBody(Payload):
    lines: list[PresaleRfqLineBody] = Field(min_length=1, max_length=50)
    solution_id: int | None = Field(default=None, gt=0)
    remark: str = Field(default="", max_length=500)


Action = Annotated[
    Union[
        Confirm,
        LinkOpportunity,
        Plan,
        Cost,
        CloneTier,
        SelectTier,
        ActivateTier,
        Submit,
        Review,
        Change,
        Decision,
        ContractDraft,
        Sign,
        Handover,
        Feedback,
    ],
    Field(discriminator="action"),
]
