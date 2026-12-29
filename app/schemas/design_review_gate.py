# -*- coding: utf-8 -*-
"""设计评审门禁 Schema。"""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class SignoffAssignee(BaseModel):
    """创建评审时指定三方责任人。"""

    discipline: str = Field(..., description="MECHANICAL/ELECTRICAL/SOFTWARE")
    assignee_id: int = Field(..., description="责任人用户ID")


class DesignReviewGateCreate(BaseModel):
    """创建设计评审门禁单。"""

    title: str = Field(..., min_length=1, max_length=200)
    project_id: int
    machine_id: Optional[int] = None
    bom_id: Optional[int] = None
    remark: Optional[str] = None
    assignees: List[SignoffAssignee] = Field(
        ..., min_length=3, max_length=3, description="机/电/软三方责任人"
    )


class DesignReviewSignoffRequest(BaseModel):
    """会签结论提交。"""

    conclusion: str = Field(..., description="PASS/CONDITIONAL/REJECT")
    comments: Optional[str] = Field(None, description="整改意见")


class DesignReviewSignoffResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    discipline: str
    assignee_id: int
    conclusion: str
    comments: Optional[str] = None
    signed_by: Optional[int] = None
    signed_at: Optional[datetime] = None


class DesignReviewGateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    review_no: str
    title: str
    project_id: int
    machine_id: Optional[int] = None
    bom_id: Optional[int] = None
    status: str
    remark: Optional[str] = None
    created_by: int
    submitted_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    signoffs: List[DesignReviewSignoffResponse] = []
    can_freeze_bom: bool = False


class GateStatusResponse(BaseModel):
    """门禁状态（是否允许冻结 BOM 基线）。"""

    review_id: int
    status: str
    can_freeze_bom: bool
    pending_disciplines: List[str] = []
    reject_disciplines: List[str] = []
    message: str
