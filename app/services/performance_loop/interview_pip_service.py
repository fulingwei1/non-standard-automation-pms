# -*- coding: utf-8 -*-
"""绩效面谈与 PIP 改进计划服务。"""

from datetime import date, datetime, timedelta
from typing import List, Optional, Tuple

from sqlalchemy.orm import Session

from app.models.performance import PerformanceInterview, PerformancePIP, PIPMilestone
from app.schemas.performance_loop import (
    C_LEVEL_OUTLINE_TEMPLATE,
    InterviewAppealRequest,
    InterviewConfirmRequest,
    InterviewCreate,
    InterviewUpdate,
    PIPCloseRequest,
    PIPCreate,
    PIPMilestoneReviewRequest,
)
from app.services.performance_loop.settings_service import (
    FEATURE_INTERVIEW_PIP,
    PerformanceLoopSettingsService,
)

_PIP_CHECKPOINT_MAP = {
    30: [15, 30],
    60: [15, 30, 60],
    90: [30, 60, 90],
}


class InterviewPIPService:
    def __init__(self, db: Session):
        self.db = db
        self.settings_svc = PerformanceLoopSettingsService(db)

    # ---------- 面谈 ----------

    def create_interview(
        self,
        tenant_id: Optional[int],
        data: InterviewCreate,
        user_id: int,
    ) -> PerformanceInterview:
        self.settings_svc.require_feature(tenant_id, FEATURE_INTERVIEW_PIP)
        outline = data.c_level_outline
        level = (data.performance_level or "").upper()
        if level in ("C", "D", "QUALIFIED", "NEEDS_IMPROVEMENT") and not outline:
            outline = C_LEVEL_OUTLINE_TEMPLATE

        interview = PerformanceInterview(
            tenant_id=tenant_id,
            employee_id=data.employee_id,
            manager_id=data.manager_id or user_id,
            period=data.period,
            performance_level=data.performance_level,
            result_id=data.result_id,
            interview_at=data.interview_at,
            strengths=data.strengths,
            weaknesses=data.weaknesses,
            development_suggestions=data.development_suggestions,
            c_level_outline=outline,
            manager_notes=data.manager_notes,
            status="DRAFT",
            created_by=user_id,
        )
        self.db.add(interview)
        self.db.commit()
        self.db.refresh(interview)
        return interview

    def update_interview(
        self,
        tenant_id: Optional[int],
        interview_id: int,
        data: InterviewUpdate,
    ) -> PerformanceInterview:
        self.settings_svc.require_feature(tenant_id, FEATURE_INTERVIEW_PIP)
        interview = self._get_interview(interview_id, tenant_id)
        if interview.status not in ("DRAFT", "SUBMITTED"):
            raise ValueError("当前状态不可编辑面谈")
        for key, value in data.model_dump(exclude_unset=True).items():
            setattr(interview, key, value)
        self.db.commit()
        self.db.refresh(interview)
        return interview

    def submit_interview(
        self, tenant_id: Optional[int], interview_id: int
    ) -> PerformanceInterview:
        self.settings_svc.require_feature(tenant_id, FEATURE_INTERVIEW_PIP)
        interview = self._get_interview(interview_id, tenant_id)
        if interview.status != "DRAFT":
            raise ValueError("仅草稿状态可提交")
        interview.status = "SUBMITTED"
        interview.manager_submitted_at = datetime.utcnow()
        self.db.commit()
        self.db.refresh(interview)
        return interview

    def employee_confirm(
        self,
        tenant_id: Optional[int],
        interview_id: int,
        employee_id: int,
        payload: InterviewConfirmRequest,
    ) -> PerformanceInterview:
        self.settings_svc.require_feature(tenant_id, FEATURE_INTERVIEW_PIP)
        interview = self._get_interview(interview_id, tenant_id)
        if interview.employee_id != employee_id:
            raise ValueError("仅本人可签字确认")
        if interview.status != "SUBMITTED":
            raise ValueError("面谈尚未提交，无法确认")
        interview.status = "EMPLOYEE_CONFIRMED"
        interview.employee_confirmed_at = datetime.utcnow()
        interview.employee_signature = payload.signature or f"user:{employee_id}"
        self.db.commit()
        self.db.refresh(interview)
        return interview

    def employee_appeal(
        self,
        tenant_id: Optional[int],
        interview_id: int,
        employee_id: int,
        payload: InterviewAppealRequest,
    ) -> PerformanceInterview:
        self.settings_svc.require_feature(tenant_id, FEATURE_INTERVIEW_PIP)
        interview = self._get_interview(interview_id, tenant_id)
        if interview.employee_id != employee_id:
            raise ValueError("仅本人可申诉")
        if interview.status not in ("SUBMITTED", "EMPLOYEE_CONFIRMED"):
            raise ValueError("当前状态不可申诉")
        interview.status = "APPEALED"
        interview.appeal_at = datetime.utcnow()
        interview.appeal_reason = payload.reason
        self.db.commit()
        self.db.refresh(interview)
        return interview

    def list_interviews(
        self,
        tenant_id: Optional[int],
        employee_id: Optional[int] = None,
        period: Optional[str] = None,
        offset: int = 0,
        limit: int = 20,
    ) -> Tuple[List[PerformanceInterview], int]:
        query = self.db.query(PerformanceInterview)
        if tenant_id is not None:
            query = query.filter(PerformanceInterview.tenant_id == tenant_id)
        if employee_id is not None:
            query = query.filter(PerformanceInterview.employee_id == employee_id)
        if period:
            query = query.filter(PerformanceInterview.period == period)
        total = query.count()
        items = (
            query.order_by(PerformanceInterview.id.desc()).offset(offset).limit(limit).all()
        )
        return items, total

    def get_interview(
        self, tenant_id: Optional[int], interview_id: int
    ) -> PerformanceInterview:
        return self._get_interview(interview_id, tenant_id)

    def get_c_level_template(self) -> str:
        return C_LEVEL_OUTLINE_TEMPLATE

    # ---------- PIP ----------

    def create_pip(
        self,
        tenant_id: Optional[int],
        data: PIPCreate,
        user_id: int,
    ) -> PerformancePIP:
        self.settings_svc.require_feature(tenant_id, FEATURE_INTERVIEW_PIP)
        level = (data.performance_level or "C").upper()
        if level not in ("C", "D", "QUALIFIED", "NEEDS_IMPROVEMENT"):
            raise ValueError("仅 C/D 级员工可发起 PIP")
        if data.duration_days not in (30, 60, 90):
            raise ValueError("PIP 天数仅支持 30/60/90")

        start = data.start_date or date.today()
        end = start + timedelta(days=data.duration_days)
        pip = PerformancePIP(
            tenant_id=tenant_id,
            interview_id=data.interview_id,
            employee_id=data.employee_id,
            manager_id=data.manager_id or user_id,
            period=data.period,
            performance_level=level if level in ("C", "D") else ("C" if level == "QUALIFIED" else "D"),
            duration_days=data.duration_days,
            start_date=start,
            end_date=end,
            improvement_goals=data.improvement_goals,
            success_criteria=data.success_criteria,
            status="ACTIVE",
            created_by=user_id,
        )
        self.db.add(pip)
        self.db.flush()

        for day in _PIP_CHECKPOINT_MAP[data.duration_days]:
            self.db.add(
                PIPMilestone(
                    tenant_id=tenant_id,
                    pip_id=pip.id,
                    checkpoint_day=day,
                    due_date=start + timedelta(days=day),
                    title=f"第 {day} 天检查点",
                    criteria=data.success_criteria,
                    status="PENDING",
                )
            )
        self.db.commit()
        self.db.refresh(pip)
        return pip

    def review_milestone(
        self,
        tenant_id: Optional[int],
        milestone_id: int,
        payload: PIPMilestoneReviewRequest,
        user_id: int,
    ) -> PIPMilestone:
        self.settings_svc.require_feature(tenant_id, FEATURE_INTERVIEW_PIP)
        milestone = (
            self.db.query(PIPMilestone).filter(PIPMilestone.id == milestone_id).first()
        )
        if not milestone:
            raise ValueError("检查点不存在")
        milestone.review_result = payload.review_result
        milestone.status = payload.status
        milestone.reviewed_at = datetime.utcnow()
        milestone.reviewed_by = user_id
        self.db.commit()
        self.db.refresh(milestone)
        return milestone

    def close_pip(
        self,
        tenant_id: Optional[int],
        pip_id: int,
        payload: PIPCloseRequest,
        user_id: int,
    ) -> PerformancePIP:
        self.settings_svc.require_feature(tenant_id, FEATURE_INTERVIEW_PIP)
        pip = self._get_pip(pip_id, tenant_id)
        if pip.status not in ("ACTIVE", "EXTENDED"):
            raise ValueError("当前 PIP 状态不可结案")
        outcome = payload.outcome.upper()
        if outcome not in ("PASSED", "EXTENDED", "TRANSFERRED", "TERMINATED"):
            raise ValueError("结案结论无效")
        pip.outcome = outcome
        pip.outcome_notes = payload.outcome_notes
        pip.status = outcome
        pip.closed_at = datetime.utcnow()
        pip.closed_by = user_id
        self.db.commit()
        self.db.refresh(pip)
        return pip

    def list_pips(
        self,
        tenant_id: Optional[int],
        employee_id: Optional[int] = None,
        status: Optional[str] = None,
        offset: int = 0,
        limit: int = 20,
    ) -> Tuple[List[PerformancePIP], int]:
        query = self.db.query(PerformancePIP)
        if tenant_id is not None:
            query = query.filter(PerformancePIP.tenant_id == tenant_id)
        if employee_id is not None:
            query = query.filter(PerformancePIP.employee_id == employee_id)
        if status:
            query = query.filter(PerformancePIP.status == status)
        total = query.count()
        items = query.order_by(PerformancePIP.id.desc()).offset(offset).limit(limit).all()
        return items, total

    def get_pip(self, tenant_id: Optional[int], pip_id: int) -> PerformancePIP:
        return self._get_pip(pip_id, tenant_id)

    def _get_interview(
        self, interview_id: int, tenant_id: Optional[int]
    ) -> PerformanceInterview:
        interview = (
            self.db.query(PerformanceInterview)
            .filter(PerformanceInterview.id == interview_id)
            .first()
        )
        if not interview:
            raise ValueError("面谈记录不存在")
        if tenant_id is not None and interview.tenant_id != tenant_id:
            raise ValueError("无权操作其他租户数据")
        return interview

    def _get_pip(self, pip_id: int, tenant_id: Optional[int]) -> PerformancePIP:
        pip = self.db.query(PerformancePIP).filter(PerformancePIP.id == pip_id).first()
        if not pip:
            raise ValueError("PIP 不存在")
        if tenant_id is not None and pip.tenant_id != tenant_id:
            raise ValueError("无权操作其他租户数据")
        return pip
