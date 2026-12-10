# -*- coding: utf-8 -*-
"""
里程碑管理 Schema
包含里程碑的创建、更新、响应模型
"""

import json
from datetime import date
from typing import List, Optional, Union

from pydantic import BaseModel, Field, field_validator

from ..common import TimestampSchema


class MilestoneCreate(BaseModel):
    """创建里程碑"""

    project_id: Optional[int] = Field(None, description="项目ID（可选，通常从路径中获取）")
    machine_id: Optional[int] = None
    milestone_code: str = Field(max_length=50, description="里程碑编码")
    milestone_name: str = Field(max_length=200, description="里程碑名称")
    milestone_type: str = Field(default="CUSTOM", description="里程碑类型")
    planned_date: date = Field(description="计划日期")
    stage_code: Optional[str] = None
    deliverables: Optional[Union[str, List[str]]] = Field(
        default=None,
        description="交付物：字符串原样落库；字符串数组按 JSON 序列化后落库",
    )
    owner_id: Optional[int] = None
    remark: Optional[str] = None

    @field_validator("deliverables", mode="after")
    @classmethod
    def _serialize_deliverables(cls, value):
        """把字符串数组归一成 JSON 字符串。

        ProjectMilestone.deliverables 是 Text 列（app/models/project/financial.py:51，
        注释「交付物JSON」），生产侧写入方一律传 JSON 字符串
        （如 app/services/ai_planning/wbs_decomposer.py:111 的 json.dumps(...)）。
        这里只放宽入参类型，落库格式保持不变，存量字符串调用方不受影响。
        """
        if isinstance(value, list):
            return json.dumps(value, ensure_ascii=False)
        return value


class MilestoneUpdate(BaseModel):
    """更新里程碑"""

    milestone_name: Optional[str] = None
    planned_date: Optional[date] = None
    actual_date: Optional[date] = None
    status: Optional[str] = None
    deliverables: Optional[str] = None
    owner_id: Optional[int] = None
    remark: Optional[str] = None
    completion_note: Optional[str] = None


class MilestoneResponse(TimestampSchema):
    """里程碑响应"""

    id: int
    project_id: int
    machine_id: Optional[int] = None
    milestone_code: str
    milestone_name: str
    milestone_type: str
    planned_date: date
    actual_date: Optional[date] = None
    status: str = "PENDING"
    stage_code: Optional[str] = None
    owner_id: Optional[int] = None
