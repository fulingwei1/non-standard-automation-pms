# -*- coding: utf-8 -*-
"""财务凭证导出 Schema。"""

from typing import Optional

from pydantic import BaseModel, Field


class FinanceVoucherExportSettingsUpdate(BaseModel):
    enabled: Optional[bool] = None
    default_format: Optional[str] = Field(None, description="kingdee/yonyou/generic")


class AccountMappingUpdate(BaseModel):
    mapping_key: str
    account_code: str
    account_name: str
    account_side: Optional[str] = "both"
    category: Optional[str] = "project"
    is_post_acceptance: Optional[bool] = False
    description: Optional[str] = None


class VoucherPreviewQuery(BaseModel):
    period: str = Field(..., description="YYYY-MM")
    project_id: Optional[int] = None
    allocation_scheme: Optional[str] = Field(
        None, description="STANDARD_SCIENTIFIC / SIMPLE_REVENUE"
    )
