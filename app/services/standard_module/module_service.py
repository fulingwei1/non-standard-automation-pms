# -*- coding: utf-8 -*-
"""标准模块主数据：列表/详情（兼容旧接口字段）。"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.models.standard_module import AiStandardModule
from app.services.standard_module.category import normalize_category


class StandardModuleService:
    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id

    def list_modules(
        self,
        *,
        keyword: Optional[str] = None,
        category: Optional[str] = None,
        offset: int = 0,
        limit: int = 50,
    ) -> Dict[str, Any]:
        query = self.db.query(AiStandardModule).filter(
            AiStandardModule.tenant_id == self.tenant_id
        )
        if category:
            query = query.filter(
                AiStandardModule.category == normalize_category(category)
            )
        query = apply_keyword_filter(
            query,
            AiStandardModule,
            keyword,
            ["module_name", "module_code", "description", "category"],
        )
        query = query.order_by(
            AiStandardModule.source_count.desc(), AiStandardModule.id.desc()
        )
        total = query.count()
        rows = apply_pagination(query, offset, limit).all()
        return {
            "total": total,
            "modules": [self._to_compat(r) for r in rows],
        }

    def get_module(self, module_id: int) -> Dict[str, Any]:
        mod = (
            self.db.query(AiStandardModule)
            .filter(
                AiStandardModule.id == module_id,
                AiStandardModule.tenant_id == self.tenant_id,
            )
            .first()
        )
        if not mod:
            raise ValueError("标准模块不存在")
        data = self._to_compat(mod)
        data["owner_id"] = mod.owner_id
        data["owner_dept_id"] = mod.owner_dept_id
        data["current_version_id"] = mod.current_version_id
        data["replacement_module_id"] = mod.replacement_module_id
        data["usage_count"] = mod.usage_count or 0
        data["module_code"] = mod.module_code
        return data

    @staticmethod
    def _to_compat(mod: AiStandardModule) -> Dict[str, Any]:
        comps: List[Any] = []
        raw = mod.typical_components
        if isinstance(raw, str):
            try:
                comps = json.loads(raw) if raw else []
            except (TypeError, ValueError, json.JSONDecodeError):
                comps = []
        elif isinstance(raw, list):
            comps = raw
        return {
            "id": mod.id,
            "module_name": mod.module_name,
            "module_code": mod.module_code,
            "category": mod.category,
            "description": mod.description,
            "components": comps,
            "ref_cost": float(mod.ref_cost or 0),
            "source_count": mod.source_count or 0,
            "usage_count": mod.usage_count or 0,
            "current_version_id": mod.current_version_id,
            "replacement_module_id": mod.replacement_module_id,
        }
