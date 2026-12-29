# -*- coding: utf-8 -*-
"""ITGC 变更 / 备份 / 特权操作 / 控制点自评。"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional, Tuple

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.common.pagination import PaginationParams
from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.models.itgc_group_consolidation import (
    ItgcBackupDrill,
    ItgcChangeRequest,
    ItgcControlAssessment,
    ItgcPrivilegedOp,
)
from app.models.user import User
from app.schemas.itgc_group_consolidation import (
    ItgcBackupDrillCreate,
    ItgcChangeDeployRequest,
    ItgcChangeRequestCreate,
    ItgcControlAssessmentUpsert,
    ItgcPrivilegedOpApproveRequest,
    ItgcPrivilegedOpCreate,
    ItgcPrivilegedOpReviewRequest,
)
from app.services.itgc_group_consolidation.constants import (
    ITGC_CONTROL_MAP,
    ITGC_CONTROLS,
    compute_backup_alert,
)
from app.services.itgc_group_consolidation.helpers import tenant_get


class ItgcOpsMixin:
    db: Session

    def create_change(
        self, tenant_id: int, data: ItgcChangeRequestCreate, actor: User
    ) -> ItgcChangeRequest:
        exists = (
            self.db.query(ItgcChangeRequest)
            .filter_by(tenant_id=tenant_id, change_no=data.change_no)
            .first()
        )
        if exists:
            raise HTTPException(409, f"变更单号已存在: {data.change_no}")
        row = ItgcChangeRequest(
            tenant_id=tenant_id,
            change_no=data.change_no,
            title=data.title,
            requester_id=data.requester_id,
            developer_id=data.developer_id,
            tester_id=data.tester_id,
            status="DRAFT",
            requested_at=datetime.utcnow(),
            rollback_plan=data.rollback_plan,
            remark=data.remark,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def list_changes(
        self,
        tenant_id: int,
        pagination: PaginationParams,
        keyword: str = "",
        status: Optional[str] = None,
    ) -> Tuple[List[ItgcChangeRequest], int]:
        q = self.db.query(ItgcChangeRequest).filter_by(tenant_id=tenant_id)
        if status:
            q = q.filter(ItgcChangeRequest.status == status)
        q = apply_keyword_filter(
            q, ItgcChangeRequest, keyword, ["change_no", "title", "remark"]
        )
        q = q.order_by(ItgcChangeRequest.id.desc())
        total = q.count()
        items = apply_pagination(q, pagination.offset, pagination.limit).all()
        return items, total

    def deploy_change(
        self,
        tenant_id: int,
        change_id: int,
        data: ItgcChangeDeployRequest,
        actor: User,
    ) -> ItgcChangeRequest:
        row = tenant_get(self.db, ItgcChangeRequest, tenant_id, change_id)
        if row.status == "DEPLOYED":
            raise HTTPException(409, "变更单已上线")
        if data.deployer_id == row.developer_id:
            raise HTTPException(
                422, "SOD硬拦截：开发人与上线审批人/发布人不得为同一人"
            )
        evidence = (data.test_evidence_path or "").strip()
        if not evidence:
            raise HTTPException(422, "未附测试验证记录，禁止标记为 DEPLOYED")
        row.deployer_id = data.deployer_id
        row.test_evidence_path = evidence
        row.test_evidence_summary = data.test_evidence_summary
        row.deployed_at = data.deployed_at or datetime.utcnow()
        row.status = "DEPLOYED"
        self.db.commit()
        self.db.refresh(row)
        return row

    def create_backup_drill(
        self, tenant_id: int, data: ItgcBackupDrillCreate, actor: User
    ) -> ItgcBackupDrill:
        alert = compute_backup_alert(data.last_drill_at, data.next_drill_due)
        row = ItgcBackupDrill(
            tenant_id=tenant_id,
            backup_object=data.backup_object,
            backup_cycle=data.backup_cycle,
            last_backup_status=data.last_backup_status,
            last_backup_at=data.last_backup_at,
            last_drill_at=data.last_drill_at,
            next_drill_due=data.next_drill_due,
            rto_hours=data.rto_hours,
            rpo_hours=data.rpo_hours,
            evidence_path=data.evidence_path,
            signer_id=data.signer_id,
            alert_status=alert,
            remark=data.remark,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def list_backup_drills(
        self,
        tenant_id: int,
        pagination: PaginationParams,
        keyword: str = "",
        alert_only: bool = False,
    ) -> Tuple[List[ItgcBackupDrill], int]:
        rows = self.db.query(ItgcBackupDrill).filter_by(tenant_id=tenant_id).all()
        dirty = False
        for r in rows:
            new_alert = compute_backup_alert(r.last_drill_at, r.next_drill_due)
            if r.alert_status != new_alert:
                r.alert_status = new_alert
                dirty = True
        if dirty:
            self.db.commit()

        q = self.db.query(ItgcBackupDrill).filter_by(tenant_id=tenant_id)
        if alert_only:
            q = q.filter(ItgcBackupDrill.alert_status.in_(["RED", "YELLOW"]))
        q = apply_keyword_filter(
            q, ItgcBackupDrill, keyword, ["backup_object", "remark"]
        )
        q = q.order_by(ItgcBackupDrill.id.desc())
        total = q.count()
        items = apply_pagination(q, pagination.offset, pagination.limit).all()
        return items, total

    def record_backup_drill(
        self,
        tenant_id: int,
        drill_id: int,
        last_drill_at: date,
        next_drill_due: Optional[date],
        rto_hours: Optional[Decimal],
        rpo_hours: Optional[Decimal],
        evidence_path: Optional[str],
        signer_id: Optional[int],
    ) -> ItgcBackupDrill:
        row = tenant_get(self.db, ItgcBackupDrill, tenant_id, drill_id)
        row.last_drill_at = last_drill_at
        row.next_drill_due = next_drill_due
        row.rto_hours = rto_hours
        row.rpo_hours = rpo_hours
        if evidence_path:
            row.evidence_path = evidence_path
        if signer_id:
            row.signer_id = signer_id
        row.alert_status = compute_backup_alert(row.last_drill_at, row.next_drill_due)
        self.db.commit()
        self.db.refresh(row)
        return row

    def create_privileged_op(
        self, tenant_id: int, data: ItgcPrivilegedOpCreate, actor: User
    ) -> ItgcPrivilegedOp:
        exists = (
            self.db.query(ItgcPrivilegedOp)
            .filter_by(tenant_id=tenant_id, ticket_no=data.ticket_no)
            .first()
        )
        if exists:
            raise HTTPException(409, f"工单号已存在: {data.ticket_no}")
        row = ItgcPrivilegedOp(
            tenant_id=tenant_id,
            ticket_no=data.ticket_no,
            target_system=data.target_system,
            operation_summary=data.operation_summary,
            requester_id=data.requester_id,
            status="PENDING",
            before_snapshot=data.before_snapshot,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def approve_privileged_op(
        self,
        tenant_id: int,
        op_id: int,
        data: ItgcPrivilegedOpApproveRequest,
        actor: User,
    ) -> ItgcPrivilegedOp:
        row = tenant_get(self.db, ItgcPrivilegedOp, tenant_id, op_id)
        if row.status != "PENDING":
            raise HTTPException(422, f"当前状态不可审批: {row.status}")
        if data.approver_id == row.requester_id:
            raise HTTPException(422, "SOD硬拦截：申请人与审批人不得为同一人")
        row.approver_id = data.approver_id
        row.approved_at = datetime.utcnow()
        row.status = "APPROVED"
        if data.after_snapshot is not None:
            row.after_snapshot = data.after_snapshot
        self.db.commit()
        self.db.refresh(row)
        return row

    def execute_privileged_op(
        self,
        tenant_id: int,
        op_id: int,
        after_snapshot: str,
        actor: User,
    ) -> ItgcPrivilegedOp:
        row = tenant_get(self.db, ItgcPrivilegedOp, tenant_id, op_id)
        if row.status != "APPROVED":
            raise HTTPException(422, "禁止未经审批的后台改数，须先完成审批")
        row.after_snapshot = after_snapshot
        row.executed_at = datetime.utcnow()
        row.status = "EXECUTED"
        self.db.commit()
        self.db.refresh(row)
        return row

    def review_privileged_op(
        self,
        tenant_id: int,
        op_id: int,
        data: ItgcPrivilegedOpReviewRequest,
        actor: User,
    ) -> ItgcPrivilegedOp:
        row = tenant_get(self.db, ItgcPrivilegedOp, tenant_id, op_id)
        if row.status != "EXECUTED":
            raise HTTPException(422, "仅已执行工单可复核")
        if data.reviewer_id in {row.requester_id, row.approver_id}:
            raise HTTPException(422, "SOD硬拦截：复核人不得与申请人/审批人相同")
        row.reviewer_id = data.reviewer_id
        row.reviewed_at = datetime.utcnow()
        self.db.commit()
        self.db.refresh(row)
        return row

    def list_privileged_ops(
        self,
        tenant_id: int,
        pagination: PaginationParams,
        keyword: str = "",
    ) -> Tuple[List[ItgcPrivilegedOp], int]:
        q = self.db.query(ItgcPrivilegedOp).filter_by(tenant_id=tenant_id)
        q = apply_keyword_filter(
            q,
            ItgcPrivilegedOp,
            keyword,
            ["ticket_no", "target_system", "operation_summary"],
        )
        q = q.order_by(ItgcPrivilegedOp.id.desc())
        total = q.count()
        return apply_pagination(q, pagination.offset, pagination.limit).all(), total

    def upsert_control_assessment(
        self, tenant_id: int, data: ItgcControlAssessmentUpsert, actor: User
    ) -> ItgcControlAssessment:
        name = ITGC_CONTROL_MAP.get(data.control_code)
        if not name:
            raise HTTPException(422, f"无效控制点: {data.control_code}")
        row = (
            self.db.query(ItgcControlAssessment)
            .filter_by(
                tenant_id=tenant_id,
                period=data.period,
                control_code=data.control_code,
            )
            .first()
        )
        if row is None:
            row = ItgcControlAssessment(
                tenant_id=tenant_id,
                period=data.period,
                control_code=data.control_code,
                control_name=name,
            )
            self.db.add(row)
        row.control_name = name
        row.effectiveness = data.effectiveness
        row.defect_no = data.defect_no
        row.remediation_status = data.remediation_status
        row.evidence_path = data.evidence_path
        row.remark = data.remark
        row.assessed_by = actor.id
        row.assessed_at = datetime.utcnow()
        self.db.commit()
        self.db.refresh(row)
        return row

    def list_control_assessments(
        self, tenant_id: int, period: str
    ) -> List[ItgcControlAssessment]:
        existing = (
            self.db.query(ItgcControlAssessment)
            .filter_by(tenant_id=tenant_id, period=period)
            .all()
        )
        by_code = {r.control_code: r for r in existing}
        result: List[ItgcControlAssessment] = []
        for code, name in ITGC_CONTROLS:
            if code in by_code:
                result.append(by_code[code])
            else:
                result.append(
                    ItgcControlAssessment(
                        id=0,
                        tenant_id=tenant_id,
                        period=period,
                        control_code=code,
                        control_name=name,
                        effectiveness="NOT_TESTED",
                        remediation_status="N_A",
                    )
                )
        return result
