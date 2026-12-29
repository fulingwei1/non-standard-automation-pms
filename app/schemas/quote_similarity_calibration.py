# -*- coding: utf-8 -*-
"""相似历史项目对标与报价校准 — 请求/响应模式。"""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class SimilarProjectSearchRequest(BaseModel):
    """相似项目检索条件。"""

    equipment_type: Optional[str] = Field(None, description="设备类型，如 FCT/ICT/EOL")
    industry: Optional[str] = Field(None, description="行业/工艺标签")
    process_tags: Optional[List[str]] = Field(default=None, description="工艺标签列表")
    station_count: Optional[int] = Field(None, ge=0, description="工位数")
    axis_count: Optional[int] = Field(None, ge=0, description="轴数规模")
    machine_count: Optional[int] = Field(None, ge=0, description="机台数量")
    customer_type: Optional[str] = Field(None, description="客户类型")
    delivery_days: Optional[int] = Field(None, ge=0, description="目标交期(天)")
    budget_min: Optional[float] = Field(None, ge=0, description="预算下限")
    budget_max: Optional[float] = Field(None, ge=0, description="预算上限")
    quote_id: Optional[int] = Field(None, description="当前报价ID（用于自动推断条件）")
    opportunity_id: Optional[int] = Field(None, description="商机ID（用于自动推断条件）")
    top_n: int = Field(5, ge=1, le=20, description="返回 Top N")
    min_similarity: float = Field(30.0, ge=0, le=100, description="最小相似度")


class CalibrateQuoteRequest(BaseModel):
    """报价校准请求。"""

    quote_id: Optional[int] = Field(None, description="已保存报价ID")
    opportunity_id: Optional[int] = None
    equipment_type: Optional[str] = None
    industry: Optional[str] = None
    process_tags: Optional[List[str]] = None
    station_count: Optional[int] = None
    axis_count: Optional[int] = None
    machine_count: Optional[int] = None
    customer_type: Optional[str] = None
    delivery_days: Optional[int] = None
    budget_min: Optional[float] = None
    budget_max: Optional[float] = None
    items: Optional[List[Dict[str, Any]]] = Field(
        default=None, description="草稿明细（未落库时由前端传入）"
    )
    total_price: Optional[float] = Field(None, description="当前报价总价")
    cost_total: Optional[float] = Field(None, description="当前成本合计")
    top_n: int = Field(5, ge=1, le=20)
    mode: str = Field("auto", description="auto|local|ai")
    underprice_threshold: float = Field(
        0.15, ge=0.05, le=0.5, description="偏低预警阈值，默认15%"
    )


class ReuseProjectTemplateRequest(BaseModel):
    """一键复用历史项目模板。"""

    project_id: int = Field(..., description="相似历史项目ID")
    quote_id: Optional[int] = Field(None, description="目标报价草稿ID（可选，落库）")
    include_structure: bool = Field(True, description="复用报价结构/明细")
    include_baseline_hours: bool = Field(True, description="复用基准工时")
    include_bom: bool = Field(True, description="复用关键物料清单模板")
    merge_mode: str = Field(
        "replace", description="replace=覆盖草稿明细，append=追加"
    )


class ApplyCalibrationRequest(BaseModel):
    """一键采纳校准建议。"""

    quote_id: Optional[int] = Field(None, description="目标报价草稿ID")
    add_missing_items: bool = Field(True, description="补充漏项")
    adjust_underpriced: bool = Field(True, description="上调偏低分项")
    missing_item_codes: Optional[List[str]] = Field(
        default=None, description="仅采纳指定漏项编码；空则全部"
    )
    underpriced_keys: Optional[List[str]] = Field(
        default=None, description="仅校准指定偏低分项 key"
    )
    items: Optional[List[Dict[str, Any]]] = Field(
        default=None, description="当前草稿明细（未落库时）"
    )
    calibration: Optional[Dict[str, Any]] = Field(
        default=None, description="最近一次校准结果快照"
    )


class SimilarProjectItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    project_id: int
    project_code: str
    project_name: str
    similarity_score: float
    similarity_level: str
    score_breakdown: Dict[str, float]
    equipment_type: Optional[str] = None
    industry: Optional[str] = None
    customer_type: Optional[str] = None
    machine_count: int = 0
    station_count: Optional[int] = None
    delivery_days: Optional[int] = None
    quoted_amount: Optional[float] = None
    contract_amount: Optional[float] = None
    actual_cost_total: float = 0.0
    cost_breakdown: Dict[str, float] = Field(default_factory=dict)
    actual_margin_pct: Optional[float] = None
    overrun_reasons: List[str] = Field(default_factory=list)
    stage: Optional[str] = None
    status: Optional[str] = None
