# -*- coding: utf-8 -*-
"""毛利瀑布 / 复盘报告请求模式。"""

from typing import Optional

from pydantic import BaseModel, Field


class PostMortemGenerateRequest(BaseModel):
    project_id: int = Field(..., gt=0, description="项目ID")
    allocation_scheme: Optional[str] = Field(
        None, description="STANDARD_SCIENTIFIC / SIMPLE_REVENUE"
    )
    lessons_learned: Optional[str] = None
    improvement_actions: Optional[str] = None


class PostMortemUpdateRequest(BaseModel):
    lessons_learned: Optional[str] = None
    improvement_actions: Optional[str] = None
    feed_back_to_presale: Optional[bool] = None
    remark: Optional[str] = None
    status: Optional[str] = Field(
        None, description="DRAFT / IN_REVIEW（定稿请走 approve）"
    )
