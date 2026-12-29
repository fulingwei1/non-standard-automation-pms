# -*- coding: utf-8 -*-
"""
长交期物料齐套红绿灯业务服务门面。
"""

from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.long_lead_kit import (
    LongLeadAlternativePlan,
    LongLeadBottleneckItem,
    LongLeadDisposition,
    LongLeadEarlyLock,
    LongLeadExpediteLog,
    LongLeadKitConfig,
    LongLeadMaterialMark,
    LongLeadPromiseHistory,
)
from app.models.material import Material
from app.models.user import User
from app.services.long_lead_kit import disposition as disposition_mod
from app.services.long_lead_kit import early_lock as early_lock_mod
from app.services.long_lead_kit import evaluate as evaluate_mod
from app.services.long_lead_kit import expedite as expedite_mod
from app.services.long_lead_kit.engine import (
    DEFAULT_BUFFER_DAYS,
    DEFAULT_LEAD_TIME_THRESHOLD_DAYS,
    DEFAULT_T14_WARNING_DAYS,
    DEFAULT_T7_CRITICAL_DAYS,
)
from app.services.long_lead_kit.helpers import tenant_filter


class LongLeadKitService:
    """长交期齐套红绿灯服务。"""

    def __init__(self, db: Session, tenant_id: Optional[int] = None):
        self.db = db
        self.tenant_id = tenant_id

    def get_or_create_config(self, tenant_id: Optional[int] = None) -> LongLeadKitConfig:
        tid = tenant_id if tenant_id is not None else self.tenant_id
        query = self.db.query(LongLeadKitConfig)
        if tid is not None:
            query = query.filter(LongLeadKitConfig.tenant_id == tid)
        else:
            query = query.filter(LongLeadKitConfig.tenant_id.is_(None))
        config = query.first()
        if config:
            return config
        config = LongLeadKitConfig(
            tenant_id=tid,
            lead_time_threshold_days=DEFAULT_LEAD_TIME_THRESHOLD_DAYS,
            buffer_days=DEFAULT_BUFFER_DAYS,
            t14_warning_days=DEFAULT_T14_WARNING_DAYS,
            t7_critical_days=DEFAULT_T7_CRITICAL_DAYS,
            assembly_stage_code="S5",
            is_active=True,
        )
        self.db.add(config)
        self.db.commit()
        self.db.refresh(config)
        return config

    def update_config(
        self,
        *,
        lead_time_threshold_days: Optional[int] = None,
        buffer_days: Optional[int] = None,
        t14_warning_days: Optional[int] = None,
        t7_critical_days: Optional[int] = None,
        assembly_stage_code: Optional[str] = None,
        user_id: Optional[int] = None,
        tenant_id: Optional[int] = None,
    ) -> LongLeadKitConfig:
        config = self.get_or_create_config(tenant_id)
        if lead_time_threshold_days is not None:
            if lead_time_threshold_days < 1:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="长交期阈值必须 >= 1 天",
                )
            config.lead_time_threshold_days = lead_time_threshold_days
        if buffer_days is not None:
            if buffer_days < 0:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="缓冲天数不能为负",
                )
            config.buffer_days = buffer_days
        if t14_warning_days is not None:
            if t14_warning_days < 1:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="T-14 天数必须 >= 1",
                )
            config.t14_warning_days = t14_warning_days
        if t7_critical_days is not None:
            if t7_critical_days < 1:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="T-7 天数必须 >= 1",
                )
            config.t7_critical_days = t7_critical_days
        if assembly_stage_code is not None:
            config.assembly_stage_code = assembly_stage_code
        if user_id is not None:
            config.updated_by = user_id
        self.db.commit()
        self.db.refresh(config)
        return config

    def upsert_material_mark(
        self,
        material_id: int,
        *,
        is_long_lead: bool = True,
        is_critical: bool = True,
        lead_time_days_override: Optional[int] = None,
        remark: Optional[str] = None,
        user_id: Optional[int] = None,
        tenant_id: Optional[int] = None,
    ) -> LongLeadMaterialMark:
        material = self.db.query(Material).filter(Material.id == material_id).first()
        if not material:
            raise HTTPException(status_code=404, detail="物料不存在")
        tid = tenant_id if tenant_id is not None else self.tenant_id
        query = self.db.query(LongLeadMaterialMark).filter(
            LongLeadMaterialMark.material_id == material_id
        )
        query = tenant_filter(query, LongLeadMaterialMark, tid)
        mark = query.first()
        if not mark:
            mark = LongLeadMaterialMark(tenant_id=tid, material_id=material_id)
            self.db.add(mark)
        mark.is_long_lead = is_long_lead
        mark.is_critical = is_critical
        mark.lead_time_days_override = lead_time_days_override
        mark.remark = remark
        mark.marked_by = user_id
        self.db.commit()
        self.db.refresh(mark)
        return mark

    def evaluate_project(
        self,
        project_id: int,
        *,
        tenant_id: Optional[int] = None,
        persist: bool = True,
        today: Optional[date] = None,
        auto_draft_locks: bool = False,
        user_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        tid = tenant_id if tenant_id is not None else self.tenant_id
        config = self.get_or_create_config(tid)
        result = evaluate_mod.evaluate_project(
            self.db,
            project_id,
            config=config,
            tenant_id=tid,
            persist=persist,
            today=today,
        )
        if auto_draft_locks:
            locks = early_lock_mod.auto_identify_and_draft_locks(
                self.db,
                project_id=project_id,
                long_lead_rows=result.get("long_lead_items") or [],
                tenant_id=tid,
                user_id=user_id,
            )
            result["auto_drafted_locks"] = len(locks)
        return result

    def evaluate_board(
        self,
        *,
        tenant_id: Optional[int] = None,
        traffic_light: Optional[str] = None,
        project_id: Optional[int] = None,
        buyer_id: Optional[int] = None,
        min_delay_days: Optional[int] = None,
        persist: bool = False,
        today: Optional[date] = None,
    ) -> Dict[str, Any]:
        tid = tenant_id if tenant_id is not None else self.tenant_id
        return evaluate_mod.evaluate_board(
            self.db,
            config_loader=self.get_or_create_config,
            tenant_id=tid,
            traffic_light=traffic_light,
            project_id=project_id,
            buyer_id=buyer_id,
            min_delay_days=min_delay_days,
            persist=persist,
            today=today,
        )

    def kit_readiness(
        self,
        project_id: int,
        *,
        tenant_id: Optional[int] = None,
        today: Optional[date] = None,
    ) -> Dict[str, Any]:
        """工站/整机齐套率与 T-14/T-7 倒排看板数据。"""
        result = self.evaluate_project(
            project_id, tenant_id=tenant_id, persist=False, today=today
        )
        return {
            "project_id": result["project_id"],
            "project_code": result.get("project_code"),
            "project_name": result.get("project_name"),
            "assembly_required_date": result.get("assembly_required_date"),
            "machine_readiness": result.get("machine_readiness"),
            "station_readiness": result.get("station_readiness") or [],
            "physical_kit_rate": result.get("physical_kit_rate"),
            "critical_kit_rate": result.get("critical_kit_rate"),
            "latest_kit_date": result.get("latest_kit_date"),
            "stop_line_delay_days": result.get("stop_line_delay_days"),
            "t14_alerts": result.get("t14_alerts") or [],
            "t7_alerts": result.get("t7_alerts") or [],
            "bottlenecks": result.get("bottlenecks") or [],
            "traffic_light": result.get("traffic_light"),
        }

    def _get_bottleneck(
        self, item_id: int, tenant_id: Optional[int] = None
    ) -> LongLeadBottleneckItem:
        tid = tenant_id if tenant_id is not None else self.tenant_id
        return expedite_mod.get_bottleneck(self.db, item_id, tid)

    def add_expedite_log(
        self,
        item_id: int,
        *,
        content: str,
        action_type: str = "FOLLOW_UP",
        promised_date: Optional[date] = None,
        contact_person: Optional[str] = None,
        channel: Optional[str] = None,
        user: Optional[User] = None,
        tenant_id: Optional[int] = None,
    ) -> LongLeadExpediteLog:
        tid = tenant_id if tenant_id is not None else self.tenant_id
        return expedite_mod.add_expedite_log(
            self.db,
            item_id,
            content=content,
            action_type=action_type,
            promised_date=promised_date,
            contact_person=contact_person,
            channel=channel,
            user=user,
            tenant_id=tid,
        )

    def list_expedite_logs(
        self, item_id: int, tenant_id: Optional[int] = None
    ) -> List[LongLeadExpediteLog]:
        tid = tenant_id if tenant_id is not None else self.tenant_id
        return expedite_mod.list_expedite_logs(self.db, item_id, tid)

    def list_promise_histories(
        self,
        *,
        item_id: Optional[int] = None,
        supplier_id: Optional[int] = None,
        tenant_id: Optional[int] = None,
    ) -> List[LongLeadPromiseHistory]:
        tid = tenant_id if tenant_id is not None else self.tenant_id
        return expedite_mod.list_promise_histories(
            self.db, item_id=item_id, supplier_id=supplier_id, tenant_id=tid
        )

    def add_alternative_plan(
        self,
        item_id: int,
        *,
        alternative_material_id: Optional[int] = None,
        alternative_material_code: Optional[str] = None,
        alternative_material_name: Optional[str] = None,
        alternative_supplier: Optional[str] = None,
        expected_arrival_date: Optional[date] = None,
        description: Optional[str] = None,
        user_id: Optional[int] = None,
        tenant_id: Optional[int] = None,
    ) -> LongLeadAlternativePlan:
        tid = tenant_id if tenant_id is not None else self.tenant_id
        return expedite_mod.add_alternative_plan(
            self.db,
            item_id,
            alternative_material_id=alternative_material_id,
            alternative_material_code=alternative_material_code,
            alternative_material_name=alternative_material_name,
            alternative_supplier=alternative_supplier,
            expected_arrival_date=expected_arrival_date,
            description=description,
            user_id=user_id,
            tenant_id=tid,
        )

    def list_bottleneck_items(
        self,
        *,
        tenant_id: Optional[int] = None,
        traffic_light: Optional[str] = None,
        project_id: Optional[int] = None,
        buyer_id: Optional[int] = None,
        min_delay_days: Optional[int] = None,
        status_filter: str = "OPEN",
    ) -> List[LongLeadBottleneckItem]:
        tid = tenant_id if tenant_id is not None else self.tenant_id
        return expedite_mod.list_bottleneck_items(
            self.db,
            tenant_id=tid,
            traffic_light=traffic_light,
            project_id=project_id,
            buyer_id=buyer_id,
            min_delay_days=min_delay_days,
            status_filter=status_filter,
        )

    def export_expedite_rows(
        self,
        *,
        tenant_id: Optional[int] = None,
        traffic_light: Optional[str] = None,
        project_id: Optional[int] = None,
        buyer_id: Optional[int] = None,
        min_delay_days: Optional[int] = None,
    ) -> Tuple[List[str], List[List[Any]]]:
        tid = tenant_id if tenant_id is not None else self.tenant_id
        return expedite_mod.export_expedite_rows(
            self.db,
            tenant_id=tid,
            traffic_light=traffic_light,
            project_id=project_id,
            buyer_id=buyer_id,
            min_delay_days=min_delay_days,
        )

    # ---- Early Lock ----

    def create_early_lock(self, **kwargs) -> LongLeadEarlyLock:
        tid = kwargs.pop("tenant_id", None)
        if tid is None:
            tid = self.tenant_id
        return early_lock_mod.create_early_lock(self.db, tenant_id=tid, **kwargs)

    def list_early_locks(self, **kwargs) -> List[LongLeadEarlyLock]:
        tid = kwargs.pop("tenant_id", None)
        if tid is None:
            tid = self.tenant_id
        return early_lock_mod.list_early_locks(self.db, tenant_id=tid, **kwargs)

    def update_early_lock_status(self, lock_id: int, **kwargs) -> LongLeadEarlyLock:
        tid = kwargs.pop("tenant_id", None)
        if tid is None:
            tid = self.tenant_id
        return early_lock_mod.update_early_lock_status(
            self.db, lock_id, tenant_id=tid, **kwargs
        )

    def sync_early_lock(self, lock_id: int, **kwargs) -> LongLeadEarlyLock:
        tid = kwargs.pop("tenant_id", None)
        if tid is None:
            tid = self.tenant_id
        return early_lock_mod.sync_early_lock_from_purchase(
            self.db, lock_id, tenant_id=tid, **kwargs
        )

    # ---- Disposition ----

    def create_disposition(self, **kwargs) -> LongLeadDisposition:
        tid = kwargs.pop("tenant_id", None)
        if tid is None:
            tid = self.tenant_id
        return disposition_mod.create_disposition(self.db, tenant_id=tid, **kwargs)

    def list_dispositions(self, **kwargs) -> List[LongLeadDisposition]:
        tid = kwargs.pop("tenant_id", None)
        if tid is None:
            tid = self.tenant_id
        return disposition_mod.list_dispositions(self.db, tenant_id=tid, **kwargs)

    def decide_disposition(
        self, disposition_id: int, *, approve: bool, **kwargs
    ) -> LongLeadDisposition:
        tid = kwargs.pop("tenant_id", None)
        if tid is None:
            tid = self.tenant_id
        return disposition_mod.decide_disposition(
            self.db, disposition_id, approve=approve, tenant_id=tid, **kwargs
        )
