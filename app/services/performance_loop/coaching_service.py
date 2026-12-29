# -*- coding: utf-8 -*-
"""1对1 辅导与 Check-in 服务。"""

from datetime import datetime
from typing import List, Optional

from sqlalchemy.orm import Session

from app.models.performance import CoachingActionItem, PerformanceCoachingSession
from app.schemas.performance_loop import (
    CoachingSessionCreate,
    CoachingSessionUpdate,
)
from app.services.performance_loop.goal_alignment_service import derive_confidence_status
from app.services.performance_loop.settings_service import (
    FEATURE_COACHING,
    PerformanceLoopSettingsService,
)


class CoachingService:
    def __init__(self, db: Session):
        self.db = db
        self.settings_svc = PerformanceLoopSettingsService(db)

    def create_session(
        self,
        tenant_id: Optional[int],
        data: CoachingSessionCreate,
        user_id: int,
    ) -> PerformanceCoachingSession:
        self.settings_svc.require_feature(tenant_id, FEATURE_COACHING)
        confidence_status = data.confidence_status
        if data.confidence_score is not None and not confidence_status:
            confidence_status = derive_confidence_status(data.confidence_score)

        session = PerformanceCoachingSession(
            tenant_id=tenant_id,
            employee_id=data.employee_id,
            manager_id=data.manager_id or user_id,
            session_type=data.session_type or "ONE_ON_ONE",
            period=data.period,
            session_date=data.session_date,
            goal_type=data.goal_type,
            goal_id=data.goal_id,
            progress_summary=data.progress_summary,
            confidence_score=data.confidence_score,
            confidence_status=confidence_status,
            risks_blockers=data.risks_blockers,
            coaching_feedback=data.coaching_feedback,
            next_actions=data.next_actions,
            status="DRAFT",
            created_by=user_id,
        )
        self.db.add(session)
        self.db.flush()

        for item in data.action_items or []:
            self.db.add(
                CoachingActionItem(
                    tenant_id=tenant_id,
                    session_id=session.id,
                    title=item.title,
                    description=item.description,
                    owner_id=item.owner_id or data.employee_id,
                    due_date=item.due_date,
                    status="OPEN",
                )
            )
        self.db.commit()
        self.db.refresh(session)
        return session

    def update_session(
        self,
        tenant_id: Optional[int],
        session_id: int,
        data: CoachingSessionUpdate,
    ) -> PerformanceCoachingSession:
        self.settings_svc.require_feature(tenant_id, FEATURE_COACHING)
        session = self._get(session_id, tenant_id)
        payload = data.model_dump(exclude_unset=True)
        if "confidence_score" in payload and payload["confidence_score"] is not None:
            if "confidence_status" not in payload or not payload.get("confidence_status"):
                payload["confidence_status"] = derive_confidence_status(
                    payload["confidence_score"]
                )
        for key, value in payload.items():
            setattr(session, key, value)
        self.db.commit()
        self.db.refresh(session)
        return session

    def complete_session(
        self, tenant_id: Optional[int], session_id: int
    ) -> PerformanceCoachingSession:
        self.settings_svc.require_feature(tenant_id, FEATURE_COACHING)
        session = self._get(session_id, tenant_id)
        session.status = "COMPLETED"
        self.db.commit()
        self.db.refresh(session)
        return session

    def list_sessions(
        self,
        tenant_id: Optional[int],
        employee_id: Optional[int] = None,
        manager_id: Optional[int] = None,
        period: Optional[str] = None,
        offset: int = 0,
        limit: int = 20,
    ) -> tuple[List[PerformanceCoachingSession], int]:
        query = self.db.query(PerformanceCoachingSession)
        if tenant_id is not None:
            query = query.filter(PerformanceCoachingSession.tenant_id == tenant_id)
        if employee_id is not None:
            query = query.filter(PerformanceCoachingSession.employee_id == employee_id)
        if manager_id is not None:
            query = query.filter(PerformanceCoachingSession.manager_id == manager_id)
        if period:
            query = query.filter(PerformanceCoachingSession.period == period)
        total = query.count()
        items = (
            query.order_by(PerformanceCoachingSession.session_date.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )
        return items, total

    def get_session(
        self, tenant_id: Optional[int], session_id: int
    ) -> PerformanceCoachingSession:
        return self._get(session_id, tenant_id)

    def complete_action_item(
        self, tenant_id: Optional[int], item_id: int
    ) -> CoachingActionItem:
        self.settings_svc.require_feature(tenant_id, FEATURE_COACHING)
        item = self.db.query(CoachingActionItem).filter(CoachingActionItem.id == item_id).first()
        if not item:
            raise ValueError("行动项不存在")
        item.status = "DONE"
        item.completed_at = datetime.utcnow()
        self.db.commit()
        self.db.refresh(item)
        return item

    def _get(self, session_id: int, tenant_id: Optional[int]) -> PerformanceCoachingSession:
        session = (
            self.db.query(PerformanceCoachingSession)
            .filter(PerformanceCoachingSession.id == session_id)
            .first()
        )
        if not session:
            raise ValueError("辅导记录不存在")
        if tenant_id is not None and session.tenant_id != tenant_id:
            raise ValueError("无权操作其他租户数据")
        return session
