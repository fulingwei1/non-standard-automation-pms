# -*- coding: utf-8 -*-
"""相似历史项目复用与报价校准 — 售前报价模块门面服务。"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, List, Optional, Sequence

from fastapi import HTTPException
from sqlalchemy.orm import Session, joinedload

from app.core import security
from app.models.material import BomHeader, BomItem
from app.models.sales import Quote, QuoteItem, QuoteVersion
from app.models.sales.leads import Opportunity
from app.models.user import User
from app.modules.presale.services import quote_calibration_engine as engine
from app.modules.presale.services import quote_similarity_matching as matching
from app.models.project import Project
from app.modules.presale.services.project_library import require_project, visible_projects


class QuoteSimilarityCalibrationService:
    """相似项目检索、模板复用、偏差校准。"""

    def __init__(self, db: Session, user: User):
        self.db = db
        self.user = user
        if user.tenant_id is None and not user.is_superuser:
            raise HTTPException(status_code=403, detail="当前用户未关联租户")
        self.tenant_id = user.tenant_id

    def _require_tenant(self, entity, label: str = "资源"):
        if entity is None:
            raise HTTPException(status_code=404, detail=f"{label}不存在")
        entity_tenant = getattr(entity, "tenant_id", None)
        if (
            self.tenant_id is not None
            and entity_tenant is not None
            and entity_tenant != self.tenant_id
            and not self.user.is_superuser
        ):
            raise HTTPException(status_code=404, detail=f"{label}不存在或不在可见范围")
        return entity

    def get_quote_for_user(self, quote_id: int) -> Quote:
        quote = (
            self.db.query(Quote)
            .options(
                joinedload(Quote.current_version).joinedload(QuoteVersion.items),
                joinedload(Quote.opportunity),
                joinedload(Quote.customer),
            )
            .filter(Quote.id == quote_id)
            .first()
        )
        self._require_tenant(quote, "报价")
        if not security.check_sales_data_permission(quote, self.user, self.db, "owner_id"):
            raise HTTPException(status_code=403, detail="无权访问该报价")
        return quote

    def criteria_from_quote(self, quote: Quote) -> Dict[str, Any]:
        opp = quote.opportunity
        customer = quote.customer
        version = quote.current_version
        customer_type = None
        if customer is not None:
            customer_type = customer.customer_type or customer.customer_level
        criteria: Dict[str, Any] = {
            "equipment_type": getattr(opp, "equipment_type", None) if opp else None,
            "industry": getattr(customer, "industry", None) if customer else None,
            "customer_type": customer_type,
            "delivery_days": getattr(version, "lead_time_days", None) if version else None,
            "budget_min": None,
            "budget_max": None,
        }
        amount = matching._dec(getattr(opp, "est_amount", None) if opp else None)
        if amount > 0:
            criteria["budget_min"] = amount * 0.7
            criteria["budget_max"] = amount * 1.3
        if version and version.items:
            stations = [
                matching._dec(getattr(i, "station_count", None))
                for i in version.items
                if getattr(i, "station_count", None)
            ]
            # station_count may live in remark tech-meta; skip if absent
            if stations:
                criteria["station_count"] = int(max(stations))
        return criteria

    def criteria_from_opportunity(self, opportunity_id: int) -> Dict[str, Any]:
        opp = (
            self.db.query(Opportunity)
            .filter(Opportunity.id == opportunity_id)
            .first()
        )
        self._require_tenant(opp, "商机")
        customer = opp.customer if hasattr(opp, "customer") else None
        amount = matching._dec(opp.est_amount)
        return {
            "equipment_type": opp.equipment_type,
            "industry": getattr(customer, "industry", None) if customer else None,
            "customer_type": getattr(customer, "customer_type", None)
            if customer
            else None,
            "delivery_days": None,
            "budget_min": amount * 0.7 if amount else None,
            "budget_max": amount * 1.3 if amount else None,
        }

    def merge_criteria(self, base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
        merged = dict(base or {})
        for key, value in (override or {}).items():
            if value is not None and value != "" and value != []:
                merged[key] = value
        return merged

    def search_similar(self, criteria: Dict[str, Any], top_n: int = 5, min_similarity: float = 30.0):
        if self.tenant_id is None:
            raise HTTPException(status_code=403, detail="当前用户未关联租户")
        results = matching.find_similar_projects(
            self.db,
            self.tenant_id,
            criteria,
            top_n=max(top_n * 3, top_n),
            min_similarity=min_similarity,
        )
        visible = {
            row.id for row in visible_projects(self.db, self.user).with_entities(Project.id).all()
        }
        filtered = [r for r in results if r["project_id"] in visible]
        return filtered[:top_n]

    def quote_items_payload(self, quote: Optional[Quote], items: Optional[Sequence[Dict[str, Any]]]):
        if items is not None:
            return [dict(i) for i in items]
        if not quote or not quote.current_version:
            return []
        payload = []
        for item in quote.current_version.items or []:
            payload.append(
                {
                    "id": item.id,
                    "item_type": item.item_type,
                    "item_name": item.item_name,
                    "qty": float(item.qty or 0),
                    "unit_price": float(item.unit_price or 0),
                    "cost": float(item.cost or 0),
                    "cost_category": item.cost_category,
                    "specification": item.specification,
                    "unit": item.unit,
                    "remark": item.remark,
                    "amount": float(item.qty or 0) * float(item.unit_price or 0),
                }
            )
        return payload

    def calibrate(
        self,
        *,
        criteria: Dict[str, Any],
        items: Sequence[Dict[str, Any]],
        total_price: float,
        cost_total: float,
        top_n: int = 5,
        mode: str = "auto",
        underprice_threshold: float = 0.15,
        project_level: Optional[str] = None,
    ) -> Dict[str, Any]:
        similar = self.search_similar(criteria, top_n=top_n)
        local = engine.run_local_calibration(
            items,
            similar,
            total_price,
            cost_total,
            underprice_threshold=underprice_threshold,
            project_level=project_level,
        )
        result = {
            "similar_projects": similar,
            "criteria": criteria,
            "current_buckets": engine.aggregate_quote_buckets(items),
            "historical_means": engine.historical_bucket_means(similar),
            **local,
        }
        if mode == "local":
            result["ai_available"] = False
            return result
        if mode in ("ai", "auto"):
            return engine.try_ai_enrich(result, {"criteria": criteria, "item_count": len(items)})
        return result

    def build_reuse_template(self, project_id: int) -> Dict[str, Any]:
        project = require_project(self.db, self.user, project_id)
        breakdown = matching.project_cost_breakdown(self.db, self.tenant_id, project_id)
        structure_items: List[Dict[str, Any]] = []
        # 从实际成本分桶生成报价结构模板
        mapping = [
            ("material", "物料", "MATERIAL"),
            ("rd_labor", "研发/设计工时", "LABOR"),
            ("assembly_debug", "装配调试工时", "LABOR"),
            ("outsourcing", "外协件", "OUTSOURCING"),
            ("travel", "现场调试差旅", "TRAVEL"),
            ("packaging", "包装运输", "OTHER"),
            ("warranty", "售后质保准备金", "OTHER"),
        ]
        for bucket, name, item_type in mapping:
            amount = float(breakdown.get(bucket) or 0)
            if amount <= 0:
                continue
            structure_items.append(
                {
                    "item_type": item_type,
                    "item_name": name,
                    "qty": 1,
                    "unit_price": round(amount / 0.7, 2) if amount else 0,
                    "cost": round(amount, 2),
                    "cost_category": bucket,
                    "cost_source": "HISTORY",
                    "remark": f"复用自历史项目 {project.project_code}",
                }
            )

        hours = float(breakdown.get("approved_hours") or 0)
        baseline_hours = {
            "approved_hours": hours,
            "rd_hours_hint": round(hours * 0.45, 1) if hours else 0,
            "assembly_debug_hours_hint": round(hours * 0.55, 1) if hours else 0,
        }

        bom_rows = (
            self.db.query(BomItem, BomHeader)
            .join(BomHeader, BomHeader.id == BomItem.bom_id)
            .filter(
                BomHeader.tenant_id == self.tenant_id,
                BomHeader.project_id == project_id,
                BomHeader.status == "RELEASED",
                BomHeader.is_latest.is_(True),
                BomItem.quantity > 0,
            )
            .order_by(BomHeader.id, BomItem.item_no)
            .limit(80)
            .all()
        )
        bom_template = [
            {
                "material_code": item.material_code,
                "material_name": item.material_name,
                "specification": item.specification,
                "unit": item.unit,
                "quantity": float(item.quantity or 0),
                "item_type": "MATERIAL",
                "item_name": item.material_name,
                "qty": float(item.quantity or 0),
                "unit_price": 0,
                "cost": 0,
                "cost_category": "material",
                "cost_source": "HISTORY",
                "remark": f"BOM复用 {project.project_code}",
            }
            for item, _header in bom_rows
        ]

        return {
            "project_id": project.id,
            "project_code": project.project_code,
            "project_name": project.project_name,
            "structure_items": structure_items,
            "baseline_hours": baseline_hours,
            "bom_template": bom_template,
            "actual_cost_total": breakdown.get("total"),
            "cost_breakdown": breakdown,
        }

    def apply_reuse_to_draft(
        self,
        *,
        project_id: int,
        quote_id: Optional[int],
        include_structure: bool = True,
        include_baseline_hours: bool = True,
        include_bom: bool = True,
        merge_mode: str = "replace",
    ) -> Dict[str, Any]:
        template = self.build_reuse_template(project_id)
        draft_items: List[Dict[str, Any]] = []
        if include_structure:
            draft_items.extend(template["structure_items"])
        if include_bom:
            draft_items.extend(template["bom_template"])

        persisted = None
        if quote_id:
            quote = self.get_quote_for_user(quote_id)
            status = (quote.status or "").upper()
            if status not in ("DRAFT", "REJECTED", ""):
                raise HTTPException(status_code=422, detail="仅草稿/驳回状态报价可复用模板")
            version = quote.current_version
            if not version:
                raise HTTPException(status_code=422, detail="报价缺少当前版本")
            if version.tenant_id not in (None, self.tenant_id) and not self.user.is_superuser:
                raise HTTPException(status_code=403, detail="租户不匹配")
            if merge_mode == "replace":
                for old in list(version.items or []):
                    self.db.delete(old)
                self.db.flush()
            for payload in draft_items:
                self.db.add(
                    QuoteItem(
                        tenant_id=self.tenant_id,
                        quote_version_id=version.id,
                        item_type=payload.get("item_type"),
                        item_name=payload.get("item_name"),
                        qty=Decimal(str(payload.get("qty") or 0)),
                        unit_price=Decimal(str(payload.get("unit_price") or 0)),
                        cost=Decimal(str(payload.get("cost") or 0)),
                        cost_category=payload.get("cost_category"),
                        cost_source="HISTORY",
                        specification=payload.get("specification"),
                        unit=payload.get("unit"),
                        remark=payload.get("remark"),
                    )
                )
            if include_baseline_hours and template["baseline_hours"]:
                note = (version.risk_terms or "") + (
                    f"\n[baseline-hours] rd={template['baseline_hours']['rd_hours_hint']},"
                    f" assembly={template['baseline_hours']['assembly_debug_hours_hint']}"
                )
                version.risk_terms = note.strip()
            # 刷新版本汇总
            self.db.flush()
            items = version.items or []
            total_price = sum(
                float(i.qty or 0) * float(i.unit_price or 0) for i in items
            )
            cost_total = sum(float(i.qty or 0) * float(i.cost or 0) for i in items)
            version.total_price = Decimal(str(round(total_price, 2)))
            version.cost_total = Decimal(str(round(cost_total, 2)))
            if total_price > 0:
                version.gross_margin = Decimal(
                    str(round((total_price - cost_total) / total_price * 100, 2))
                )
            self.db.commit()
            persisted = {"quote_id": quote.id, "item_count": len(draft_items)}

        return {
            "template": template,
            "draft_items": draft_items,
            "baseline_hours": template["baseline_hours"] if include_baseline_hours else None,
            "persisted": persisted,
            "merge_mode": merge_mode,
        }

    def apply_calibration_suggestions(
        self,
        *,
        calibration: Dict[str, Any],
        items: Optional[Sequence[Dict[str, Any]]] = None,
        quote_id: Optional[int] = None,
        add_missing_items: bool = True,
        adjust_underpriced: bool = True,
        missing_item_codes: Optional[List[str]] = None,
        underpriced_keys: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        working = [dict(i) for i in (items or [])]
        added = []
        adjusted = []

        if add_missing_items:
            codes = set(missing_item_codes or [])
            for miss in calibration.get("missing_items") or []:
                if codes and miss["code"] not in codes:
                    continue
                amount = float(miss.get("suggested_amount") or 0)
                row = {
                    "item_type": "OTHER",
                    "item_name": miss["label"],
                    "qty": 1,
                    "unit_price": amount,
                    "cost": round(amount * 0.9, 2),
                    "cost_category": miss.get("bucket"),
                    "cost_source": "CALIBRATION",
                    "remark": f"校准补漏:{miss['code']}",
                    "amount": amount,
                }
                working.append(row)
                added.append(miss["code"])

        if adjust_underpriced:
            keys = set(underpriced_keys or [])
            for warn in calibration.get("underpriced_warnings") or []:
                if keys and warn["key"] not in keys:
                    continue
                target = float((warn.get("suggested_range") or {}).get("target") or 0)
                if target <= 0:
                    continue
                # 找到同桶明细并上调成本/报价
                matched = False
                for row in working:
                    bucket = matching.classify_cost_bucket(
                        row.get("item_type"),
                        row.get("cost_category"),
                        engine._item_text(row),
                    )
                    if bucket != warn["key"]:
                        continue
                    qty = float(row.get("qty") or 1) or 1
                    row["cost"] = round(target / qty, 2)
                    row["unit_price"] = round(max(float(row.get("unit_price") or 0), target / qty / 0.7), 2)
                    row["amount"] = round(qty * float(row["unit_price"]), 2)
                    row["remark"] = (row.get("remark") or "") + f" [校准上调:{warn['key']}]"
                    matched = True
                    break
                if matched:
                    adjusted.append(warn["key"])

        persisted = None
        if quote_id:
            reuse_like = {
                "structure_items": working,
                "baseline_hours": {},
                "bom_template": [],
            }
            # 直接写回草稿
            quote = self.get_quote_for_user(quote_id)
            status = (quote.status or "").upper()
            if status not in ("DRAFT", "REJECTED", ""):
                raise HTTPException(status_code=422, detail="仅草稿/驳回状态报价可采纳校准")
            version = quote.current_version
            if not version:
                raise HTTPException(status_code=422, detail="报价缺少当前版本")
            for old in list(version.items or []):
                self.db.delete(old)
            self.db.flush()
            for payload in working:
                self.db.add(
                    QuoteItem(
                        tenant_id=self.tenant_id,
                        quote_version_id=version.id,
                        item_type=payload.get("item_type"),
                        item_name=payload.get("item_name"),
                        qty=Decimal(str(payload.get("qty") or 1)),
                        unit_price=Decimal(str(payload.get("unit_price") or 0)),
                        cost=Decimal(str(payload.get("cost") or 0)),
                        cost_category=payload.get("cost_category"),
                        cost_source=payload.get("cost_source") or "CALIBRATION",
                        specification=payload.get("specification"),
                        unit=payload.get("unit"),
                        remark=payload.get("remark"),
                    )
                )
            self.db.flush()
            total_price = sum(float(i.qty or 0) * float(i.unit_price or 0) for i in version.items)
            cost_total = sum(float(i.qty or 0) * float(i.cost or 0) for i in version.items)
            version.total_price = Decimal(str(round(total_price, 2)))
            version.cost_total = Decimal(str(round(cost_total, 2)))
            self.db.commit()
            persisted = {"quote_id": quote_id, "item_count": len(working)}
            _ = reuse_like  # silence unused in some paths

        return {
            "items": working,
            "added_missing_codes": added,
            "adjusted_keys": adjusted,
            "persisted": persisted,
        }
