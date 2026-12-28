# -*- coding: utf-8 -*-
"""研发立项→阶段评审→结题归档服务。"""

from datetime import datetime, timezone
from typing import List, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.models.rd_tax_ledger import RdTaxMilestoneReview, RdTaxProject
from app.services.rd_tax_ledger.constants import (
    MILESTONE_CONCLUSIONS,
    MILESTONE_TYPES,
)


class RdTaxProjectService:
    def __init__(self, db: Session):
        self.db = db

    def _tenant_query(self, tenant_id: int):
        return self.db.query(RdTaxProject).filter(
            RdTaxProject.tenant_id == tenant_id,
            RdTaxProject.is_active.is_(True),
        )

    def get(self, tenant_id: int, project_id: int) -> RdTaxProject:
        project = self._tenant_query(tenant_id).filter(RdTaxProject.id == project_id).first()
        if not project:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail="研发立项不存在")
        return project

    def list_projects(
        self,
        tenant_id: int,
        keyword: Optional[str],
        project_status: Optional[str],
        offset: int,
        limit: int,
    ):
        query = self._tenant_query(tenant_id)
        if project_status:
            query = query.filter(RdTaxProject.status == project_status)
        query = apply_keyword_filter(
            query, RdTaxProject, keyword, ["initiation_no", "project_name"]
        )
        total = query.count()
        items = apply_pagination(
            query.order_by(RdTaxProject.id.desc()), offset, limit
        ).all()
        return items, total

    def create(self, tenant_id: int, data: dict) -> RdTaxProject:
        if data["planned_end_date"] < data["planned_start_date"]:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="结束日期不能早于开始日期")
        exists = (
            self.db.query(RdTaxProject)
            .filter(
                RdTaxProject.tenant_id == tenant_id,
                RdTaxProject.initiation_no == data["initiation_no"],
            )
            .first()
        )
        if exists:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="立项编号已存在")
        project = RdTaxProject(
            tenant_id=tenant_id,
            status="DRAFT",
            approval_status="PENDING",
            **data,
        )
        self.db.add(project)
        self.db.commit()
        self.db.refresh(project)
        return project

    def update(self, tenant_id: int, project_id: int, data: dict) -> RdTaxProject:
        project = self.get(tenant_id, project_id)
        if project.status in ("CLOSED", "TERMINATED"):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="已结题项目不可修改")
        for key, value in data.items():
            if value is not None:
                setattr(project, key, value)
        self.db.commit()
        self.db.refresh(project)
        return project

    def submit_approval(self, tenant_id: int, project_id: int) -> RdTaxProject:
        project = self.get(tenant_id, project_id)
        if project.status not in ("DRAFT", "PENDING_APPROVAL"):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="当前状态不可提交审批")
        project.status = "PENDING_APPROVAL"
        project.approval_status = "PENDING"
        self.db.commit()
        self.db.refresh(project)
        return project

    def approve(
        self, tenant_id: int, project_id: int, approved: bool, comment: Optional[str]
    ) -> RdTaxProject:
        project = self.get(tenant_id, project_id)
        if project.status != "PENDING_APPROVAL":
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="仅待审批项目可审批")
        if approved:
            project.approval_status = "APPROVED"
            project.status = "APPROVED"
            project.approved_at = datetime.now(timezone.utc)
            project.approval_comment = comment
        else:
            project.approval_status = "REJECTED"
            project.status = "DRAFT"
            project.approval_comment = comment
        self.db.commit()
        self.db.refresh(project)
        return project

    def start(self, tenant_id: int, project_id: int) -> RdTaxProject:
        project = self.get(tenant_id, project_id)
        if project.status != "APPROVED":
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="仅已立项项目可启动")
        project.status = "IN_PROGRESS"
        if not project.actual_start_date:
            project.actual_start_date = datetime.now(timezone.utc).date()
        self.db.commit()
        self.db.refresh(project)
        return project

    def close(
        self,
        tenant_id: int,
        project_id: int,
        closure_result: Optional[str],
        closure_failure_reason: Optional[str],
        terminated: bool,
    ) -> RdTaxProject:
        project = self.get(tenant_id, project_id)
        if project.status not in ("APPROVED", "IN_PROGRESS"):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="当前状态不可结题")
        project.status = "TERMINATED" if terminated else "CLOSED"
        project.closure_result = closure_result
        project.closure_failure_reason = closure_failure_reason
        project.closed_at = datetime.now(timezone.utc)
        project.actual_end_date = datetime.now(timezone.utc).date()
        self.db.commit()
        self.db.refresh(project)
        return project

    def add_milestone(
        self, tenant_id: int, project_id: int, data: dict
    ) -> RdTaxMilestoneReview:
        project = self.get(tenant_id, project_id)
        if project.status in ("DRAFT", "CLOSED", "TERMINATED"):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="当前状态不可新增评审")
        if data["review_type"] not in MILESTONE_TYPES:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="无效的评审类型")
        if data["conclusion"] not in MILESTONE_CONCLUSIONS:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="无效的评审结论")
        review = RdTaxMilestoneReview(
            tenant_id=tenant_id,
            project_id=project.id,
            **data,
        )
        self.db.add(review)
        self.db.commit()
        self.db.refresh(review)
        return review

    def list_milestones(
        self, tenant_id: int, project_id: int
    ) -> List[RdTaxMilestoneReview]:
        self.get(tenant_id, project_id)
        return (
            self.db.query(RdTaxMilestoneReview)
            .filter(
                RdTaxMilestoneReview.tenant_id == tenant_id,
                RdTaxMilestoneReview.project_id == project_id,
            )
            .order_by(RdTaxMilestoneReview.review_date.desc())
            .all()
        )

    def dashboard_counts(self, tenant_id: int) -> dict:
        q = self._tenant_query(tenant_id)
        total = q.count()
        in_progress = q.filter(RdTaxProject.status == "IN_PROGRESS").count()
        closed = q.filter(RdTaxProject.status.in_(("CLOSED", "TERMINATED"))).count()
        return {
            "project_total": total,
            "project_in_progress": in_progress,
            "project_closed": closed,
        }
