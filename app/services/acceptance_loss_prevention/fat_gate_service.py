# -*- coding: utf-8 -*-
"""发货前 FAT 硬门禁 + 技术协议核心指标对齐。"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.acceptance import AcceptanceOrder, AcceptanceOrderItem, TemplateCheckItem
from app.models.acceptance_loss_prevention import (
    FatShipmentGateOverride,
    TechAgreementMetric,
)
from app.models.project.core import Project
from app.schemas.acceptance_loss_prevention import (
    FatGateOverrideCreate,
    TechMetricCreate,
)
from app.services.acceptance_loss_prevention.config_service import (
    AcceptanceLossConfigService,
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class TechMetricService:
    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id

    def create_metric(
        self, data: TechMetricCreate, created_by: int
    ) -> TechAgreementMetric:
        if not data.project_id and not data.template_id:
            raise ValueError("须指定 project_id 或 template_id")
        if data.project_id:
            project = (
                self.db.query(Project)
                .filter(
                    Project.id == data.project_id,
                    Project.tenant_id == self.tenant_id,
                )
                .first()
            )
            if not project:
                raise ValueError("项目不存在或不属于当前租户")

        row = TechAgreementMetric(
            tenant_id=self.tenant_id,
            project_id=data.project_id,
            template_id=data.template_id,
            metric_code=data.metric_code,
            metric_name=data.metric_name,
            standard_value=data.standard_value,
            unit=data.unit,
            premise_text=data.premise_text,
            is_exclusion=data.is_exclusion,
            is_core=data.is_core,
            acceptance_phase=(data.acceptance_phase or "FAT").upper(),
            sort_order=data.sort_order,
            remark=data.remark,
            created_by=created_by,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def list_metrics(
        self,
        *,
        project_id: Optional[int] = None,
        template_id: Optional[int] = None,
        phase: Optional[str] = None,
    ) -> List[TechAgreementMetric]:
        q = self.db.query(TechAgreementMetric).filter(
            TechAgreementMetric.tenant_id == self.tenant_id
        )
        if project_id:
            q = q.filter(TechAgreementMetric.project_id == project_id)
        if template_id:
            q = q.filter(TechAgreementMetric.template_id == template_id)
        if phase:
            q = q.filter(TechAgreementMetric.acceptance_phase == phase.upper())
        return q.order_by(TechAgreementMetric.sort_order, TechAgreementMetric.id).all()

    def seed_order_items_from_metrics(
        self, order: AcceptanceOrder
    ) -> List[AcceptanceOrderItem]:
        """创建 FAT/SAT 验收单时，将项目/模板核心指标带入检查项。"""
        metrics = []
        if order.project_id:
            metrics.extend(
                self.list_metrics(
                    project_id=order.project_id,
                    phase=order.acceptance_type,
                )
            )
        if order.template_id:
            metrics.extend(
                self.list_metrics(
                    template_id=order.template_id,
                    phase=order.acceptance_type,
                )
            )
        # 模板检查项上标记的核心指标
        template_cores: List[TemplateCheckItem] = []
        if order.template_id:
            from app.models.acceptance import TemplateCategory

            cat_ids = [
                c.id
                for c in self.db.query(TemplateCategory)
                .filter(TemplateCategory.template_id == order.template_id)
                .all()
            ]
            if cat_ids:
                template_cores = (
                    self.db.query(TemplateCheckItem)
                    .filter(
                        TemplateCheckItem.category_id.in_(cat_ids),
                        TemplateCheckItem.is_tech_agreement_core.is_(True),
                    )
                    .all()
                )

        created: List[AcceptanceOrderItem] = []
        existing_codes = {
            i.item_code
            for i in self.db.query(AcceptanceOrderItem)
            .filter(AcceptanceOrderItem.order_id == order.id)
            .all()
        }

        sort_base = 9000
        for idx, metric in enumerate(metrics):
            if not metric.is_core or metric.is_exclusion:
                continue
            code = f"TECH-{metric.metric_code}"
            if code in existing_codes:
                continue
            item = AcceptanceOrderItem(
                tenant_id=self.tenant_id,
                order_id=order.id,
                category_code="TECH_AGREEMENT",
                category_name="技术协议核心指标",
                item_code=code,
                item_name=metric.metric_name,
                acceptance_criteria=metric.premise_text,
                standard_value=metric.standard_value,
                unit=metric.unit,
                is_required=True,
                is_key_item=True,
                is_tech_agreement_core=True,
                premise_text=metric.premise_text,
                is_exclusion=False,
                sort_order=sort_base + idx,
                result_status="PENDING",
            )
            self.db.add(item)
            created.append(item)
            existing_codes.add(code)

        for idx, tmpl in enumerate(template_cores):
            if tmpl.item_code in existing_codes:
                # 已存在则补标记
                existing = (
                    self.db.query(AcceptanceOrderItem)
                    .filter(
                        AcceptanceOrderItem.order_id == order.id,
                        AcceptanceOrderItem.item_code == tmpl.item_code,
                    )
                    .first()
                )
                if existing:
                    existing.is_tech_agreement_core = True
                    existing.premise_text = tmpl.premise_text or existing.premise_text
                    existing.is_exclusion = bool(tmpl.is_exclusion)
                continue
            item = AcceptanceOrderItem(
                tenant_id=self.tenant_id,
                order_id=order.id,
                category_code="TECH_AGREEMENT",
                category_name="技术协议核心指标",
                item_code=tmpl.item_code,
                item_name=tmpl.item_name,
                check_method=tmpl.check_method,
                acceptance_criteria=tmpl.acceptance_criteria,
                standard_value=tmpl.standard_value,
                tolerance_min=tmpl.tolerance_min,
                tolerance_max=tmpl.tolerance_max,
                unit=tmpl.unit,
                is_required=True,
                is_key_item=True,
                is_tech_agreement_core=True,
                premise_text=tmpl.premise_text,
                is_exclusion=bool(tmpl.is_exclusion),
                sort_order=sort_base + 100 + idx,
                result_status="PENDING",
                template_item_id=tmpl.id,
            )
            self.db.add(item)
            created.append(item)
            existing_codes.add(tmpl.item_code)

        if created:
            order.total_items = (order.total_items or 0) + len(created)
            self.db.add(order)
            self.db.flush()
        return created

    def serialize(self, row: TechAgreementMetric) -> Dict[str, Any]:
        return {
            "id": row.id,
            "project_id": row.project_id,
            "template_id": row.template_id,
            "metric_code": row.metric_code,
            "metric_name": row.metric_name,
            "standard_value": row.standard_value,
            "unit": row.unit,
            "premise_text": row.premise_text,
            "is_exclusion": bool(row.is_exclusion),
            "is_core": bool(row.is_core),
            "acceptance_phase": row.acceptance_phase,
            "sort_order": row.sort_order,
            "remark": row.remark,
        }


class FatShipmentGateService:
    """发货前 FAT 核心指标硬门禁（租户可配；未启用或无 FAT 记录兼容放行）。"""

    def __init__(self, db: Session, tenant_id: Optional[int]):
        self.db = db
        self.tenant_id = tenant_id

    def check_gate(self, project_id: int) -> Dict[str, Any]:
        """
        返回:
          allowed / block_reason / failed_metrics / compatibility_pass / override_active
        """
        if not self.tenant_id:
            return {
                "allowed": True,
                "compatibility_pass": True,
                "reason": "无租户上下文，兼容放行",
                "failed_metrics": [],
            }

        cfg = AcceptanceLossConfigService(
            self.db, self.tenant_id
        ).get_or_create_tenant_config()
        if not cfg.fat_hard_gate_enabled:
            return {
                "allowed": True,
                "compatibility_pass": True,
                "gate_enabled": False,
                "reason": "租户未启用 FAT 硬门禁，兼容放行",
                "failed_metrics": [],
            }

        project = (
            self.db.query(Project)
            .filter(Project.id == project_id, Project.tenant_id == self.tenant_id)
            .first()
        )
        if not project:
            return {
                "allowed": False,
                "gate_enabled": True,
                "reason": "项目不存在",
                "failed_metrics": [],
            }

        override = (
            self.db.query(FatShipmentGateOverride)
            .filter(
                FatShipmentGateOverride.tenant_id == self.tenant_id,
                FatShipmentGateOverride.project_id == project_id,
                FatShipmentGateOverride.is_active.is_(True),
                FatShipmentGateOverride.approval_status == "APPROVED",
            )
            .order_by(FatShipmentGateOverride.id.desc())
            .first()
        )
        if override:
            return {
                "allowed": True,
                "gate_enabled": True,
                "override_active": True,
                "reason": "存在有效特批/带条件放行留痕",
                "override_id": override.id,
                "failed_metrics": [],
            }

        fat_orders = (
            self.db.query(AcceptanceOrder)
            .filter(
                AcceptanceOrder.project_id == project_id,
                AcceptanceOrder.acceptance_type == "FAT",
            )
            .all()
        )
        if not fat_orders:
            # 老项目无 FAT 记录：兼容放行
            return {
                "allowed": True,
                "compatibility_pass": True,
                "gate_enabled": True,
                "reason": "无 FAT 验收记录，兼容放行",
                "failed_metrics": [],
            }

        failed: List[Dict[str, Any]] = []
        has_core = False
        for order in fat_orders:
            items = (
                self.db.query(AcceptanceOrderItem)
                .filter(
                    AcceptanceOrderItem.order_id == order.id,
                    AcceptanceOrderItem.is_tech_agreement_core.is_(True),
                    AcceptanceOrderItem.is_exclusion.is_(False),
                )
                .all()
            )
            if items:
                has_core = True
            for item in items:
                status = (item.result_status or "").upper()
                if status != "PASSED":
                    failed.append(
                        {
                            "order_id": order.id,
                            "order_no": order.order_no,
                            "item_code": item.item_code,
                            "item_name": item.item_name,
                            "result_status": item.result_status,
                            "standard_value": item.standard_value,
                            "actual_value": item.actual_value,
                        }
                    )

        if not has_core:
            # 有 FAT 但无核心指标：回退经典 PASSED 判定
            classic_passed = any(
                (o.status == "COMPLETED" and o.overall_result == "PASSED")
                for o in fat_orders
            )
            if classic_passed:
                return {
                    "allowed": True,
                    "gate_enabled": True,
                    "reason": "FAT 已通过（无结构化核心指标，回退经典判定）",
                    "failed_metrics": [],
                }
            return {
                "allowed": False,
                "gate_enabled": True,
                "reason": "FAT 未完成或未通过，且无核心指标核对项",
                "failed_metrics": [],
            }

        if failed:
            return {
                "allowed": False,
                "gate_enabled": True,
                "reason": "存在未通过的 FAT 技术协议核心指标",
                "failed_metrics": failed,
            }
        return {
            "allowed": True,
            "gate_enabled": True,
            "reason": "FAT 核心指标全部通过",
            "failed_metrics": [],
        }

    def create_override(
        self, data: FatGateOverrideCreate, submitted_by: int
    ) -> FatShipmentGateOverride:
        """提交 FAT 特批放行申请，审批通过后才激活门禁放行。"""
        gate = self.check_gate(data.project_id)
        row = FatShipmentGateOverride(
            tenant_id=self.tenant_id,
            project_id=data.project_id,
            delivery_order_id=data.delivery_order_id,
            reason=data.reason,
            conditions=data.conditions,
            failed_metric_snapshot=json.dumps(
                gate.get("failed_metrics") or [], ensure_ascii=False
            ),
            submitted_by=submitted_by,
            approval_status="PENDING",
            is_active=False,
        )
        self.db.add(row)
        self.db.flush()
        instance = self._submit_override_approval(row, submitted_by)
        row.approval_instance_id = instance.id
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def _submit_override_approval(self, row: FatShipmentGateOverride, submitted_by: int):
        from app.services.approval_engine import ApprovalEngineService

        try:
            return ApprovalEngineService(self.db).submit(
                template_code="TPL_FAT_GATE_OVERRIDE",
                entity_type="FAT_GATE_OVERRIDE",
                entity_id=row.id,
                form_data={
                    "project_id": row.project_id,
                    "reason": row.reason,
                    "conditions": row.conditions,
                },
                initiator_id=submitted_by,
                title=f"FAT发货特批放行 - 项目{row.project_id}",
                summary=row.reason,
            )
        except ValueError:
            self.db.rollback()
            raise

    def assert_shipment_allowed(self, project_id: int) -> None:
        """供发货入口调用；不允许时抛 ValueError。"""
        result = self.check_gate(project_id)
        if not result.get("allowed"):
            failed = result.get("failed_metrics") or []
            codes = ", ".join(f["item_code"] for f in failed[:5]) or "N/A"
            raise ValueError(
                f"FAT硬门禁拦截发货：{result.get('reason')}；未通过核心指标: {codes}"
            )
