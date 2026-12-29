# -*- coding: utf-8 -*-
"""目标对齐与信心指数服务。"""

from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from sqlalchemy.orm import Session

from app.models.performance import GoalAlignmentLink, GoalConfidenceRecord
from app.schemas.performance_loop import GoalAlignmentCreate, GoalConfidenceCreate
from app.services.performance_loop.settings_service import (
    FEATURE_GOAL_ALIGNMENT,
    PerformanceLoopSettingsService,
)


def derive_confidence_status(score: Decimal) -> str:
    """0-10 信心指数 → 绿黄红。"""
    value = float(score)
    if value >= 7:
        return "GREEN"
    if value >= 4:
        return "YELLOW"
    return "RED"


class GoalAlignmentService:
    def __init__(self, db: Session):
        self.db = db
        self.settings_svc = PerformanceLoopSettingsService(db)

    def create_link(
        self,
        tenant_id: Optional[int],
        data: GoalAlignmentCreate,
        user_id: int,
    ) -> GoalAlignmentLink:
        self.settings_svc.require_feature(tenant_id, FEATURE_GOAL_ALIGNMENT)
        link = GoalAlignmentLink(
            tenant_id=tenant_id,
            source_type=data.source_type,
            source_id=data.source_id,
            target_type=data.target_type,
            target_id=data.target_id,
            alignment_type=data.alignment_type or "LATERAL",
            note=data.note,
            created_by=user_id,
            is_active=1,
        )
        self.db.add(link)
        self.db.commit()
        self.db.refresh(link)
        return link

    def list_links(
        self,
        tenant_id: Optional[int],
        goal_type: Optional[str] = None,
        goal_id: Optional[int] = None,
        alignment_type: Optional[str] = None,
        offset: int = 0,
        limit: int = 20,
    ) -> tuple[List[GoalAlignmentLink], int]:
        query = self.db.query(GoalAlignmentLink).filter(GoalAlignmentLink.is_active == 1)
        if tenant_id is not None:
            query = query.filter(GoalAlignmentLink.tenant_id == tenant_id)
        if goal_type and goal_id is not None:
            query = query.filter(
                (
                    (GoalAlignmentLink.source_type == goal_type)
                    & (GoalAlignmentLink.source_id == goal_id)
                )
                | (
                    (GoalAlignmentLink.target_type == goal_type)
                    & (GoalAlignmentLink.target_id == goal_id)
                )
            )
        if alignment_type:
            query = query.filter(GoalAlignmentLink.alignment_type == alignment_type)
        total = query.count()
        items = (
            query.order_by(GoalAlignmentLink.id.desc()).offset(offset).limit(limit).all()
        )
        return items, total

    def deactivate_link(self, tenant_id: Optional[int], link_id: int) -> GoalAlignmentLink:
        self.settings_svc.require_feature(tenant_id, FEATURE_GOAL_ALIGNMENT)
        link = self.db.query(GoalAlignmentLink).filter(GoalAlignmentLink.id == link_id).first()
        if not link:
            raise ValueError("对齐关联不存在")
        if tenant_id is not None and link.tenant_id != tenant_id:
            raise ValueError("无权操作其他租户数据")
        link.is_active = 0
        self.db.commit()
        self.db.refresh(link)
        return link

    def record_confidence(
        self,
        tenant_id: Optional[int],
        data: GoalConfidenceCreate,
        user_id: int,
    ) -> GoalConfidenceRecord:
        self.settings_svc.require_feature(tenant_id, FEATURE_GOAL_ALIGNMENT)
        status = data.confidence_status or derive_confidence_status(data.confidence_score)

        # 将旧当前记录置为历史
        self.db.query(GoalConfidenceRecord).filter(
            GoalConfidenceRecord.goal_type == data.goal_type,
            GoalConfidenceRecord.goal_id == data.goal_id,
            GoalConfidenceRecord.is_current == 1,
        ).update({"is_current": 0}, synchronize_session=False)

        record = GoalConfidenceRecord(
            tenant_id=tenant_id,
            goal_type=data.goal_type,
            goal_id=data.goal_id,
            confidence_score=data.confidence_score,
            confidence_status=status,
            comment=data.comment,
            recorded_by=user_id,
            recorded_at=datetime.utcnow(),
            is_current=1,
        )
        self.db.add(record)
        self.db.commit()
        self.db.refresh(record)
        return record

    def get_current_confidence(
        self, goal_type: str, goal_id: int
    ) -> Optional[GoalConfidenceRecord]:
        return (
            self.db.query(GoalConfidenceRecord)
            .filter(
                GoalConfidenceRecord.goal_type == goal_type,
                GoalConfidenceRecord.goal_id == goal_id,
                GoalConfidenceRecord.is_current == 1,
            )
            .first()
        )

    def list_confidence_history(
        self, goal_type: str, goal_id: int, offset: int = 0, limit: int = 20
    ) -> tuple[List[GoalConfidenceRecord], int]:
        query = self.db.query(GoalConfidenceRecord).filter(
            GoalConfidenceRecord.goal_type == goal_type,
            GoalConfidenceRecord.goal_id == goal_id,
        )
        total = query.count()
        items = (
            query.order_by(GoalConfidenceRecord.id.desc()).offset(offset).limit(limit).all()
        )
        return items, total
