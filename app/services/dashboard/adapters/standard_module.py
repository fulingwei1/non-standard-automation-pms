# -*- coding: utf-8 -*-
"""标准模块知识资产看板适配器。"""

from typing import List

from fastapi import HTTPException

from app.schemas.dashboard import DashboardStatCard, DashboardWidget
from app.services.dashboard.dashboard_adapter import DashboardAdapter, register_dashboard
from app.services.standard_module.analytics_service import ModuleAnalyticsService
from app.services.standard_module.tenant import require_tenant_id


@register_dashboard
class StandardModuleDashboardAdapter(DashboardAdapter):
    """模块复用与知识资产统一工作台入口。"""

    @property
    def module_id(self) -> str:
        return "standard_module"

    @property
    def module_name(self) -> str:
        return "模块复用与知识资产"

    @property
    def supported_roles(self) -> List[str]:
        return ["engineer", "pm", "pmo", "admin", "gm"]

    def get_stats(self) -> List[DashboardStatCard]:
        overview = self._overview()
        inv = overview.get("asset_inventory") or {}
        return [
            DashboardStatCard(
                key="published_module_count",
                label="已发布标准模块",
                value=int(inv.get("published_module_count") or 0),
                unit="个",
                icon="boxes",
                color="blue",
            ),
            DashboardStatCard(
                key="active_version_count",
                label="活跃版本",
                value=int(inv.get("active_version_count") or 0),
                unit="个",
                icon="layers",
                color="green",
            ),
            DashboardStatCard(
                key="pending_candidate_count",
                label="候选池待审",
                value=int(inv.get("pending_candidate_count") or 0),
                unit="个",
                icon="inbox",
                color="orange",
            ),
            DashboardStatCard(
                key="active_reuse_rate",
                label="活跃复用率",
                value=round(float(inv.get("active_reuse_rate") or 0) * 100, 1),
                unit="%",
                icon="repeat",
                color="purple",
            ),
        ]

    def get_widgets(self) -> List[DashboardWidget]:
        overview = self._overview()
        return [
            DashboardWidget(
                widget_id="module_asset_inventory",
                widget_type="stat",
                title="模块库资产盘点",
                data=overview.get("asset_inventory") or {},
            )
        ]

    def _overview(self) -> dict:
        try:
            tenant_id = require_tenant_id(self.current_user)
        except HTTPException:
            return {"asset_inventory": {}}
        return ModuleAnalyticsService(self.db, tenant_id).overview()
