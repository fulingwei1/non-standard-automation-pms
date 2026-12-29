# -*- coding: utf-8 -*-
"""FAT/SAT 发货与终验前置门禁校验（只读）。"""

from sqlalchemy.orm import Session

from app.models.fat_sat_checklist import FatSatChecklistRun, FatSatDefect
from app.schemas.fat_sat_checklist import GateCheckResponse


class FatSatGateService:
    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id

    def check_shipment_gate(self, project_id: int) -> GateCheckResponse:
        """发货前门禁：未通过 FAT 放行则拦截。"""
        return self._check(project_id, "FAT", block_if_missing=True)

    def check_final_gate(self, project_id: int) -> GateCheckResponse:
        """终验前提示：未通过 SAT 放行则标红风险。"""
        return self._check(project_id, "SAT", block_if_missing=False)

    def _check(
        self, project_id: int, checklist_type: str, *, block_if_missing: bool
    ) -> GateCheckResponse:
        runs = (
            self.db.query(FatSatChecklistRun)
            .filter(
                FatSatChecklistRun.tenant_id == self.tenant_id,
                FatSatChecklistRun.project_id == project_id,
                FatSatChecklistRun.checklist_type == checklist_type,
            )
            .order_by(FatSatChecklistRun.id.desc())
            .all()
        )
        if not runs:
            if block_if_missing:
                return GateCheckResponse(
                    project_id=project_id,
                    checklist_type=checklist_type,
                    allowed=False,
                    risk_level="BLOCK",
                    message=f"未找到已放行的 {checklist_type} 点检单，禁止发货",
                )
            return GateCheckResponse(
                project_id=project_id,
                checklist_type=checklist_type,
                allowed=True,
                risk_level="HIGH",
                message=f"未找到已放行的 {checklist_type} 点检单，终验存在高风险",
            )

        released = next((r for r in runs if r.status == "RELEASED"), None)
        latest = runs[0]
        open_blockers = (
            self.db.query(FatSatDefect)
            .filter(
                FatSatDefect.tenant_id == self.tenant_id,
                FatSatDefect.run_id == latest.id,
                FatSatDefect.is_blocker.is_(True),
                FatSatDefect.status.in_(("OPEN", "IN_PROGRESS")),
            )
            .count()
        )

        if released:
            return GateCheckResponse(
                project_id=project_id,
                checklist_type=checklist_type,
                allowed=True,
                risk_level="OK",
                message=f"{checklist_type} 已双签放行",
                open_blocker_count=0,
                released_run_id=released.id,
                latest_run_id=latest.id,
                latest_run_status=latest.status,
            )

        if block_if_missing:
            return GateCheckResponse(
                project_id=project_id,
                checklist_type=checklist_type,
                allowed=False,
                risk_level="BLOCK",
                message=(
                    f"{checklist_type} 尚未放行"
                    + (f"，仍有 {open_blockers} 个未关闭阻塞缺陷" if open_blockers else "")
                ),
                open_blocker_count=open_blockers,
                latest_run_id=latest.id,
                latest_run_status=latest.status,
            )

        risk = "HIGH" if open_blockers or latest.status == "BLOCKED" else "MEDIUM"
        return GateCheckResponse(
            project_id=project_id,
            checklist_type=checklist_type,
            allowed=True,
            risk_level=risk,
            message=f"{checklist_type} 尚未放行，终验风险等级 {risk}",
            open_blocker_count=open_blockers,
            latest_run_id=latest.id,
            latest_run_status=latest.status,
        )
