"""财务成本中心 · 人工月结。按租户隔离，不从客户端接收数据库连接或路径。"""

import csv
from io import StringIO
from uuid import UUID
from decimal import Decimal
from datetime import datetime
from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
)
from sqlalchemy.orm import Session
from app.api import deps
from app.core import security
from app.models.user import User
from app.models.payroll_cost import (
    PayrollPeriod,
    PayrollRun,
    PayrollEvent,
    CostPosting,
    CostOrigin,
    PayrollAccess,
    LaborTimeLink,
)
from app.common.pagination import PaginationParams, get_pagination_query
from app.common.query_filters import apply_keyword_filter
from app.services.payroll_cost import book, bridge
from app.services.payroll_cost.approval import capabilities
from app.services.payroll_cost.locking import has_table
from app.services.payroll_cost.rules import Command, ImportData, dec, LABELS, bounds
from app.services.payroll_cost.reconcile import company_for


def ready(
    response: Response,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.get_current_active_user),
):
    book.rights(db, user)
    response.headers["Cache-Control"] = "private, no-store"
    if not all(
        has_table(db, m)
        for m in (
            PayrollPeriod,
            PayrollRun,
            PayrollEvent,
            CostPosting,
            CostOrigin,
            PayrollAccess,
            LaborTimeLink,
        )
    ):
        raise HTTPException(
            503, "人工核算表未安装，请执行相应的 20261223_payroll_cost 增量迁移"
        )


router = APIRouter(
    prefix="/payroll-cost",
    tags=["人工核算"],
    dependencies=[
        Depends(security.require_permission("hr:read_sensitive")),
        Depends(deps.require_module("cost-finance")),
        Depends(ready),
    ],
)
Database = Depends(deps.get_db)
Actor = Depends(security.get_current_active_user)


def _call(db, fn, *args, **kwargs):
    try:
        return fn(db, *args, **kwargs)
    except ValueError as exc:
        db.rollback()
        if hasattr(exc, "errors"):
            raise HTTPException(422, "工资来源包含缺失或无效字段") from exc
        raise HTTPException(422, str(exc)) from exc


@router.get("/reviewers")
def reviewers(
    keyword: str = Query("", max_length=50),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Database,
    user: User = Actor,
):
    q = db.query(User).filter(
        User.tenant_id == user.tenant_id,
        User.is_active.is_(True),
        User.id != user.id,
        User.is_superuser.is_(False),
    )
    q = apply_keyword_filter(q, User, keyword, ["real_name", "username", "department"])
    rows = [
        dict(id=p.id, name=p.real_name or p.username, department=p.department)
        for p in q.order_by(User.id)
        if capabilities(db, p)["review"]
    ]
    return pagination.to_response(
        rows[pagination.offset : pagination.offset + pagination.limit], len(rows)
    )


def csv_file(name, rows):
    io = StringIO()
    writer = csv.writer(io)
    for row in rows:
        writer.writerow(
            [
                (
                    "'" + s
                    if isinstance(s, str)
                    and s.lstrip().startswith(("=", "+", "-", "@"))
                    else s
                )
                for s in row
            ]
        )
    return Response(
        content=io.getvalue().encode("utf-8-sig"),
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="{name}.csv"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/template/{kind}")
def template(kind: str):
    if kind not in bridge.FILES:
        raise HTTPException(404, "没有该模板")
    return csv_file(kind, [list(bridge.FILES[kind][0])])


def record_access(db, user, month, job, purpose):
    db.add(
        PayrollAccess(
            tenant_id=user.tenant_id,
            period=month,
            actor_id=user.id,
            run_id=job["id"] if job else None,
            purpose=purpose,
            accessed_at=datetime.now(),
        )
    )
    db.commit()


@router.get("/{month}/readiness")
def readiness(month: str, db: Session = Database, user: User = Actor):
    from app.services.payroll_cost.readiness import inspect_month

    result = _call(db, inspect_month, user.tenant_id, month)
    record_access(db, user, month, None, "CHECK")
    return result


@router.get("/{month}/sources")
def approved_hours(month: str, db: Session = Database, user: User = Actor):
    from app.services.payroll_cost.readiness import source_rows

    rows = _call(db, source_rows, user.tenant_id, month)
    record_access(db, user, month, None, "HOURS")
    return csv_file(f"worklogs-{month}", rows)


@router.get("/{month}/release")
def confirmed_roster(month: str, db: Session = Database, user: User = Actor):
    try:
        bounds(month)
        people, version = bridge.release(
            user.tenant_id, company_for(db, user.tenant_id), month
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    rows = [
        ["工号", "应计正常工资", "加班费合计", "版本", "发布批次", "月份", "来源摘要"]
    ]
    for code, (normal, extra) in sorted(people.items()):
        rows.append(
            [
                code,
                dec(normal),
                dec(extra),
                version["version"],
                version["release_id"],
                month,
                version["sha"],
            ]
        )
    record_access(db, user, month, None, "RELEASE")
    return csv_file(f"release-{month}", rows)


@router.get("/{month}/access")
def access(
    month: str,
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Database,
    user: User = Actor,
):
    from app.common.query_filters import apply_pagination

    if not book.rights(db, user)["review"]:
        raise HTTPException(403, "需财务复核权限")
    try:
        bounds(month)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    query = db.query(PayrollAccess).filter_by(tenant_id=user.tenant_id, period=month)
    records = apply_pagination(
        query.order_by(PayrollAccess.id.desc()), pagination.offset, pagination.limit
    )
    return pagination.to_response(
        [
            dict(
                id=r.id,
                actor=r.actor_id,
                run_id=r.run_id,
                purpose=r.purpose,
                at=r.accessed_at,
            )
            for r in records
        ],
        query.count(),
    )


@router.get("/{month}")
def get_month(
    month: str,
    version: int | None = Query(None, ge=1),
    db: Session = Database,
    user: User = Actor,
):
    data = _call(db, book.view, user, month, version=version)
    if data["current"]:
        record_access(db, user, month, data["current"], "VIEW")
    return data


@router.get("/{month}/export")
def export_month(
    month: str,
    version: int = Query(..., ge=1),
    db: Session = Database,
    user: User = Actor,
):
    detail = _call(db, book.view, user, month, version=version)
    job = detail["current"]
    if not job:
        raise HTTPException(404, "该月尚无核算单")
    rows = [
        [
            "公司",
            "月份",
            "版本",
            "状态",
            "工号",
            "日期",
            "原工时ID",
            "任务依据",
            "考勤依据",
            "类型",
            "去向",
            "小时",
            "正常薪酬",
            "单位承担",
            "加班费",
            "金额",
            "指纹",
            "工单ID",
            "机台ID",
            "开始",
            "结束",
            "任务凭证",
            "加班直归凭证",
            "审批人ID",
            "审批时间",
            "核定来源",
            "批次号",
        ]
    ]
    for t in job["lines"]:
        rows.append(
            [
                detail["company"],
                month,
                version,
                job["status"],
                t["employee_no"],
                t["date"],
                t["id"],
                t["evidence"],
                t["attendance"],
                LABELS[t["kind"]],
                t["destination"],
                *[dec(t[k]) for k in ("hours", "base", "employer", "extra", "amount")],
                job["snapshot"],
                t["work_order_id"],
                t["machine_id"],
                t["start_at"],
                t["end_at"],
                t["reference"],
                t.get("direct_ref"),
                t["approver"],
                t["approved"],
                job["source"],
                job["source_ref"],
            ]
        )
    record_access(db, user, month, job, "EXPORT")
    return csv_file(f"labor-{month}-v{version}", rows)


@router.post("/{month}/actions")
def action(month: str, cmd: Command, db: Session = Database, user: User = Actor):
    return _call(db, book.execute, user, month, cmd)


@router.post("/{month}/import")
def import_month(
    month: str,
    payroll: UploadFile = File(...),
    attendance: UploadFile = File(...),
    direct: UploadFile | None = File(None),
    revision: int = Form(..., ge=0),
    request_id: UUID = Form(...),
    staff_count: int = Form(..., gt=0),
    control_total: Decimal = Form(...),
    source_ref: str = Form(..., min_length=2, max_length=150),
    verified: bool = Form(...),
    use_release: bool = Form(False),
    db: Session = Database,
    user: User = Actor,
):
    if not book.rights(db, user)["prepare"]:
        raise HTTPException(403, "无薪酬制单权限")
    try:
        data = []
        for f, is_pay in (
            (payroll, "payroll"),
            (attendance, "attendance"),
            (direct, "direct"),
        ):
            if f is None or is_pay == "direct" and not f.filename:
                data.append([])
                continue
            raw = f.file.read(16777217)
            if len(raw) > 16777216:
                raise ValueError("每份文件上限16 MB")
            data.append(bridge.read_csv(raw, is_pay))
        batch = ImportData(
            company=company_for(db, user.tenant_id),
            period=month,
            source_ref=source_ref,
            staff_count=staff_count,
            control_total=control_total,
            verified=verified,
            payroll=data[0],
            attendance=data[1],
            direct=data[2],
        )
        cmd = Command(
            action="stage", request_id=request_id, revision=revision, batch=batch
        )
    except ValueError as exc:
        msg = exc.errors()[0]["msg"] if hasattr(exc, "errors") else str(exc)
        raise HTTPException(422, msg) from exc
    return _call(
        db, book.execute, user, month, cmd, "RELEASE" if use_release else "FILE"
    )
