"""工作台汇总卡片。"""

from datetime import date
from typing import Optional
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.models.workshop_material_cost_bridge import (
    WmcIssue,
    WmcIssueLine,
    WmcReturn,
    WmcReturnLine,
    WmcOverIssue,
    WmcCostPosting,
)
from app.common.date_range import get_month_range, get_month_range_by_ym
from .constants import (
    ISSUE_ISSUED,
    RETURN_RETURNED,
    OVER_PENDING,
    POST_POSTED,
    POST_KIND,
)
from .quota import money, require_tenant
from .reconcile import variance_board


def summary(db: Session, user, month: Optional[str] = None) -> dict:
    tid = require_tenant(user)
    today = date.today()
    if month:
        year, mon = [int(x) for x in month.split("-")]
        start, end = get_month_range_by_ym(year, mon)
        month_key = month
    else:
        start, end = get_month_range(today)
        month_key = today.strftime("%Y-%m")

    issued = (
        db.query(func.coalesce(func.sum(WmcIssueLine.amount), 0))
        .join(WmcIssue, WmcIssue.id == WmcIssueLine.issue_id)
        .filter(
            WmcIssue.tenant_id == tid,
            WmcIssue.status == ISSUE_ISSUED,
            WmcIssue.issue_date >= start,
            WmcIssue.issue_date <= end,
        )
        .scalar()
    )
    returned = (
        db.query(func.coalesce(func.sum(WmcReturnLine.amount), 0))
        .join(WmcReturn, WmcReturn.id == WmcReturnLine.return_id)
        .filter(
            WmcReturn.tenant_id == tid,
            WmcReturn.status == RETURN_RETURNED,
            WmcReturn.return_date >= start,
            WmcReturn.return_date <= end,
        )
        .scalar()
    )
    pending_over = (
        db.query(func.count(WmcOverIssue.id))
        .filter_by(tenant_id=tid, status=OVER_PENDING)
        .scalar()
    )

    board = variance_board(db, user, month=month_key)
    over_loss = board["summary"].get("over_loss", 0)

    issued_wos = {
        r[0]
        for r in db.query(WmcIssue.work_order_id)
        .filter(
            WmcIssue.tenant_id == tid,
            WmcIssue.status == ISSUE_ISSUED,
            WmcIssue.work_order_id.isnot(None),
        )
        .distinct()
        .all()
        if r[0]
    }
    posted_wos = {
        r[0]
        for r in db.query(WmcCostPosting.work_order_id)
        .filter(
            WmcCostPosting.tenant_id == tid,
            WmcCostPosting.kind == POST_KIND,
            WmcCostPosting.status == POST_POSTED,
            WmcCostPosting.work_order_id.isnot(None),
        )
        .distinct()
        .all()
        if r[0]
    }
    pending_post = len(issued_wos - posted_wos)

    return {
        "month": month_key,
        "net_issue_cost": money(money(issued) - money(returned)),
        "pending_over_issues": int(pending_over or 0),
        "over_loss_projects": int(over_loss or 0),
        "pending_post_work_orders": pending_post,
    }
