# -*- coding: utf-8 -*-
"""知识产权台账与核心技术收入占比参考视图。"""

from decimal import Decimal
from typing import List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.models.rd_tax_ledger import RdTaxIpAsset, RdTaxProject
from app.services.rd_tax_ledger.constants import IP_LEGAL_STATUSES, IP_TYPES


class RdTaxIpService:
    def __init__(self, db: Session):
        self.db = db

    def _tenant_query(self, tenant_id: int):
        return self.db.query(RdTaxIpAsset).filter(
            RdTaxIpAsset.tenant_id == tenant_id,
            RdTaxIpAsset.is_active.is_(True),
        )

    def get(self, tenant_id: int, ip_id: int) -> RdTaxIpAsset:
        row = self._tenant_query(tenant_id).filter(RdTaxIpAsset.id == ip_id).first()
        if not row:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail="知识产权记录不存在")
        return row

    def list_assets(
        self,
        tenant_id: int,
        keyword: Optional[str],
        ip_type: Optional[str],
        offset: int,
        limit: int,
    ) -> Tuple[List[RdTaxIpAsset], int]:
        query = self._tenant_query(tenant_id)
        if ip_type:
            query = query.filter(RdTaxIpAsset.ip_type == ip_type)
        query = apply_keyword_filter(
            query,
            RdTaxIpAsset,
            keyword,
            ["title", "application_no", "grant_no", "inventors"],
        )
        total = query.count()
        items = apply_pagination(
            query.order_by(RdTaxIpAsset.id.desc()), offset, limit
        ).all()
        return items, total

    def _validate_project(self, tenant_id: int, project_id: Optional[int]):
        if project_id is None:
            return
        project = (
            self.db.query(RdTaxProject)
            .filter(
                RdTaxProject.tenant_id == tenant_id,
                RdTaxProject.id == project_id,
                RdTaxProject.is_active.is_(True),
            )
            .first()
        )
        if not project:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="关联研发立项不存在")

    def create(self, tenant_id: int, data: dict) -> RdTaxIpAsset:
        if data["ip_type"] not in IP_TYPES:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="无效的知识产权类型")
        legal = data.get("legal_status", "PENDING")
        if legal not in IP_LEGAL_STATUSES:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="无效的法律状态")
        self._validate_project(tenant_id, data.get("project_id"))
        row = RdTaxIpAsset(tenant_id=tenant_id, **data)
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def update(self, tenant_id: int, ip_id: int, data: dict) -> RdTaxIpAsset:
        row = self.get(tenant_id, ip_id)
        if "ip_type" in data and data["ip_type"] is not None:
            if data["ip_type"] not in IP_TYPES:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="无效的知识产权类型")
        if "legal_status" in data and data["legal_status"] is not None:
            if data["legal_status"] not in IP_LEGAL_STATUSES:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="无效的法律状态")
        if "project_id" in data:
            self._validate_project(tenant_id, data.get("project_id"))
        for key, value in data.items():
            if value is not None or key in ("project_id", "remark"):
                setattr(row, key, value)
        self.db.commit()
        self.db.refresh(row)
        return row

    def core_tech_ratio_view(self, tenant_id: int, fiscal_year: int) -> dict:
        """核心技术收入占比参考视图（按授权/登记日所在年度）。"""
        query = self._tenant_query(tenant_id).filter(
            RdTaxIpAsset.grant_date.isnot(None),
            func.extract("year", RdTaxIpAsset.grant_date) == fiscal_year,
        )
        items = query.order_by(RdTaxIpAsset.id.desc()).all()
        total_revenue = sum(
            (Decimal(str(i.core_tech_revenue or 0)) for i in items), Decimal("0")
        )
        core_count = sum(1 for i in items if i.is_core_technology)
        return {
            "fiscal_year": fiscal_year,
            "total_core_tech_revenue": total_revenue,
            "total_ip_count": len(items),
            "core_tech_ip_count": core_count,
            "items": items,
        }

    def counts(self, tenant_id: int) -> dict:
        q = self._tenant_query(tenant_id)
        total = q.count()
        granted = q.filter(RdTaxIpAsset.legal_status == "GRANTED").count()
        return {"ip_total": total, "ip_granted": granted}
