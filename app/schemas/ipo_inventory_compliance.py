# -*- coding: utf-8 -*-
"""IPO 存货账实核查 schemas。"""

from __future__ import annotations

from datetime import date
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class SnapshotRunRequest(BaseModel):
    as_of_date: Optional[date] = None
    notes: Optional[str] = None


class StocktakeVarianceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    material_code: str = Field(..., min_length=1, max_length=50)
    material_name: str = Field(..., min_length=1, max_length=200)
    material_id: Optional[int] = None
    snapshot_id: Optional[int] = None
    location: Optional[str] = None
    book_qty: float = 0
    count_qty: float = 0
    unit_price: float = 0
    reason: Optional[str] = None
    status: Optional[str] = "OPEN"
    count_date: Optional[date] = None
    notes: Optional[str] = None


class StocktakeVarianceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    book_qty: Optional[float] = None
    count_qty: Optional[float] = None
    unit_price: Optional[float] = None
    reason: Optional[str] = None
    status: Optional[str] = None
    notes: Optional[str] = None


class SummaryResponse(BaseModel):
    snapshot_id: int
    snapshot_no: str
    as_of_date: Optional[str] = None
    shipped_balance: str
    overdue_count: int
    stale_ratio: str
    variance_count: int
    consumption_alert_count: int
    finding_count: int


class FindingListResponse(BaseModel):
    items: List[dict]
    total: int
    snapshot: Optional[dict] = None
    aging_summary: Optional[List[dict]] = None
