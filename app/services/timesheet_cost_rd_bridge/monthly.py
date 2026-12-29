# -*- coding: utf-8 -*-
"""月度工时分摊汇总与 IPO 研发人工底稿 CSV 导出。"""

import csv
from collections import defaultdict
from decimal import Decimal
from io import StringIO
from typing import Any, Dict, List, Tuple

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.common.date_range import get_month_range_by_ym
from app.models.project import Project
from app.models.rd_project import RdProject
from app.models.timesheet_cost_rd_bridge import TimesheetCostLedger
from app.models.user import User

from .money import hours_value, money


def _period_bounds(period: str):
    try:
        year, month = map(int, period.split("-"))
        if period != f"{year:04d}-{month:02d}":
            raise ValueError
        return get_month_range_by_ym(year, month)
    except (TypeError, ValueError) as exc:
        raise HTTPException(422, "请选择有效会计月份 YYYY-MM") from exc


def _active_posts(db: Session, tenant_id: int, start, end) -> List[TimesheetCostLedger]:
    return (
        db.query(TimesheetCostLedger)
        .filter(
            TimesheetCostLedger.tenant_id == tenant_id,
            TimesheetCostLedger.entry_kind == "POST",
            TimesheetCostLedger.status == "ACTIVE",
            TimesheetCostLedger.work_date >= start,
            TimesheetCostLedger.work_date <= end,
        )
        .order_by(
            TimesheetCostLedger.user_id,
            TimesheetCostLedger.destination,
            TimesheetCostLedger.work_date,
        )
        .all()
    )


def _lookup_maps(
    db: Session, tenant_id: int, posts: List[TimesheetCostLedger]
) -> Tuple[dict, dict, dict]:
    user_ids = {p.user_id for p in posts}
    project_ids = {p.project_id for p in posts if p.project_id}
    rd_ids = {p.rd_project_id for p in posts if p.rd_project_id}
    users = {
        u.id: u
        for u in db.query(User).filter(User.tenant_id == tenant_id, User.id.in_(user_ids or {-1}))
    }
    projects = {
        p.id: p
        for p in db.query(Project).filter(
            Project.tenant_id == tenant_id, Project.id.in_(project_ids or {-1})
        )
    }
    rds = {
        r.id: r
        for r in db.query(RdProject).filter(
            RdProject.tenant_id == tenant_id, RdProject.id.in_(rd_ids or {-1})
        )
    }
    return users, projects, rds


def _project_label(post, projects, rds) -> Tuple[str, str, str]:
    if post.destination == "PROJECT":
        proj = projects.get(post.project_id)
        code = getattr(proj, "project_code", None) or f"P:{post.project_id}"
        name = getattr(proj, "project_name", None) or "客户项目"
        return "客户项目", code, name
    rd = rds.get(post.rd_project_id)
    code = getattr(rd, "project_no", None) or f"R:{post.rd_project_id}"
    name = getattr(rd, "project_name", None) or "研发课题"
    return "研发课题", code, name


def _build_lines(posts, users, projects, rds) -> List[Dict[str, Any]]:
    by_user_hours: Dict[int, Decimal] = defaultdict(lambda: Decimal("0.00"))
    for post in posts:
        by_user_hours[post.user_id] += hours_value(post.hours)
    lines = []
    for post in posts:
        total = by_user_hours[post.user_id] or Decimal("0.01")
        share = money(hours_value(post.hours) / total * 100)
        user = users.get(post.user_id)
        kind, code, name = _project_label(post, projects, rds)
        lines.append(
            {
                "user_id": post.user_id,
                "user_name": (user.real_name if user else None) or f"U{post.user_id}",
                "employee_no": getattr(user, "employee_no", None) if user else None,
                "work_date": post.work_date.isoformat(),
                "destination": post.destination,
                "project_kind": kind,
                "project_code": code,
                "project_name": name,
                "hours": hours_value(post.hours),
                "hour_share_pct": share,
                "base_hourly_rate": money(post.base_hourly_rate),
                "burden_factor": post.burden_factor,
                "amount": money(post.amount),
                "timesheet_id": post.timesheet_id,
                "ledger_id": post.id,
            }
        )
    return lines


def _summarize_people(lines: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    summary = defaultdict(
        lambda: {
            "hours": Decimal("0.00"),
            "amount": Decimal("0.00"),
            "project_hours": Decimal("0.00"),
            "rd_hours": Decimal("0.00"),
            "project_amount": Decimal("0.00"),
            "rd_amount": Decimal("0.00"),
        }
    )
    for line in lines:
        s = summary[line["user_id"]]
        s["user_id"] = line["user_id"]
        s["user_name"] = line["user_name"]
        s["hours"] += line["hours"]
        s["amount"] += line["amount"]
        if line["destination"] == "PROJECT":
            s["project_hours"] += line["hours"]
            s["project_amount"] += line["amount"]
        else:
            s["rd_hours"] += line["hours"]
            s["rd_amount"] += line["amount"]
    people = []
    for s in summary.values():
        total_h = s["hours"] or Decimal("0.01")
        people.append(
            {
                **{k: money(v) if isinstance(v, Decimal) else v for k, v in s.items()},
                "project_hour_pct": money(s["project_hours"] / total_h * 100),
                "rd_hour_pct": money(s["rd_hours"] / total_h * 100),
            }
        )
    return people


def monthly_allocation(db: Session, tenant_id: int, period: str) -> Dict[str, Any]:
    """人员 × 项目（客户 vs 研发）工时占比与人工费用分摊。"""
    if not tenant_id:
        raise HTTPException(400, "缺少租户上下文")
    start, end = _period_bounds(period)
    posts = _active_posts(db, tenant_id, start, end)
    users, projects, rds = _lookup_maps(db, tenant_id, posts)
    lines = _build_lines(posts, users, projects, rds)
    people = _summarize_people(lines)
    return {
        "period": period,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "line_count": len(lines),
        "people_count": len(people),
        "total_hours": money(sum((x["hours"] for x in lines), Decimal("0"))),
        "total_amount": money(sum((x["amount"] for x in lines), Decimal("0"))),
        "rd_amount": money(
            sum((x["amount"] for x in lines if x["destination"] == "RD"), Decimal("0"))
        ),
        "project_amount": money(
            sum((x["amount"] for x in lines if x["destination"] == "PROJECT"), Decimal("0"))
        ),
        "people": people,
        "lines": lines,
    }


def export_ipo_csv(db: Session, tenant_id: int, period: str) -> str:
    """导出 IPO 研发人工底稿 CSV（含客户/研发分流明细）。"""
    data = monthly_allocation(db, tenant_id, period)
    buf = StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "会计月份",
            "人员ID",
            "人员姓名",
            "工号",
            "工作日",
            "项目类型",
            "项目编码",
            "项目名称",
            "工时",
            "个人工时占比(%)",
            "基本时薪",
            "负担系数",
            "人工费用",
            "来源工时单ID",
            "台账ID",
        ]
    )
    for line in data["lines"]:
        writer.writerow(
            [
                period,
                line["user_id"],
                line["user_name"],
                line["employee_no"] or "",
                line["work_date"],
                line["project_kind"],
                line["project_code"],
                line["project_name"],
                str(line["hours"]),
                str(line["hour_share_pct"]),
                str(line["base_hourly_rate"]),
                str(line["burden_factor"]),
                str(line["amount"]),
                line["timesheet_id"],
                line["ledger_id"],
            ]
        )
    return buf.getvalue()
