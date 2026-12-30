# -*- coding: utf-8 -*-
"""模块版本内容写入：BOM 行、AVL、资产引用（仅草稿可改）。"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.standard_module import (
    AiModuleAsset,
    AiModuleAvlItem,
    AiModuleBomItem,
    AiModuleVersion,
)


def _parse_date(value: Any) -> Optional[date]:
    if not value:
        return None
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


class ModuleContentService:
    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id

    def add_bom_item(self, version_id: int, payload: Dict[str, Any]) -> AiModuleBomItem:
        version = self._draft_version(version_id)
        row = AiModuleBomItem(
            tenant_id=self.tenant_id,
            module_version_id=version.id,
            line_no=int(payload.get("line_no") or 1),
            parent_line_no=payload.get("parent_line_no"),
            material_id=payload.get("material_id"),
            material_code=payload.get("material_code"),
            quantity=Decimal(str(payload.get("quantity") or 0)),
            quantity_param=payload.get("quantity_param"),
            unit=payload.get("unit"),
            cost_category=payload.get("cost_category"),
            is_optional=bool(payload.get("is_optional")),
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def add_avl_item(self, bom_item_id: int, payload: Dict[str, Any]) -> AiModuleAvlItem:
        bom = self._get_bom(bom_item_id)
        self._draft_version(bom.module_version_id)
        row = AiModuleAvlItem(
            tenant_id=self.tenant_id,
            module_bom_item_id=bom.id,
            material_id=payload.get("material_id") or bom.material_id,
            brand=payload.get("brand"),
            supplier_avl_entry_id=payload.get("supplier_avl_entry_id"),
            priority=int(payload.get("priority") or 1),
            valid_from=_parse_date(payload.get("valid_from")),
            valid_to=_parse_date(payload.get("valid_to")),
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def add_asset(self, version_id: int, payload: Dict[str, Any]) -> AiModuleAsset:
        version = self._draft_version(version_id)
        row = AiModuleAsset(
            tenant_id=self.tenant_id,
            module_version_id=version.id,
            asset_type=str(payload.get("asset_type") or "DOCUMENT")[:40],
            document_id=payload.get("document_id"),
            external_type=payload.get("external_type"),
            external_id=payload.get("external_id"),
            asset_revision=payload.get("asset_revision"),
            checksum=payload.get("checksum"),
            confidentiality=payload.get("confidentiality"),
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def list_bom(self, version_id: int) -> List[AiModuleBomItem]:
        self._get_version(version_id)
        return (
            self.db.query(AiModuleBomItem)
            .filter(
                AiModuleBomItem.tenant_id == self.tenant_id,
                AiModuleBomItem.module_version_id == version_id,
            )
            .order_by(AiModuleBomItem.line_no.asc())
            .all()
        )

    def list_assets(self, version_id: int) -> List[AiModuleAsset]:
        self._get_version(version_id)
        return (
            self.db.query(AiModuleAsset)
            .filter(
                AiModuleAsset.tenant_id == self.tenant_id,
                AiModuleAsset.module_version_id == version_id,
            )
            .all()
        )

    def copy_components_as_bom(
        self, version_id: int, components: List[Any]
    ) -> int:
        """采纳候选时把典型组成落成模块 BOM 行，不写项目 bom_headers。"""
        saved = 0
        for idx, item in enumerate(components or [], start=1):
            if not isinstance(item, dict):
                continue
            self.add_bom_item(
                version_id,
                {
                    "line_no": idx,
                    "material_code": item.get("material_code") or item.get("name"),
                    "quantity": item.get("qty") or item.get("quantity") or 1,
                    "unit": item.get("unit"),
                    "material_id": item.get("material_id"),
                },
            )
            saved += 1
        return saved

    def _get_version(self, version_id: int) -> AiModuleVersion:
        row = (
            self.db.query(AiModuleVersion)
            .filter(
                AiModuleVersion.id == version_id,
                AiModuleVersion.tenant_id == self.tenant_id,
            )
            .first()
        )
        if not row:
            raise HTTPException(status_code=404, detail="模块版本不存在")
        return row

    def _draft_version(self, version_id: int) -> AiModuleVersion:
        row = self._get_version(version_id)
        if row.status not in {"DRAFT", "REVIEWED"}:
            raise HTTPException(status_code=400, detail="已发布/淘汰版本内容不可修改")
        return row

    def _get_bom(self, bom_item_id: int) -> AiModuleBomItem:
        row = (
            self.db.query(AiModuleBomItem)
            .filter(
                AiModuleBomItem.id == bom_item_id,
                AiModuleBomItem.tenant_id == self.tenant_id,
            )
            .first()
        )
        if not row:
            raise HTTPException(status_code=404, detail="模块 BOM 行不存在")
        return row
