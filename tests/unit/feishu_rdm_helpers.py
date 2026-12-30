# -*- coding: utf-8 -*-
"""飞书 RDM 测试共用数据。"""

from uuid import uuid4

from app.models.erp_connector import ErpRdComplianceAlert
from app.models.tenant import Tenant, TenantPlan, TenantStatus
from app.models.user import User
from app.services.erp_connector import ErpSyncService
from app.services.erp_connector import constants as c
from app.services.erp_connector.templates import template_rows


def make_tenant(db):
    suffix = uuid4().hex[:8]
    tenant = Tenant(tenant_code=f"rdm_{suffix}", tenant_name=f"rdm {suffix}",
                    status=TenantStatus.ACTIVE.value, plan_type=TenantPlan.FREE.value)
    db.add(tenant)
    db.commit()
    return tenant.id


def make_user(db, tenant_id):
    user = User(tenant_id=tenant_id, username=f"rdm_{uuid4().hex[:8]}", password_hash="x",
                real_name="rdm", is_active=True)
    db.add(user)
    db.commit()
    return user


def run(db, tid, doc, rows=None, **kw):
    payload = template_rows(c.CONNECTOR_FEISHU_RDM, doc) if rows is None else rows
    return ErpSyncService(db).run_import(
        tid, connector_type=c.CONNECTOR_FEISHU_RDM, document_type=doc, payload=payload, **kw)


def project(code="RD1", status="已通过", **kw):
    return {"project_code": code, "project_name": f"项目{code}", "start_date": "2026-01-01",
            "end_date": "2026-12-31", "tech_goal": "目标", "approval_status": status,
            "capitalize_stage": "费用化", **kw}


def hours(value="4", code="RD1", emp="E1", day="2026-03-10", **kw):
    return {"employee_code": emp, "date": day, "project_code": code, "hours": value,
            "approver": "M1", "approval_status": "APPROVED", "attendance_hours": "8", **kw}


def material(kind="耗用", pick="LL1", amount="100", **kw):
    return {"pick_order_no": pick, "pick_date": "2026-03-05", "project_code": "RD1",
            "material_code": "M1", "amount": amount, "disposition_type": kind, **kw}


def expense(code="RD1", voucher="记-1", amount="500", **kw):
    return {"period": "2026-03", "project_code": code, "account_code": "6604.01",
            "amount": amount, "voucher_no": voucher, **kw}


def alerts(db, tid, active=True):
    return [a.alert_code for a in db.query(ErpRdComplianceAlert).filter_by(
        tenant_id=tid, is_active=active).order_by(ErpRdComplianceAlert.id)]
