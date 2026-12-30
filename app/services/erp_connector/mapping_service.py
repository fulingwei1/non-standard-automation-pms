# -*- coding: utf-8 -*-
"""ERP 主数据与科目映射服务。"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.models.erp_connector import ErpCleanedRecord, ErpCleaningError, ErpMasterMapping
from app.services.erp_connector import constants as c
from app.services.erp_connector import master_data
from app.services.erp_connector.errors import NotFoundError, transaction
from app.services.erp_connector.parsing import loads_payload

_EDITABLE = ("erp_name", "pms_name", "remark")


def _clean(value: Any) -> Optional[str]:
    return (str(value).strip() or None) if value is not None else None


class ErpMasterMappingService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def _query(self, tenant_id: int):
        return self.db.query(ErpMasterMapping).filter(ErpMasterMapping.tenant_id == tenant_id)

    def list_mappings(
        self,
        tenant_id: int,
        *,
        mapping_type: Optional[str] = None,
        keyword: Optional[str] = None,
        is_active: Optional[bool] = None,
        offset: int = 0,
        limit: int = 20,
    ) -> Tuple[List[Dict[str, Any]], int]:
        query = self._query(tenant_id)
        if mapping_type:
            query = query.filter(ErpMasterMapping.mapping_type == mapping_type)
        if is_active is not None:
            query = query.filter(ErpMasterMapping.is_active.is_(is_active))
        query = apply_keyword_filter(
            query, ErpMasterMapping, keyword, ["erp_code", "erp_name", "pms_code", "pms_name"]
        )
        total = query.count()
        rows = apply_pagination(query.order_by(ErpMasterMapping.id.desc()), offset, limit).all()
        return [self.serialize(r) for r in rows], total

    def get(self, tenant_id: int, mapping_id: int) -> ErpMasterMapping:
        row = self._query(tenant_id).filter(ErpMasterMapping.id == mapping_id).first()
        if not row:
            raise NotFoundError("映射不存在")
        return row

    def upsert(
        self, tenant_id: int, data: Dict[str, Any], operator_id: Optional[int] = None
    ) -> ErpMasterMapping:
        kind = data.get("mapping_type")
        if kind not in c.MAPPING_TYPES:
            raise ValueError(f"不支持的映射类型: {kind}")
        erp_code = _clean(data.get("erp_code"))
        if not erp_code or not _clean(data.get("pms_code")):
            raise ValueError("ERP 编码和 PMS 编码必填")
        row = self._query(tenant_id).filter(
            ErpMasterMapping.mapping_type == kind, ErpMasterMapping.erp_code == erp_code
        ).first()
        with transaction(self.db, "该映射已存在，请刷新后重试"):
            if not row:
                row = ErpMasterMapping(tenant_id=tenant_id, mapping_type=kind, erp_code=erp_code, is_active=True)
                self.db.add(row)
            self._apply(row, data, operator_id)
        self.db.refresh(row)
        return row

    def update(
        self, tenant_id: int, mapping_id: int, data: Dict[str, Any], operator_id: Optional[int] = None
    ) -> ErpMasterMapping:
        row = self.get(tenant_id, mapping_id)
        with transaction(self.db):
            self._apply(row, data, operator_id)
        self.db.refresh(row)
        return row

    def _apply(self, row: ErpMasterMapping, data: Dict[str, Any], operator_id: Optional[int]) -> None:
        if "pms_code" in data:
            pms_code = _clean(data["pms_code"])
            if not pms_code:
                raise ValueError("PMS 编码必填")
            row.pms_code = pms_code
        for name in _EDITABLE:
            if name in data:
                setattr(row, name, _clean(data[name]))
        if data.get("is_active") is not None:
            row.is_active = bool(data["is_active"])
        if not row.pms_name:
            names = master_data.lookup_names(self.db, row.tenant_id, row.mapping_type, [row.pms_code])
            row.pms_name = (names.get(row.pms_code) or "")[:200] or None
        row.updated_by = operator_id

    def delete(self, tenant_id: int, mapping_id: int) -> None:
        row = self.get(tenant_id, mapping_id)
        with transaction(self.db):
            self.db.delete(row)

    def import_existing(self, tenant_id: int, operator_id: Optional[int] = None) -> Dict[str, int]:
        """从财务凭证导出科目映射和项目 ERP 单号导入，不覆盖已有映射。"""
        master_data.ensure_account_defaults(self.db, tenant_id)
        known = {(r.mapping_type, r.erp_code) for r in self._query(tenant_id).all()}
        created = skipped = 0
        with transaction(self.db):
            for kind in c.BLOCKING_MAPPING_TYPES:
                for erp_code, (pms_code, name) in master_data.existing_links(self.db, tenant_id, kind).items():
                    if (kind, erp_code) in known:
                        skipped += 1
                        continue
                    self.db.add(ErpMasterMapping(
                        tenant_id=tenant_id, mapping_type=kind, erp_code=erp_code,
                        erp_name=(name or "")[:200] or None, pms_code=pms_code,
                        pms_name=(name or "")[:200] or None, is_active=True,
                        remark="由系统已有科目映射/项目 ERP 单号导入", updated_by=operator_id,
                    ))
                    created += 1
        return {"created": created, "skipped": skipped}

    def active_maps(self, tenant_id: int) -> Dict[str, Dict[str, str]]:
        """mapping_type -> {erp_code: pms_code}。"""
        result: Dict[str, Dict[str, str]] = {t: {} for t in c.MAPPING_TYPES}
        for row in self._query(tenant_id).filter(ErpMasterMapping.is_active.is_(True)).all():
            result.setdefault(row.mapping_type, {})[row.erp_code] = row.pms_code
        return result

    def unmapped_items(
        self, tenant_id: int, *, mapping_type: Optional[str] = None, keyword: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """汇总流水线发现、且当前仍无启用映射的 ERP 编码。"""
        found: Dict[Tuple[str, str], Dict[str, Any]] = {}
        active = self.active_maps(tenant_id)
        for kind, code, name, count in self._observed(tenant_id):
            if not kind or not code or code in active.get(kind, {}):
                continue
            if mapping_type and kind != mapping_type:
                continue
            item = found.setdefault((kind, code), {
                "mapping_type": kind, "erp_code": code, "erp_name": None, "occurrences": 0,
                "blocking": kind in c.BLOCKING_MAPPING_TYPES,
                "suggested_pms_code": None, "suggested_pms_name": None,
            })
            item["occurrences"] += count
            item["erp_name"] = item["erp_name"] or name
        items = sorted(found.values(), key=lambda i: (not i["blocking"], -i["occurrences"], i["erp_code"]))
        if keyword:
            needle = keyword.strip().lower()
            items = [i for i in items if needle in f"{i['erp_code']} {i['erp_name'] or ''}".lower()]
        return items

    def _observed(self, tenant_id: int) -> List[Tuple[str, str, Optional[str], int]]:
        observed = []
        errors = self.db.query(ErpCleaningError.unmapped_json).filter(
            ErpCleaningError.tenant_id == tenant_id,
            ErpCleaningError.error_code == c.ERR_UNMAPPED_SUBJECT,
            ErpCleaningError.resolved.is_(False),
        ).all()
        for (payload,) in errors:
            for item in loads_payload(payload, []):
                observed.append((item["mapping_type"], item["erp_code"], item.get("erp_name"), 1))
        rec = ErpCleanedRecord
        parties = self.db.query(
            rec.counterparty_type, rec.counterparty_code, func.max(rec.counterparty_name), func.count(rec.id)
        ).filter(
            rec.tenant_id == tenant_id, rec.counterparty_code.isnot(None), rec.pms_counterparty_code.is_(None)
        ).group_by(rec.counterparty_type, rec.counterparty_code).all()
        materials = self.db.query(rec.material_code, func.count(rec.id)).filter(
            rec.tenant_id == tenant_id, rec.material_code.isnot(None), rec.pms_material_code.is_(None)
        ).group_by(rec.material_code).all()
        observed.extend(tuple(p) for p in parties)
        observed.extend((c.MAP_MATERIAL, code, None, n) for code, n in materials)
        return observed

    def unmapped_summary(self, tenant_id: int) -> Dict[str, Any]:
        items = self.unmapped_items(tenant_id)
        by_type = {t: 0 for t in c.MAPPING_TYPES}
        for item in items:
            by_type[item["mapping_type"]] = by_type.get(item["mapping_type"], 0) + 1
        top = items[:100]
        master_data.suggest(self.db, tenant_id, top)
        return {
            "total_unmapped": len(items),
            "blocking_count": sum(1 for i in items if i["blocking"]),
            "by_type": by_type,
            "items": top,
        }

    @staticmethod
    def serialize(row: ErpMasterMapping) -> Dict[str, Any]:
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
        }
