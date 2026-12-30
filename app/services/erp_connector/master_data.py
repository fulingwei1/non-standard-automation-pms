# -*- coding: utf-8 -*-
"""对接 PMS 现有主数据与财务凭证导出科目映射（只读查询）。"""

from typing import Dict, Iterable, List, Tuple

from sqlalchemy.orm import Session

from app.models.finance_voucher_export import FinanceAccountMapping
from app.models.material import Material
from app.models.project import Customer, Project
from app.models.vendor import Vendor
from app.services.erp_connector import constants as c
from app.services.finance_voucher_export.account_mapping import FinanceAccountMappingService

# 映射类型 -> (模型, 编码列, 名称列)
_SOURCES = {
    c.MAP_ACCOUNT_SUBJECT: (FinanceAccountMapping, "mapping_key", "account_name"),
    c.MAP_CUSTOMER: (Customer, "customer_code", "customer_name"),
    c.MAP_SUPPLIER: (Vendor, "supplier_code", "supplier_name"),
    c.MAP_MATERIAL: (Material, "material_code", "material_name"),
    c.MAP_PROJECT: (Project, "project_code", "project_name"),
}


def lookup_names(db: Session, tenant_id: int, mapping_type: str, codes: Iterable[str]) -> Dict[str, str]:
    """查询当前租户已有主数据的 编码 -> 名称。"""
    codes = list(set(codes))
    if not codes or mapping_type not in _SOURCES:
        return {}
    model, code_field, name_field = _SOURCES[mapping_type]
    code_col, name_col = getattr(model, code_field), getattr(model, name_field)
    rows = (
        db.query(code_col, name_col)
        .filter(model.tenant_id == tenant_id, code_col.in_(codes))
        .all()
    )
    return {code: name or "" for code, name in rows}


def ensure_account_defaults(db: Session, tenant_id: int) -> None:
    """租户尚无科目映射时灌入凭证导出模块的默认科目。"""
    exists = (
        db.query(FinanceAccountMapping.id).filter(FinanceAccountMapping.tenant_id == tenant_id).first()
    )
    # ensure_defaults 在已有数据时会与 list_mappings 相互递归，仅在空表时调用
    if not exists:
        FinanceAccountMappingService(db).ensure_defaults(tenant_id)


def existing_links(db: Session, tenant_id: int, mapping_type: str) -> Dict[str, Tuple[str, str]]:
    """已有模块中记录的 ERP 编码 -> (PMS 编码, 名称)。"""
    if mapping_type == c.MAP_ACCOUNT_SUBJECT:
        rows = (
            db.query(FinanceAccountMapping)
            .filter(FinanceAccountMapping.tenant_id == tenant_id, FinanceAccountMapping.is_active.is_(True))
            .order_by(FinanceAccountMapping.id)
            .all()
        )
        links: Dict[str, Tuple[str, str]] = {}
        for row in rows:
            links.setdefault(row.account_code, (row.mapping_key, row.account_name))
        return links
    if mapping_type == c.MAP_PROJECT:
        projects = (
            db.query(Project.erp_order_no, Project.project_code, Project.project_name)
            .filter(Project.tenant_id == tenant_id, Project.erp_order_no.isnot(None))
            .order_by(Project.id)
            .all()
        )
        return {erp: (code, name or "") for erp, code, name in projects if erp and code}
    return {}


def suggest(db: Session, tenant_id: int, items: List[dict]) -> None:
    """为未映射项补充建议的 PMS 编码（已有关联或同码主数据）。"""
    for kind in _SOURCES:
        group = [item for item in items if item["mapping_type"] == kind]
        if not group:
            continue
        links = existing_links(db, tenant_id, kind)
        same = lookup_names(db, tenant_id, kind, (item["erp_code"] for item in group))
        for item in group:
            code = item["erp_code"]
            if code in links:
                item["suggested_pms_code"], item["suggested_pms_name"] = links[code]
            elif code in same:
                item["suggested_pms_code"], item["suggested_pms_name"] = code, same[code]
