# -*- coding: utf-8 -*-
"""IPO 审计证据包 Schema。"""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class IpoBatchHealthcheckRequest(BaseModel):
    """批量体检请求。"""

    project_ids: Optional[List[int]] = Field(
        default=None, description="项目 ID 列表；为空则扫描当前租户活跃项目"
    )
    period: Optional[str] = Field(default=None, description="会计期间 YYYY-MM")
    include_evidence: bool = Field(default=False, description="是否返回证据明细")


class IpoBatchExportRequest(BaseModel):
    """批量导出请求。"""

    project_ids: Optional[List[int]] = Field(
        default=None, description="项目 ID 列表；与 period 二选一或组合"
    )
    period: Optional[str] = Field(default=None, description="会计期间 YYYY-MM")


class IpoNodeResult(BaseModel):
    key: str
    name: str
    status: str
    evidence_count: int = 0
    score: Optional[float] = None
    gaps: List[str] = Field(default_factory=list)
    evidence_items: Optional[List[Dict[str, Any]]] = None


class IpoProjectHealthcheck(BaseModel):
    project_id: int
    project_code: Optional[str] = None
    project_name: Optional[str] = None
    readiness_score: float
    risk_level: str
    gap_count: int = 0
    nodes: List[IpoNodeResult] = Field(default_factory=list)
