"""导入前只读检查。原单下载用于核对，不替代独立考勤或工资控制数。"""

from collections import defaultdict
from app.models.timesheet import Timesheet
from app.models.user import User
from sqlalchemy import func
from .links import fields, for_rows
from .rules import bounds, destination, LABELS
from .reconcile import company_for, staff_index


def month_rows(db, tid, month):
    first, last = bounds(month)
    people = staff_index(db, tid, company_for(db, tid))
    by_id = defaultdict(list)
    for number, uids in people.items():
        if len(uids) == 1:
            by_id[uids[0]].append(number)
    rows = (
        db.query(Timesheet)
        .filter(
            Timesheet.tenant_id == tid,
            Timesheet.work_date.between(first, last),
            ~func.upper(func.coalesce(Timesheet.status, "")).in_(
                ["CANCELLED", "REJECTED"]
            ),
        )
        .order_by(Timesheet.user_id, Timesheet.work_date, Timesheet.id)
        .all()
    )
    return by_id, rows


def inspect_month(db, tid, month):
    codes, rows = month_rows(db, tid, month)
    users = {r.user_id for r in rows}
    human = {uid for (uid,) in db.query(User.id).filter(User.tenant_id == tid)}
    approved = [r for r in rows if r.status == "APPROVED"]
    return dict(
        company=company_for(db, tid),
        period=month,
        staff=len(users),
        timesheets=len(rows),
        approved=len(approved),
        missing_employee=len(users - codes.keys()),
        pending=len(rows) - len(approved),
        missing_type=sum(t.overtime_type not in LABELS for t in approved),
        missing_destination=sum(not destination(t) for t in approved),
        missing_approval=sum(
            t.approver_id not in human
            or t.user_id == t.approver_id
            or not t.approve_time
            for t in approved
        ),
        missing_evidence=sum(not (t.work_content or "").strip() for t in approved),
        rd=sum(bool(t.rd_project_id) for t in approved),
    )


def source_rows(db, tid, month):
    codes, rows = month_rows(db, tid, month)
    links = for_rows(db, rows, tid)
    result = [
        [
            "业务账号ID",
            "工号及已绑定别名",
            "日期",
            "工时单ID",
            "类型",
            "小时",
            "唯一去向",
            "状态",
            "内容",
            "审批人",
            "审批时间",
            "机台ID",
            "生产工单ID",
            "开始",
            "结束",
            "凭证号",
        ]
    ]
    for r in rows:
        link = fields(links.get(r.id))
        result.append(
            [
                r.user_id,
                " / ".join(sorted(codes[r.user_id])),
                r.work_date,
                r.id,
                LABELS.get(r.overtime_type, "待核"),
                r.hours,
                destination(r) or "待核",
                r.status,
                r.work_content,
                r.approver_id,
                r.approve_time,
                link["machine_id"],
                link["work_order_id"],
                link["start_at"],
                link["end_at"],
                link["reference"],
            ]
        )
    return result
