"""项目成本来源、筛选和终验控制。"""

from datetime import date
from decimal import Decimal
from fastapi import HTTPException
from sqlalchemy import func
from app.models.project import Project, ProjectCost, Machine
from app.models.payroll_cost import CostOrigin
from app.services.payroll_cost.locking import has_table, ensure_open, CONTROLLED
from app.services.cost.cost_basis import actual_project_cost_filter
from app.utils.permission_helpers import check_project_access_or_raise
from app.common.date_range import month_start
from app.services.data_scope import DataScopeService


def visible(db, user):
    if not user.tenant_id:
        raise HTTPException(403, "请选择有效公司")
    return DataScopeService.filter_projects_by_scope(
        db, db.query(Project).filter(Project.tenant_id == user.tenant_id), user
    )


def require_project(db, user, pid):
    project = db.query(Project).filter_by(id=pid, tenant_id=user.tenant_id).first()
    if not user.tenant_id or not project:
        raise HTTPException(404, "未找到可访问的本公司项目")
    check_project_access_or_raise(db, user, pid)
    return project


def check_delivery(db, project):
    from app.services.project_final_acceptance_guard import is_project_finally_accepted

    if is_project_finally_accepted(db, project):
        raise HTTPException(
            409,
            "已终验项目禁止普通成本补录，请通过售后工单、已批准变更或财务更正流程核对",
        )


def check_mutation(db, user, pid, values, existing=None):
    p = require_project(db, user, pid)
    check_delivery(db, p)
    # IPO 内控：研发与履约成本硬隔离（未分类项目放行）
    from app.services.ipo_entry_gates import assert_rd_cost_posting_allowed

    assert_rd_cost_posting_allowed(
        db,
        tenant_id=getattr(user, "tenant_id", None) or getattr(p, "tenant_id", None),
        project_id=pid,
        project_code=getattr(p, "project_code", None),
        attempt_type="EXPENSE",
        amount=values.get("amount") or 0,
        attempted_account=values.get("account_code") or values.get("attempted_account") or "6604",
        source_ref=f"PROJECT_COST:{pid}",
        description=values.get("description"),
        spinoff_approval_id=values.get("spinoff_approval_id"),
        user_id=getattr(user, "id", None),
    )
    if existing:
        if (existing.source_type or "").upper() in CONTROLLED | {
            "WORK_ORDER",
            "BOM_COST",
            "ECN",
            "PURCHASE_ORDER",
            "OUTSOURCING_ORDER",
            "BATCH_COST",
        }:
            raise HTTPException(409, "自动成本请从原业务单更正")
        if (
            has_table(db, CostOrigin)
            and db.query(CostOrigin.id)
            .filter_by(tenant_id=user.tenant_id, origin=f"SPLIT:{existing.id}")
            .first()
        ):
            raise HTTPException(409, "已分摊原单不能修改")
        if (
            has_table(db, CostOrigin)
            and db.query(CostOrigin.id)
            .filter_by(tenant_id=user.tenant_id, origin=f"WIP:{existing.id}")
            .first()
        ):
            raise HTTPException(409, "已用于在制测算的转换原单不可直接追改")
        ensure_open(db, p.tenant_id, existing.cost_date)
    ensure_open(db, p.tenant_id, values.get("cost_date"))
    if (values.get("source_type") or "").upper() not in ("", "MANUAL"):
        raise HTTPException(422, "请勿手工填写系统归集来源")
    if values.get("cost_basis", "ACTUAL") not in ("ACTUAL", "PLAN"):
        raise HTTPException(422, "仅支持计划或实际成本")
    if "amount" in values and (
        values["amount"] is None
        or values["amount"] <= 0
        or values["amount"] != values["amount"].quantize(Decimal(".01"))
    ):
        raise HTTPException(422, "手工成本需为正数且保留到分")
    if "cost_date" in values and values["cost_date"] is None:
        raise HTTPException(422, "请选择成本发生日期")
    mid = values.get("machine_id")
    if mid and not db.query(Machine.id).filter_by(project_id=pid, id=mid).first():
        raise HTTPException(422, "机台不属于本项目")


def interval(span):
    now = date.today()
    if span == "all":
        return None
    if span == "month":
        return month_start(now)
    if span == "quarter":
        return date(now.year, 1 + 3 * ((now.month - 1) // 3), 1)
    if span == "year":
        return date(now.year, 1, 1)
    raise HTTPException(422, "时间范围无效")


def select_costs(query, span, basis):
    if basis == "actual":
        query = query.filter(actual_project_cost_filter())
    elif basis == "plan":
        query = query.filter(func.upper(ProjectCost.cost_basis) == "PLAN")
    elif basis != "all":
        raise HTTPException(422, "请选择实际、计划或全部")
    since = interval(span)
    if since:
        query = query.filter(ProjectCost.cost_date.between(since, date.today()))
    return query


def safe_cost_fields(cost):
    """遮蔽人工试算成本中的敏感字段（来源编号与金额）。"""
    if (cost.source_type or "").upper() == "LABOR_COST":
        return dict(
            source_id=None,
            source_no=None,
            description="已审批工时试算，个人核对请查看人工月结",
            amount=None,
            tax_amount=None,
        )
    return {}
