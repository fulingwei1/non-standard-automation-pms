# -*- coding: utf-8 -*-
"""外协机加工序进度追踪与超期预警。"""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.models.outsourcing_iqc import (
    OutsourcingMachiningStageLog,
    OutsourcingMachiningTrack,
)
from app.models.user import User
from app.services.outsourcing_iqc import alerts, codes, constants as C
from app.services.outsourcing_iqc.query_utils import (
    apply_tenant,
    load_order,
    tenant_id_of,
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class StageService:
    """机加进度服务。"""

    def __init__(self, db: Session):
        self.db = db

    def create_track(self, data: Any, user: User) -> OutsourcingMachiningTrack:
        order = load_order(self.db, data.order_id, user)
        if order.project_id != data.project_id:
            raise HTTPException(400, "项目与外协订单不一致")
        if order.vendor_id != data.vendor_id:
            raise HTTPException(400, "外协商与订单不一致")

        existing = (
            apply_tenant(
                self.db.query(OutsourcingMachiningTrack),
                OutsourcingMachiningTrack,
                user,
            )
            .filter(OutsourcingMachiningTrack.order_id == order.id)
            .first()
        )
        if existing:
            raise HTTPException(409, "该外协单已存在机加进度追踪")

        track = OutsourcingMachiningTrack(
            tenant_id=tenant_id_of(user),
            track_no=codes.generate_track_no(self.db),
            order_id=order.id,
            order_item_id=getattr(data, "order_item_id", None),
            project_id=order.project_id,
            vendor_id=order.vendor_id,
            part_name=getattr(data, "part_name", None),
            drawing_no=getattr(data, "drawing_no", None),
            drawing_version=getattr(data, "drawing_version", None),
            quantity=getattr(data, "quantity", None) or Decimal("0"),
            current_stage=C.STAGE_MATERIAL_PREP,
            promised_date=data.promised_date,
            alert_level=alerts.compute_alert_level(
                current_stage=C.STAGE_MATERIAL_PREP,
                promised_date=data.promised_date,
            ),
            delay_reason=getattr(data, "delay_reason", None),
            status=C.TRACK_ACTIVE,
            created_by=user.id,
        )
        self.db.add(track)
        self.db.flush()

        # 初始化全部工序节点骨架
        for seq, stage in enumerate(C.MACHINING_STAGES):
            log = OutsourcingMachiningStageLog(
                tenant_id=track.tenant_id,
                track_id=track.id,
                stage_code=stage,
                stage_seq=seq,
                promised_at=data.promised_date if stage == C.STAGE_RECEIVED else None,
                completed_at=_utcnow() if stage == C.STAGE_MATERIAL_PREP else None,
                reported_by=user.id if stage == C.STAGE_MATERIAL_PREP else None,
            )
            self.db.add(log)

        self.db.commit()
        self.db.refresh(track)
        return track

    def get_track(self, track_id: int, user: User) -> OutsourcingMachiningTrack:
        track = (
            apply_tenant(
                self.db.query(OutsourcingMachiningTrack),
                OutsourcingMachiningTrack,
                user,
            )
            .filter(OutsourcingMachiningTrack.id == track_id)
            .first()
        )
        if not track:
            raise HTTPException(404, "机加进度追踪不存在")
        return track

    def list_tracks(
        self,
        user: User,
        pagination,
        *,
        keyword: Optional[str] = None,
        vendor_id: Optional[int] = None,
        project_id: Optional[int] = None,
        alert_level: Optional[str] = None,
        status: Optional[str] = None,
    ) -> Dict[str, Any]:
        query = apply_tenant(
            self.db.query(OutsourcingMachiningTrack),
            OutsourcingMachiningTrack,
            user,
        )
        if vendor_id is not None:
            query = query.filter(OutsourcingMachiningTrack.vendor_id == vendor_id)
        if project_id is not None:
            query = query.filter(OutsourcingMachiningTrack.project_id == project_id)
        if alert_level:
            query = query.filter(OutsourcingMachiningTrack.alert_level == alert_level)
        if status:
            query = query.filter(OutsourcingMachiningTrack.status == status)
        query = apply_keyword_filter(
            query,
            OutsourcingMachiningTrack,
            keyword,
            ["track_no", "part_name", "drawing_no", "drawing_version"],
        )
        total = query.count()
        rows = apply_pagination(
            query.order_by(desc(OutsourcingMachiningTrack.id)),
            pagination.offset,
            pagination.limit,
        ).all()
        return {
            "items": rows,
            "total": total,
            "page": pagination.page,
            "page_size": pagination.page_size,
        }

    def advance_stage(
        self,
        track_id: int,
        user: User,
        *,
        target_stage: str,
        completed_at: Optional[datetime] = None,
        delay_reason: Optional[str] = None,
        remark: Optional[str] = None,
    ) -> OutsourcingMachiningTrack:
        track = self.get_track(track_id, user)
        if track.status != C.TRACK_ACTIVE:
            raise HTTPException(400, "已关闭的追踪不可推进工序")
        target_stage = (target_stage or "").upper()
        if target_stage not in C.MACHINING_STAGES:
            raise HTTPException(422, f"无效工序节点: {target_stage}")
        if not alerts.is_valid_advance(track.current_stage, target_stage):
            expected = alerts.next_stage(track.current_stage)
            raise HTTPException(
                422,
                f"工序只能顺序推进，当前 {track.current_stage}，下一节点应为 {expected}",
            )
        if target_stage == track.current_stage:
            return track

        # 超期推进须填写延期原因
        done_at = completed_at or _utcnow()
        if track.promised_date < done_at.date() and not (delay_reason or track.delay_reason):
            raise HTTPException(422, "已超期推进须填写延期原因")

        log = (
            self.db.query(OutsourcingMachiningStageLog)
            .filter_by(track_id=track.id, stage_code=target_stage)
            .first()
        )
        if not log:
            raise HTTPException(500, "工序日志缺失")
        log.completed_at = done_at
        log.delay_reason = delay_reason
        log.remark = remark
        log.reported_by = user.id

        track.current_stage = target_stage
        if delay_reason:
            track.delay_reason = delay_reason
        track.alert_level = alerts.compute_alert_level(
            current_stage=target_stage,
            promised_date=track.promised_date,
        )
        if target_stage == C.STAGE_RECEIVED:
            track.status = C.TRACK_CLOSED
            track.alert_level = C.ALERT_NONE

        self.db.commit()
        self.db.refresh(track)
        return track

    def refresh_alerts(self, user: User, today: Optional[date] = None) -> Dict[str, int]:
        """批量刷新活动追踪的预警级别。"""
        today = today or date.today()
        query = apply_tenant(
            self.db.query(OutsourcingMachiningTrack),
            OutsourcingMachiningTrack,
            user,
        ).filter(OutsourcingMachiningTrack.status == C.TRACK_ACTIVE)
        counts = {C.ALERT_NONE: 0, C.ALERT_YELLOW: 0, C.ALERT_RED: 0}
        for track in query.all():
            level = alerts.compute_alert_level(
                current_stage=track.current_stage,
                promised_date=track.promised_date,
                today=today,
            )
            track.alert_level = level
            counts[level] = counts.get(level, 0) + 1
        self.db.commit()
        return counts

    def list_alerts(self, user: User) -> List[OutsourcingMachiningTrack]:
        query = apply_tenant(
            self.db.query(OutsourcingMachiningTrack),
            OutsourcingMachiningTrack,
            user,
        ).filter(
            OutsourcingMachiningTrack.status == C.TRACK_ACTIVE,
            OutsourcingMachiningTrack.alert_level.in_([C.ALERT_YELLOW, C.ALERT_RED]),
        )
        return query.order_by(
            OutsourcingMachiningTrack.alert_level.desc(),
            OutsourcingMachiningTrack.promised_date.asc(),
        ).all()

    def serialize(self, track: OutsourcingMachiningTrack) -> Dict[str, Any]:
        logs = [
            {
                "id": log.id,
                "stage_code": log.stage_code,
                "stage_label": C.STAGE_LABELS.get(log.stage_code, log.stage_code),
                "stage_seq": log.stage_seq,
                "promised_at": log.promised_at.isoformat() if log.promised_at else None,
                "completed_at": log.completed_at.isoformat() if log.completed_at else None,
                "delay_reason": log.delay_reason,
                "remark": log.remark,
            }
            for log in (track.stage_logs or [])
        ]
        return {
            "id": track.id,
            "tenant_id": track.tenant_id,
            "track_no": track.track_no,
            "order_id": track.order_id,
            "order_item_id": track.order_item_id,
            "project_id": track.project_id,
            "vendor_id": track.vendor_id,
            "part_name": track.part_name,
            "drawing_no": track.drawing_no,
            "drawing_version": track.drawing_version,
            "quantity": float(track.quantity or 0),
            "current_stage": track.current_stage,
            "current_stage_label": C.STAGE_LABELS.get(
                track.current_stage, track.current_stage
            ),
            "promised_date": track.promised_date.isoformat() if track.promised_date else None,
            "alert_level": track.alert_level,
            "delay_reason": track.delay_reason,
            "status": track.status,
            "stages": C.MACHINING_STAGES,
            "stage_logs": logs,
            "created_at": track.created_at.isoformat() if track.created_at else None,
            "updated_at": track.updated_at.isoformat() if track.updated_at else None,
        }
