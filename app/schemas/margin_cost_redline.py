# -*- coding: utf-8 -*-
"""项目毛利动态预警与成本红线 Pydantic 模式。"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class ThresholdConfig(BaseModel):
    """红线阈值配置。"""

    budget_burn_yellow_pct: float = Field(85.0, description="预算消耗率黄灯(%)")
    progress_lag_pct: float = Field(10.0, description="进度落后判定百分点")
    forecast_margin_yellow_pct: float = Field(20.0, description="预计毛利率黄灯(%)")
    forecast_margin_red_pct: float = Field(10.0, description="预计毛利率红灯(%)")
    loss_margin_red_pct: float = Field(0.0, description="亏本红灯毛利率(%)")
    project_id: Optional[int] = Field(None, description="项目ID，空为租户默认")
    remark: Optional[str] = None


class ThresholdUpdateRequest(BaseModel):
    """更新阈值请求。"""

    budget_burn_yellow_pct: Optional[float] = None
    progress_lag_pct: Optional[float] = None
    forecast_margin_yellow_pct: Optional[float] = None
    forecast_margin_red_pct: Optional[float] = None
    loss_margin_red_pct: Optional[float] = None
    project_id: Optional[int] = None
    remark: Optional[str] = None
    is_active: Optional[bool] = True


class DispositionUpdateRequest(BaseModel):
    """更新处置状态请求。"""

    status: str = Field(..., description="OPEN/ACKNOWLEDGED/MITIGATING/CLOSED")
    management_note: Optional[str] = None


class CostBreakdown(BaseModel):
    """成本结构拆解。"""

    material: float = 0
    labor: float = 0
    outsourcing: float = 0
    travel: float = 0
    change_rework: float = 0
    other: float = 0
    total: float = 0


class ProjectRedlineRow(BaseModel):
    """项目红线排行行。"""

    project_id: int
    project_code: str
    project_name: str
    stage: Optional[str] = None
    progress_pct: float = 0
    pm_id: Optional[int] = None
    pm_name: Optional[str] = None
    department_id: Optional[int] = None
    department_name: Optional[str] = None

    contract_amount_ex_tax: Optional[float] = None
    budget_cost: Optional[float] = None
    actual_cost: Optional[float] = None
    eac_cost: Optional[float] = None
    budget_burn_pct: Optional[float] = None
    current_margin_rate: Optional[float] = None
    forecast_margin_rate: Optional[float] = None
    risk_level: str = "GREEN"
    root_causes: List[str] = Field(default_factory=list)
    suggested_actions: List[str] = Field(default_factory=list)
    disposition_status: Optional[str] = None
    amounts_visible: bool = True

    model_config = ConfigDict(from_attributes=True)


class ProjectDrilldown(BaseModel):
    """单项目成本结构下钻。"""

    project: ProjectRedlineRow
    budget_breakdown: CostBreakdown
    actual_breakdown: CostBreakdown
    forecast_breakdown: CostBreakdown
    overrun_sources: Dict[str, Any] = Field(default_factory=dict)
    threshold: ThresholdConfig


class DashboardSummary(BaseModel):
    """全局 KPI。"""

    green_count: int = 0
    yellow_count: int = 0
    red_count: int = 0
    total_projects: int = 0
    high_risk_contract_amount: float = 0
    avg_forecast_margin_rate: float = 0
    amounts_visible: bool = True


class DashboardResponse(BaseModel):
    """看板聚合响应。"""

    summary: DashboardSummary
    projects: List[ProjectRedlineRow]
    threshold: ThresholdConfig
    generated_at: datetime
