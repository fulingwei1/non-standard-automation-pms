# -*- coding: utf-8 -*-
"""飞书 RDM 研发合规确定性规则。输入为标准化后的记录字典，输出为红灯列表。"""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from app.services.erp_connector import constants as c
from app.services.erp_connector.connectors.rdm_fields import is_rejected, is_unapproved

Row = Dict[str, Any]
ZERO = Decimal("0")


def dec(value: Any) -> Decimal:
    try:
        return Decimal(str(value)) if value not in (None, "") else ZERO
    except InvalidOperation:
        return ZERO


def fmt(value: Any) -> str:
    return format(dec(value).normalize(), "f")


def money(value: Any) -> str:
    return f"{dec(value):.2f}"


def _alert(code: str, row: Row, message: str, detail: Row, amount: Any = ZERO) -> Row:
    return {
        "alert_code": code, "source_key": row.get("source_key") or "",
        "source_hash": row["source_hash"], "document_type": row["document_type"],
        "document_no": row["document_no"], "document_date": row["document_date"],
        "project_code": row.get("project_code"), "amount_impact": abs(dec(amount)),
        "message": message[:500], "detail": detail,
    }


def _group(rows: Iterable[Row], key) -> List[List[Row]]:
    groups: Dict[Tuple, List[Row]] = defaultdict(list)
    for row in rows:
        groups[key(row)].append(row)
    return list(groups.values())


def _ident(value: Any) -> str:
    return str(value or "").strip().upper()


# ---------- 工时 ----------

def _attendance_alert(day_rows: List[Row]) -> Optional[Row]:
    """同一员工同一天跨项目工时合计后与考勤比对。"""
    anchor = day_rows[0]
    total = sum((dec(r.get("quantity")) for r in day_rows), ZERO)
    reported = [dec(r["attendance_hours"]) for r in day_rows if r.get("attendance_hours") is not None]
    # 各行考勤不一致时取较小值，从严核查
    attendance = min(reported) if reported else None
    who = f"员工 {anchor.get('employee_code')} 在 {anchor['document_date']}"
    detail = {
        "employee_code": anchor.get("employee_code"), "total_hours": fmt(total),
        "attendance_hours": None if attendance is None else fmt(attendance),
        "projects": sorted({r.get("project_code") or "" for r in day_rows}),
    }
    code = c.ALERT_RD_TIMESHEET_OVER_ATTENDANCE
    if attendance is not None and total > attendance:
        return _alert(code, anchor, f"{who} 填报工时合计 {fmt(total)}h，超过考勤 {fmt(attendance)}h", detail)
    flagged = next((r for r in day_rows if r.get("attendance_diff_flag")), None)
    if flagged:
        return _alert(code, flagged, f"{who} 的工时被标记为考勤比对差异", {**detail, "attendance_diff_flag": True})
    return None


def _self_approved(row: Row) -> bool:
    approvers = {_ident(a) for a in row.get("approvers") or []}
    approvers |= {_ident(row.get("approver_name"))}
    employee = {_ident(row.get("employee_code")), _ident(row.get("employee_name"))}
    return bool((approvers & employee) - {""})


def check_timesheets(rows: Iterable[Row]) -> List[Row]:
    valid = [r for r in rows if not is_rejected(r.get("approval_status") or "")]
    alerts = []
    for day_rows in _group(valid, lambda r: (_ident(r.get("employee_code")), r["document_date"])):
        alert = _attendance_alert(day_rows)
        if alert:
            alerts.append(alert)
    for row in valid:
        if _self_approved(row):
            alerts.append(_alert(
                c.ALERT_RD_TIMESHEET_SELF_APPROVE, row,
                f"员工 {row.get('employee_code')} 在 {row['document_date']} 的工时由本人审批",
                {"employee_code": row.get("employee_code"), "approvers": row.get("approvers") or [],
                 "hours": fmt(row.get("quantity"))},
            ))
    return alerts


# ---------- 领料处置 ----------

def _pick_key(row: Row) -> Tuple:
    return (row.get("pick_order_no"), row.get("project_code"), row.get("material_code"))


def effective_dispositions(rows: Iterable[Row]) -> List[Row]:
    """同一领料行补录处置去向后，从未处置行中扣掉已处置金额。"""
    rows = list(rows)
    disposed: Dict[Tuple, Decimal] = defaultdict(Decimal)
    for row in rows:
        if row.get("disposition_type") != c.RD_DISPOSITION_PENDING:
            disposed[_pick_key(row)] += dec(row.get("amount"))
    result = []
    for row in rows:
        key = _pick_key(row)
        if row.get("disposition_type") == c.RD_DISPOSITION_PENDING and disposed[key] > 0:
            amount = dec(row.get("amount"))
            used = min(amount, disposed[key])
            disposed[key] -= used
            if amount == used:
                continue
            row = {**row, "amount": money(amount - used), "disposition_status": "部分处置"}
        result.append(row)
    return result


def check_dispositions(rows: Iterable[Row]) -> List[Row]:
    alerts = []
    for group in _group(effective_dispositions(rows), _pick_key):
        offset_total = sum((dec(r.get("offset_amount")) for r in group), ZERO)
        for row in group:
            pick = row.get("pick_order_no")
            detail = {"pick_order_no": pick, "material_code": row.get("material_code"),
                      "amount": money(row.get("amount"))}
            if row.get("disposition_open"):
                state = row.get("disposition_status") or "未填写处置方式"
                alerts.append(_alert(
                    c.ALERT_RD_MATERIAL_OPEN_LOOP, row,
                    f"领料单 {pick} 物料 {row.get('material_code')} 未完成处置闭环（{state}）",
                    detail, row.get("amount"),
                ))
            if not row.get("resold") or dec(row.get("offset_amount")) > 0:
                continue
            # 样机行标记已转售时，可由同一领料行的转售冲减记录完成冲减
            if row.get("disposition_type") != c.RD_DISPOSITION_RESALE_OFFSET and offset_total > 0:
                continue
            alerts.append(_alert(
                c.ALERT_RD_PROTOTYPE_UNOFFSET, row,
                f"领料单 {pick} 物料 {row.get('material_code')} 已转售，但未冲减研发费用",
                {**detail, "offset_amount": "0.00"}, row.get("amount"),
            ))
    return alerts


# ---------- 费用归集 ----------

def _project_keys(row: Row) -> Set[str]:
    return {k for k in (row.get("project_code"), row.get("pms_project_code")) if k}


def check_expenses(rows: Iterable[Row], projects: Iterable[Row]) -> List[Row]:
    approved: Set[str] = set()
    pending: Dict[str, str] = {}
    for project in projects:
        status = project.get("approval_status") or ""
        if is_unapproved(status):
            pending.update({k: status for k in _project_keys(project)})
        else:
            approved |= _project_keys(project)
    alerts = []
    for row in rows:
        keys = _project_keys(row)
        voucher, code = row.get("voucher_no") or row["document_no"], row.get("project_code")
        detail = {"voucher_no": voucher, "account_code": row.get("account_code"),
                  "amount": money(row.get("amount"))}
        if not keys & approved:
            status = next((pending[k] for k in sorted(keys) if k in pending), None)
            if not code:
                reason = "未关联研发项目"
            elif status:
                reason = f"项目 {code} 立项未通过（{status}）"
            else:
                reason = f"项目 {code} 不在立项清单中"
            alerts.append(_alert(
                c.ALERT_RD_EXPENSE_WITHOUT_PROJECT, row,
                f"凭证 {voucher} 归集研发费用 {detail['amount']}，{reason}",
                {**detail, "approval_status": status}, row.get("amount"),
            ))
        if row.get("mixed_use_alert"):
            alerts.append(_alert(
                c.ALERT_RD_EXPENSE_MIXED_USE, row,
                f"凭证 {voucher} 归集的研发费用 {detail['amount']} 含非研发混用",
                detail, row.get("amount"),
            ))
    return alerts
