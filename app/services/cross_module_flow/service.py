# -*- coding: utf-8 -*-
"""跨模块流转编排服务门面。"""

from __future__ import annotations

from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.models.acceptance import AcceptanceOrder
from app.models.business_support import DeliveryOrder
from app.services.cross_module_flow import actions, health


class CrossModuleFlowService:
    """跨模块主干编排与健康检查服务。"""

    def __init__(self, db: Session):
        self.db = db

    def check_chain_health(
        self,
        *,
        project_id: Optional[int] = None,
        contract_id: Optional[int] = None,
        quote_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        return health.check_chain_health(
            self.db,
            project_id=project_id,
            contract_id=contract_id,
            quote_id=quote_id,
        )

    def repair_contract_project_links(self, contract_id: int) -> Dict[str, Any]:
        return actions.repair_contract_project_links(self.db, contract_id)

    def ensure_project_ready_for_bom_release(self, project_id: int) -> Dict[str, Any]:
        return actions.ensure_project_ready_for_bom_release(self.db, project_id)

    def ensure_sat_draft_after_receive(
        self,
        delivery_order: DeliveryOrder,
        *,
        created_by: Optional[int] = None,
    ) -> Optional[AcceptanceOrder]:
        return actions.ensure_sat_draft_after_receive(
            self.db, delivery_order, created_by=created_by
        )

    def cancel_open_downstream_on_project_cancel(self, project_id: int) -> Dict[str, Any]:
        return actions.cancel_open_downstream_on_project_cancel(self.db, project_id)


def get_cross_module_flow_service(db: Session) -> CrossModuleFlowService:
    return CrossModuleFlowService(db)
