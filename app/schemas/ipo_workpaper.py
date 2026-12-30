# -*- coding: utf-8 -*-
"""IPO 四大循环迎检底稿 Schema。"""

from datetime import date
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class IpoWorkpaperGenerateRequest(BaseModel):
    report_period: str = Field(..., description="报告期，如 2026-Q4 / 2026-FY / 2026-12")
    remark: Optional[str] = Field(None, description="备注")
    persist_findings: bool = Field(True, description="是否沉淀红灯到整改台账")


class IpoFindingAssignRequest(BaseModel):
    owner_id: int = Field(..., description="整改责任人用户ID")
    due_date: Optional[date] = Field(None, description="整改截止日")


class IpoFindingResolveRequest(BaseModel):
    evidence_note: str = Field(..., min_length=1, description="整改证据说明")
    evidence_file_path: Optional[str] = Field(None, description="证据附件路径")

    model_config = ConfigDict(extra="forbid")


class IpoFindingCloseRequest(BaseModel):
    review_note: Optional[str] = Field(None, description="复核意见")

    model_config = ConfigDict(extra="forbid")
