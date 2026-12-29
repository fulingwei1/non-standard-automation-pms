# -*- coding: utf-8 -*-
"""设计评审门禁：创建、提交、三方会签与冻结资格判定。"""

from datetime import datetime
from typing import Any, Dict, Optional, Set

from fastapi import HTTPException
from sqlalchemy.orm import Session, joinedload

from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.models.design_review_gate import (
    ALLOW_FREEZE_CONCLUSIONS,
    CONCLUSION_PENDING,
    CONCLUSION_REJECT,
    DISCIPLINES,
    DesignReviewGate,
    DesignReviewSignoff,
)
from app.models.project import Project
from app.models.user import User
from app.schemas.design_review_gate import DesignReviewGateCreate, DesignReviewSignoffRequest


class DesignReviewGateError(Exception):
    """带错误码的业务异常。"""

    def __init__(self, error_code: str, message: str, http_status: int = 400):
        self.error_code = error_code
        self.message = message
        self.http_status = http_status
        super().__init__(message)

    def to_http(self) -> HTTPException:
        return HTTPException(
            status_code=self.http_status,
            detail={"error_code": self.error_code, "message": self.message},
        )


class DesignReviewGateService:
    """设计评审门禁服务。"""

    def __init__(self, db: Session, tenant_id: int, actor: User):
        self.db = db
        self.tenant_id = tenant_id
        self.actor = actor

    def create(self, data: DesignReviewGateCreate) -> DesignReviewGate:
        self._assert_project(data.project_id)
        disciplines = self._validate_assignees(data.assignees)
        review_no = self._next_review_no()
        review = DesignReviewGate(
            tenant_id=self.tenant_id,
            review_no=review_no,
            title=data.title.strip(),
            project_id=data.project_id,
            machine_id=data.machine_id,
            bom_id=data.bom_id,
            status="DRAFT",
            remark=data.remark,
            created_by=self.actor.id,
        )
        self.db.add(review)
        self.db.flush()
        for item in data.assignees:
            self.db.add(
                DesignReviewSignoff(
                    tenant_id=self.tenant_id,
                    review_id=review.id,
                    discipline=item.discipline.upper(),
                    assignee_id=item.assignee_id,
                    conclusion=CONCLUSION_PENDING,
                )
            )
        if set(disciplines) != set(DISCIPLINES):
            raise DesignReviewGateError(
                "INVALID_ASSIGNEES", "必须且只能指定机/电/软三方责任人"
            )
        self.db.commit()
        return self.get(review.id)

    def list_reviews(
        self,
        *,
        keyword: Optional[str],
        project_id: Optional[int],
        status_filter: Optional[str],
        assignee_only: bool,
        offset: int,
        limit: int,
    ) -> Dict[str, Any]:
        q = (
            self.db.query(DesignReviewGate)
            .options(joinedload(DesignReviewGate.signoffs))
            .filter(DesignReviewGate.tenant_id == self.tenant_id)
        )
        if project_id:
            q = q.filter(DesignReviewGate.project_id == project_id)
        if status_filter:
            q = q.filter(DesignReviewGate.status == status_filter.upper())
        if assignee_only:
            q = (
                q.join(DesignReviewSignoff)
                .filter(
                    DesignReviewSignoff.assignee_id == self.actor.id,
                    DesignReviewSignoff.conclusion == CONCLUSION_PENDING,
                    DesignReviewGate.status == "PENDING",
                )
                .distinct()
            )
        q = apply_keyword_filter(
            q, DesignReviewGate, keyword, ["review_no", "title", "remark"]
        )
        total = q.count()
        rows = (
            apply_pagination(q.order_by(DesignReviewGate.id.desc()), offset, limit)
            .all()
        )
        return {"items": [self._to_dict(r) for r in rows], "total": total}

    def get(self, review_id: int) -> DesignReviewGate:
        review = (
            self.db.query(DesignReviewGate)
            .options(joinedload(DesignReviewGate.signoffs))
            .filter(
                DesignReviewGate.id == review_id,
                DesignReviewGate.tenant_id == self.tenant_id,
            )
            .first()
        )
        if not review:
            raise DesignReviewGateError(
                "REVIEW_NOT_FOUND", "设计评审门禁单不存在", 404
            )
        return review

    def submit(self, review_id: int) -> DesignReviewGate:
        review = self.get(review_id)
        if review.status != "DRAFT":
            raise DesignReviewGateError(
                "INVALID_STATUS", "仅草稿状态可提交会签"
            )
        if len(review.signoffs) != 3:
            raise DesignReviewGateError(
                "INCOMPLETE_ASSIGNEES", "三方责任人未配置完整"
            )
        review.status = "PENDING"
        review.submitted_at = datetime.now()
        self.db.commit()
        return self.get(review_id)

    def signoff(
        self, review_id: int, discipline: str, data: DesignReviewSignoffRequest
    ) -> DesignReviewGate:
        review = self.get(review_id)
        if review.status != "PENDING":
            raise DesignReviewGateError(
                "INVALID_STATUS", "仅待会签状态可签署"
            )
        disc = discipline.upper()
        if disc not in DISCIPLINES:
            raise DesignReviewGateError("INVALID_DISCIPLINE", "无效专业类型")
        conclusion = data.conclusion.upper()
        if conclusion not in ALLOW_FREEZE_CONCLUSIONS | {CONCLUSION_REJECT}:
            raise DesignReviewGateError(
                "INVALID_CONCLUSION", "结论须为 PASS/CONDITIONAL/REJECT"
            )
        slot = next((s for s in review.signoffs if s.discipline == disc), None)
        if not slot:
            raise DesignReviewGateError("SIGNOFF_NOT_FOUND", "会签槽位不存在", 404)
        if slot.assignee_id != self.actor.id and not self.actor.is_superuser:
            raise DesignReviewGateError(
                "NOT_ASSIGNEE", "仅该专业责任人可会签", 403
            )
        if slot.conclusion != CONCLUSION_PENDING:
            raise DesignReviewGateError("ALREADY_SIGNED", "该专业已完成会签")
        slot.conclusion = conclusion
        slot.comments = data.comments
        slot.signed_by = self.actor.id
        slot.signed_at = datetime.now()
        self._refresh_status(review)
        self.db.commit()
        return self.get(review_id)

    def gate_status(self, review_id: int) -> Dict[str, Any]:
        review = self.get(review_id)
        pending, rejects = self._pending_and_rejects(review)
        can_freeze = self.can_freeze(review)
        if can_freeze:
            message = "三方会签已通过，允许冻结 BOM 基线"
        elif rejects:
            message = f"存在驳回专业：{', '.join(rejects)}，禁止冻结"
        elif pending:
            message = f"待会签专业：{', '.join(pending)}，禁止冻结"
        else:
            message = "门禁未通过，禁止冻结"
        return {
            "review_id": review.id,
            "status": review.status,
            "can_freeze_bom": can_freeze,
            "pending_disciplines": pending,
            "reject_disciplines": rejects,
            "message": message,
        }

    def can_freeze(self, review: DesignReviewGate) -> bool:
        if review.tenant_id != self.tenant_id:
            return False
        if review.status not in ("PASSED", "CONDITIONAL"):
            return False
        if len(review.signoffs) != 3:
            return False
        return all(s.conclusion in ALLOW_FREEZE_CONCLUSIONS for s in review.signoffs)

    def _refresh_status(self, review: DesignReviewGate) -> None:
        from app.models.design_review_gate import CONCLUSION_CONDITIONAL

        pending, rejects = self._pending_and_rejects(review)
        if pending:
            review.status = "PENDING"
            return
        if rejects:
            review.status = "REJECTED"
            review.completed_at = datetime.now()
            return
        conclusions = {s.conclusion for s in review.signoffs}
        review.status = (
            "CONDITIONAL" if CONCLUSION_CONDITIONAL in conclusions else "PASSED"
        )
        review.completed_at = datetime.now()

    @staticmethod
    def _pending_and_rejects(review: DesignReviewGate):
        pending = [
            s.discipline for s in review.signoffs if s.conclusion == CONCLUSION_PENDING
        ]
        rejects = [
            s.discipline for s in review.signoffs if s.conclusion == CONCLUSION_REJECT
        ]
        return pending, rejects

    def _assert_project(self, project_id: int) -> None:
        project = (
            self.db.query(Project)
            .filter(Project.id == project_id, Project.tenant_id == self.tenant_id)
            .first()
        )
        if not project:
            # 部分环境 Project.tenant_id 可空，回退按 id 校验
            project = self.db.query(Project).filter(Project.id == project_id).first()
            if not project:
                raise DesignReviewGateError("PROJECT_NOT_FOUND", "项目不存在", 404)

    def _validate_assignees(self, assignees) -> Set[str]:
        seen: Set[str] = set()
        for item in assignees:
            disc = item.discipline.upper()
            if disc not in DISCIPLINES:
                raise DesignReviewGateError(
                    "INVALID_DISCIPLINE", f"无效专业: {item.discipline}"
                )
            if disc in seen:
                raise DesignReviewGateError(
                    "DUPLICATE_DISCIPLINE", f"专业重复: {disc}"
                )
            seen.add(disc)
            user = (
                self.db.query(User)
                .filter(User.id == item.assignee_id, User.is_active.is_(True))
                .first()
            )
            if not user:
                raise DesignReviewGateError(
                    "ASSIGNEE_NOT_FOUND", f"责任人不存在: {item.assignee_id}", 404
                )
        return seen

    def _next_review_no(self) -> str:
        prefix = f"DRG{datetime.now().strftime('%y%m%d')}"
        like = f"{prefix}%"
        last = (
            self.db.query(DesignReviewGate)
            .filter(
                DesignReviewGate.tenant_id == self.tenant_id,
                DesignReviewGate.review_no.like(like),
            )
            .order_by(DesignReviewGate.review_no.desc())
            .first()
        )
        seq = 1
        if last and last.review_no.startswith(prefix):
            try:
                seq = int(last.review_no[len(prefix) :]) + 1
            except ValueError:
                seq = 1
        return f"{prefix}{seq:03d}"

    def _to_dict(self, review: DesignReviewGate) -> Dict[str, Any]:
        return {
            "id": review.id,
            "review_no": review.review_no,
            "title": review.title,
            "project_id": review.project_id,
            "machine_id": review.machine_id,
            "bom_id": review.bom_id,
            "status": review.status,
            "remark": review.remark,
            "created_by": review.created_by,
            "submitted_at": review.submitted_at,
            "completed_at": review.completed_at,
            "created_at": review.created_at,
            "signoffs": [
                {
                    "id": s.id,
                    "discipline": s.discipline,
                    "assignee_id": s.assignee_id,
                    "conclusion": s.conclusion,
                    "comments": s.comments,
                    "signed_by": s.signed_by,
                    "signed_at": s.signed_at,
                }
                for s in (review.signoffs or [])
            ],
            "can_freeze_bom": self.can_freeze(review),
        }
