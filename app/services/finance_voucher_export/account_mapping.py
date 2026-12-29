# -*- coding: utf-8 -*-
"""租户科目映射服务。"""

from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.models.finance_voucher_export import (
    FinanceAccountMapping,
    FinanceVoucherExportSettings,
)
from app.services.finance_voucher_export.constants import DEFAULT_ACCOUNT_MAPPINGS


class FinanceAccountMappingService:
    """科目映射 CRUD；首次读取时灌入默认中国企业会计准则映射。"""

    def __init__(self, db: Session):
        self.db = db

    def get_settings(self, tenant_id: int) -> FinanceVoucherExportSettings:
        row = (
            self.db.query(FinanceVoucherExportSettings)
            .filter(FinanceVoucherExportSettings.tenant_id == tenant_id)
            .first()
        )
        if row:
            return row
        row = FinanceVoucherExportSettings(
            tenant_id=tenant_id, enabled=False, default_format="generic"
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def update_settings(
        self,
        tenant_id: int,
        *,
        enabled: Optional[bool] = None,
        default_format: Optional[str] = None,
        operator_id: Optional[int] = None,
    ) -> FinanceVoucherExportSettings:
        row = self.get_settings(tenant_id)
        if enabled is not None:
            row.enabled = bool(enabled)
        if default_format is not None:
            row.default_format = default_format
        row.updated_by = operator_id
        self.db.commit()
        self.db.refresh(row)
        return row

    def ensure_defaults(self, tenant_id: int) -> List[FinanceAccountMapping]:
        existing = (
            self.db.query(FinanceAccountMapping)
            .filter(FinanceAccountMapping.tenant_id == tenant_id)
            .count()
        )
        if existing:
            return self.list_mappings(tenant_id)
        rows = []
        for item in DEFAULT_ACCOUNT_MAPPINGS:
            row = FinanceAccountMapping(
                tenant_id=tenant_id,
                mapping_key=item["mapping_key"],
                account_code=item["account_code"],
                account_name=item["account_name"],
                account_side=item.get("account_side", "both"),
                category=item.get("category", "project"),
                is_post_acceptance=bool(item.get("is_post_acceptance", False)),
                description=item.get("description"),
                is_active=True,
            )
            self.db.add(row)
            rows.append(row)
        self.db.commit()
        for row in rows:
            self.db.refresh(row)
        return rows

    def list_mappings(self, tenant_id: int) -> List[FinanceAccountMapping]:
        self.ensure_defaults(tenant_id)
        return (
            self.db.query(FinanceAccountMapping)
            .filter(
                FinanceAccountMapping.tenant_id == tenant_id,
                FinanceAccountMapping.is_active.is_(True),
            )
            .order_by(FinanceAccountMapping.id)
            .all()
        )

    def get_map(self, tenant_id: int) -> Dict[str, Tuple[str, str, bool]]:
        """mapping_key -> (code, name, is_post_acceptance)."""
        result = {}
        for row in self.list_mappings(tenant_id):
            result[row.mapping_key] = (
                row.account_code,
                row.account_name,
                bool(row.is_post_acceptance),
            )
        return result

    def upsert(
        self,
        tenant_id: int,
        mapping_key: str,
        account_code: str,
        account_name: str,
        *,
        account_side: str = "both",
        category: str = "project",
        is_post_acceptance: bool = False,
        description: Optional[str] = None,
        operator_id: Optional[int] = None,
    ) -> FinanceAccountMapping:
        self.ensure_defaults(tenant_id)
        # 硬规则：终验后费用科目不得映射到主营业务成本
        if is_post_acceptance and account_code.startswith("5401"):
            raise ValueError(
                "终验后费用科目禁止映射到主营业务成本(5401)，只能计入期间费用"
            )
        if mapping_key == "after_sales" and account_code.startswith("5401"):
            raise ValueError(
                "售后/终验后费用严禁冲减主营业务成本，请使用销售/管理费用科目"
            )

        row = (
            self.db.query(FinanceAccountMapping)
            .filter(
                FinanceAccountMapping.tenant_id == tenant_id,
                FinanceAccountMapping.mapping_key == mapping_key,
            )
            .first()
        )
        if not row:
            row = FinanceAccountMapping(tenant_id=tenant_id, mapping_key=mapping_key)
            self.db.add(row)
        row.account_code = account_code
        row.account_name = account_name
        row.account_side = account_side
        row.category = category
        row.is_post_acceptance = bool(is_post_acceptance)
        if description is not None:
            row.description = description
        row.is_active = True
        row.updated_by = operator_id
        self.db.commit()
        self.db.refresh(row)
        return row

    def serialize(self, row: FinanceAccountMapping) -> Dict[str, Any]:
        return {
            "id": row.id,
            "tenant_id": row.tenant_id,
            "mapping_key": row.mapping_key,
            "account_code": row.account_code,
            "account_name": row.account_name,
            "account_side": row.account_side,
            "category": row.category,
            "is_post_acceptance": bool(row.is_post_acceptance),
            "description": row.description,
            "is_active": bool(row.is_active),
        }
