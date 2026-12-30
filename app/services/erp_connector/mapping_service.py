# -*- coding: utf-8 -*-
"""ERP 主数据与科目映射服务。"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set

from sqlalchemy.orm import Session

from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.models.erp_connector import ErpMasterMapping
from app.services.erp_connector.constants import MAPPING_TYPES


class ErpMasterMappingService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_mappings(
        self,
        tenant_id: int,
        *,
        mapping_type: Optional[str] = None,
        keyword: Optional[str] = None,
        unmapped_only: bool = False,
        is_active: Optional[bool] = None,
        offset: int = 0,
        limit: int = 50,
    ) -> Dict[str, Any]:
        query = self.db.query(ErpMasterMapping).filter(
            ErpMasterMapping.tenant_id == tenant_id
        )
        if mapping_type:
            query = query.filter(ErpMasterMapping.mapping_type == mapping_type)
        if is_active is not None:
            query = query.filter(ErpMasterMapping.is_active == is_active)
        if unmapped_only:
            # 未映射：pms_code 为空或占位
            query = query.filter(
                (ErpMasterMapping.pms_code == "")
                | (ErpMasterMapping.pms_code.is_(None))
                | (ErpMasterMapping.pms_code == "-")
            )
        query = apply_keyword_filter(
            query,
            ErpMasterMapping,
            keyword,
            ["erp_code", "erp_name", "pms_code", "pms_name"],
        )
        total = query.count()
        rows = (
            apply_pagination(query.order_by(ErpMasterMapping.id.desc()), offset, limit)
            .all()
        )
        return {
            "items": [self.serialize(r) for r in rows],
            "total": total,
            "offset": offset,
            "limit": limit,
        }

    def unmapped_summary(self, tenant_id: int) -> Dict[str, Any]:
        rows = (
            self.db.query(ErpMasterMapping)
            .filter(
                ErpMasterMapping.tenant_id == tenant_id,
                ErpMasterMapping.is_active.is_(True),
            )
            .all()
        )
        by_type: Dict[str, int] = {t: 0 for t in MAPPING_TYPES}
        items: List[Dict[str, Any]] = []
        for row in rows:
            if not row.pms_code or row.pms_code in ("-",):
                by_type[row.mapping_type] = by_type.get(row.mapping_type, 0) + 1
                items.append(self.serialize(row))
        return {
            "total_unmapped": sum(by_type.values()),
            "by_type": by_type,
            "items": items[:100],
        }

    def upsert(
        self,
        tenant_id: int,
        data: Dict[str, Any],
        operator_id: Optional[int] = None,
    ) -> ErpMasterMapping:
        mapping_type = data.get("mapping_type")
        if mapping_type not in MAPPING_TYPES:
            raise ValueError(f"不支持的映射类型: {mapping_type}")
        erp_code = (data.get("erp_code") or "").strip()
        pms_code = (data.get("pms_code") or "").strip()
        if not erp_code:
            raise ValueError("erp_code 必填")
        if not pms_code:
            raise ValueError("pms_code 必填")

        row = (
            self.db.query(ErpMasterMapping)
            .filter(
                ErpMasterMapping.tenant_id == tenant_id,
                ErpMasterMapping.mapping_type == mapping_type,
                ErpMasterMapping.erp_code == erp_code,
            )
            .first()
        )
        if not row:
            row = ErpMasterMapping(
                tenant_id=tenant_id,
                mapping_type=mapping_type,
                erp_code=erp_code,
            )
            self.db.add(row)
        row.erp_name = data.get("erp_name")
        row.pms_code = pms_code
        row.pms_name = data.get("pms_name")
        if "is_active" in data and data["is_active"] is not None:
            row.is_active = bool(data["is_active"])
        elif row.is_active is None:
            row.is_active = True
        row.remark = data.get("remark")
        row.updated_by = operator_id
        self.db.commit()
        self.db.refresh(row)
        return row

    def delete(self, tenant_id: int, mapping_id: int) -> None:
        row = (
            self.db.query(ErpMasterMapping)
            .filter(
                ErpMasterMapping.tenant_id == tenant_id,
                ErpMasterMapping.id == mapping_id,
            )
            .first()
        )
        if not row:
            raise ValueError("映射不存在")
        self.db.delete(row)
        self.db.commit()

    def active_code_sets(
        self, tenant_id: int
    ) -> Dict[str, Dict[str, str]]:
        """返回 mapping_type -> {erp_code: pms_code}。"""
        rows = (
            self.db.query(ErpMasterMapping)
            .filter(
                ErpMasterMapping.tenant_id == tenant_id,
                ErpMasterMapping.is_active.is_(True),
            )
            .all()
        )
        result: Dict[str, Dict[str, str]] = {t: {} for t in MAPPING_TYPES}
        for row in rows:
            if row.pms_code and row.pms_code not in ("-",):
                result.setdefault(row.mapping_type, {})[row.erp_code] = row.pms_code
        return result

    def active_erp_codes(self, tenant_id: int, mapping_type: str) -> Set[str]:
        mapping = self.active_code_sets(tenant_id).get(mapping_type, {})
        return set(mapping.keys())

    def serialize(self, row: ErpMasterMapping) -> Dict[str, Any]:
        return {
            "id": row.id,
            "tenant_id": row.tenant_id,
            "mapping_type": row.mapping_type,
            "erp_code": row.erp_code,
            "erp_name": row.erp_name,
            "pms_code": row.pms_code,
            "pms_name": row.pms_name,
            "is_active": bool(row.is_active),
            "remark": row.remark,
            "is_unmapped": (not row.pms_code) or row.pms_code in ("-",),
        }
