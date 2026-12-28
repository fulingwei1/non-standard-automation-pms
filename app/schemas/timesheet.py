# -*- coding: utf-8 -*-
"""
工时管理 Schema
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Dict, List, Optional, Literal

from pydantic import BaseModel, Field, ConfigDict

from .common import PaginatedResponse, TimestampSchema

# ==================== 工时记录 ====================


HourKind = Literal["NORMAL","OVERTIME","WEEKEND","HOLIDAY","COMP_TIME","LEAVE"]
Indirect = Literal["INDIRECT","ADMIN","SALES","SERVICE","LEAVE"]


class TimesheetCreate(BaseModel):
    """创建工时记录"""

    project_id: Optional[int] = None
    rd_project_id: Optional[int] = None
    task_id: Optional[int] = None
    work_order_id:Optional[int]=Field(None,gt=0)
    machine_id:Optional[int]=Field(None,gt=0)
    start_at:Optional[str]=Field(None,pattern=r"^[0-2]\d:[0-5]\d$")
    end_at:Optional[str]=Field(None,pattern=r"^[0-2]\d:[0-5]\d$")
    reference:Optional[str]=Field(None,min_length=1,max_length=100)
    work_date: date = Field(description="工作日期")
    work_hours: Decimal = Field(gt=0, le=24, decimal_places=2, description="工作小时数")
    work_type: HourKind = "NORMAL"
    other_category: Optional[Indirect]=None
    description: Optional[str] = None
    is_billable: bool = Field(default=True, description="是否可计费")


class TimesheetUpdate(BaseModel):
    """更新工时记录"""
    model_config=ConfigDict(extra="forbid")

    work_date: Optional[date] = None
    work_hours: Optional[Decimal] = Field(None, gt=0, le=24, decimal_places=2)
    work_type: Optional[HourKind] = None
    description: Optional[str] = None
    is_billable: Optional[bool] = None


class TimesheetResponse(TimestampSchema):
    """工时记录响应"""

    id: int
    user_id: int
    user_name: Optional[str] = None
    project_id: Optional[int] = None
    rd_project_id: Optional[int] = None
    project_name: Optional[str] = None
    task_id: Optional[int] = None
    work_order_id:Optional[int]=Field(None,gt=0)
    machine_id:Optional[int]=Field(None,gt=0)
    start_at:Optional[str]=Field(None,pattern=r"^[0-2]\d:[0-5]\d$")
    end_at:Optional[str]=Field(None,pattern=r"^[0-2]\d:[0-5]\d$")
    reference:Optional[str]=Field(None,min_length=1,max_length=100)
    task_name: Optional[str] = None
    work_date: date
    work_hours: Decimal
    work_type: str
    description: Optional[str] = None
    is_billable: bool = True
    status: str
    approved_by: Optional[int] = None
    approved_at: Optional[datetime] = None


class TimesheetListResponse(PaginatedResponse):
    """工时记录列表响应"""

    items: List[TimesheetResponse]


class TimesheetBatchCreate(BaseModel):
    """批量创建工时记录"""

    timesheets: List[TimesheetCreate] = Field(min_length=1,max_length=200,description="工时记录列表")


class WeekEdit(TimesheetCreate):
    id: Optional[int]=Field(None,gt=0)
    work_hours:Decimal=Field(ge=0,le=24,decimal_places=2)


class WeekSave(BaseModel):
    items:List[WeekEdit]=Field(min_length=1,max_length=200)


# ==================== 周工时表 ====================


class WeekTimesheetResponse(BaseModel):
    """周工时表响应"""

    week_start: date
    week_end: date
    total_hours: Decimal
    by_date: Dict[str, Decimal] = Field(description="按日期统计")
    by_project: Dict[str, Decimal] = Field(description="按项目统计")
    timesheets: List[TimesheetResponse]


# ==================== 月度汇总 ====================


class MonthSummaryResponse(BaseModel):
    """月度汇总响应"""

    year: int
    month: int
    total_hours: Decimal
    billable_hours: Decimal
    non_billable_hours: Decimal
    by_project: Dict[str, Decimal]
    by_work_type: Dict[str, Decimal]
    by_date: Dict[str, Decimal]


# ==================== 工时统计 ====================


class TimesheetStatisticsResponse(BaseModel):
    """工时统计分析响应"""

    total_hours: Decimal
    billable_hours: Decimal
    by_user: Dict[str, Decimal]
    by_project: Dict[str, Decimal]
    by_date: Dict[str, Decimal]
    by_work_type: Dict[str, Decimal]
