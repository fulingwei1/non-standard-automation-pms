# -*- coding: utf-8 -*-
"""飞书 RDM 研发台账与红灯接入「凭证与研发循环」。只读取真实数据，排除样例批次。"""

from __future__ import annotations

import logging
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Sequence, Tuple

from sqlalchemy.exc import SQLAlchemyError

from app.models.erp_connector import ErpCleanedRecord, ErpRdComplianceAlert, ErpSyncBatch
from app.services.erp_connector import constants as c
from app.services.erp_connector.ledger_service import safe_cell
from app.services.erp_connector.rd_compliance import RdComplianceService
from app.services.erp_connector.rd_rules import ZERO, dec, effective_dispositions, fmt, money
from app.services.ipo_workpaper_hub.adapters import SourceAdapters, table_ready
from app.services.ipo_workpaper_hub.constants import CYCLE_VOUCHER

logger = logging.getLogger(__name__)
Row = Dict[str, Any]
_TRACE = ["来源批次号", "来源哈希"]


def _within(row: Row, start: date, end: date) -> bool:
    return start.isoformat() <= row["document_date"] <= end.isoformat()


def _active_project(row: Row, start: date, end: date, used: set) -> bool:
    """立项与报告期有交集，或本期有发生额。"""
    if row.get("project_code") in used:
        return True
    return row["document_date"] <= end.isoformat() and (row.get("end_date") or "9999") >= start.isoformat()


def _load(adapters: SourceAdapters, start: date, end: date) -> Dict[str, List[Row]]:
    svc, tid = RdComplianceService(adapters.db), adapters.tenant_id
    data = {
        "timesheets": svc.records(tid, c.DOC_RD_TIMESHEET, start=start, end=end),
        "materials": [r for r in effective_dispositions(svc.records(tid, c.DOC_RD_MATERIAL_DISPOSITION))
                      if _within(r, start, end)],
        "expenses": svc.records(tid, c.DOC_RD_EXPENSE_VOUCHER, start=start, end=end),
        "alerts": svc.active_alerts(tid, start=start, end=end),
    }
    used = {r.get("project_code") for rows in data.values() for r in rows}
    data["projects"] = [r for r in svc.records(tid, c.DOC_RD_PROJECT) if _active_project(r, start, end, used)]
    ids = list({r["batch_id"] for rows in data.values() for r in rows})
    numbers: Dict[int, str] = {}
    for i in range(0, len(ids), 500):
        numbers.update(adapters.db.query(ErpSyncBatch.id, ErpSyncBatch.batch_no).filter(
            ErpSyncBatch.tenant_id == tid, ErpSyncBatch.id.in_(ids[i:i + 500])).all())
    for rows in data.values():
        for row in rows:
            row["batch_no"] = numbers.get(row["batch_id"], "")
    return data


def load_rdm(adapters: SourceAdapters, start: date, end: date) -> Dict[str, List[Row]]:
    """同一次扫描与组装共用一份数据。"""
    cache = adapters.__dict__.setdefault("_rdm_cache", {})
    if (start, end) not in cache:
        data = {k: [] for k in ("projects", "timesheets", "materials", "expenses", "alerts")}
        if all(table_ready(adapters.db, m) for m in (ErpCleanedRecord, ErpRdComplianceAlert)):
            try:
                data = _load(adapters, start, end)
            except SQLAlchemyError as exc:
                logger.warning("飞书 RDM 台账读取失败: %s", exc)
                adapters.gaps.append("飞书 RDM 研发台账查询失败")
        else:
            adapters.gaps.append("表未安装: erp_rd_compliance_alerts")
        cache[(start, end)] = data
    return cache[(start, end)]


def _sum(rows: Sequence[Row], field: str) -> Decimal:
    return sum((dec(r.get(field)) for r in rows), ZERO)


def rdm_findings(adapters: SourceAdapters, start: date, end: date) -> List[Row]:
    """按红灯类型 + 项目汇总为整改事项，逐条明细见 rd_compliance_redlights。"""
    groups: Dict[Tuple[str, str], List[Row]] = defaultdict(list)
    for alert in load_rdm(adapters, start, end)["alerts"]:
        groups[(alert["alert_code"], alert["project_code"] or "")].append(alert)
    findings = []
    for (code, project), alerts in groups.items():
        first = alerts[0]
        title = first["message"] if len(alerts) == 1 else (
            f"{first['alert_label']}：项目 {project or '未关联'} 共 {len(alerts)} 条")
        findings.append({
            "anomaly_type": code, "cycle_key": CYCLE_VOUCHER, "severity": "RED",
            "project_id": None, "related_project_id": None, "title": title,
            "amount_impact": float(_sum(alerts, "amount_impact")),
            "detail": {
                "source": c.CONNECTOR_FEISHU_RDM, "project_code": project or None,
                "alert_count": len(alerts),
                "document_nos": [a["document_no"] for a in alerts[:20]],
                "detail_table": "04_voucher_rd/rd_compliance_redlights.csv",
            },
        })
    return findings


def _table(name: str, headers: List[str], rows: List[List[Any]]) -> Row:
    return {"name": name, "headers": headers, "row_count": len(rows),
            "rows": [[safe_cell(v) for v in row] for row in rows]}


def _detail(name: str, headers: List[str], rows: List[Row], cells) -> Row:
    return _table(name, headers + _TRACE, [[*cells(r), r["batch_no"], r["source_hash"]] for r in rows])


def _yn(value: Any) -> str:
    return "是" if value else "否"


def _opt(value: Any) -> str:
    return "" if value is None else fmt(value)


def _detail_tables(d: Dict[str, List[Row]]) -> List[Row]:
    return [
        _detail("rd_project_ledger",
                ["项目编码", "项目名称", "开始日期", "结束日期", "技术目标", "立项审批状态", "资本化-费用化阶段"],
                d["projects"], lambda r: [
                    r["project_code"], r.get("project_name"), r["document_date"], r.get("end_date"),
                    r.get("tech_goal"), r.get("approval_status"),
                    c.RD_STAGE_LABELS.get(r.get("capitalize_stage"), r.get("capitalize_stage"))]),
        _detail("rd_timesheet_detail",
                ["日期", "员工工号", "员工姓名", "项目编码", "工时", "考勤工时", "审批人", "审批状态", "考勤差异"],
                d["timesheets"], lambda r: [
                    r["document_date"], r.get("employee_code"), r.get("employee_name"), r["project_code"],
                    fmt(r.get("quantity")), _opt(r.get("attendance_hours")),
                    "、".join(r.get("approvers") or []) or r.get("approver_name"),
                    r.get("approval_status"), _yn(r.get("attendance_diff_flag"))]),
        _detail("rd_material_disposition_ledger",
                ["ERP领料单号", "日期", "日期为推断", "项目编码", "物料", "金额", "处置方式", "是否闭环", "冲减金额"],
                d["materials"], lambda r: [
                    r.get("pick_order_no"), r["document_date"], _yn(r.get("date_inferred")),
                    r["project_code"], r.get("material_code"), money(r.get("amount")),
                    c.RD_DISPOSITION_LABELS.get(r.get("disposition_type")),
                    _yn(not r.get("disposition_open")), money(r.get("offset_amount"))]),
        _detail("rd_expense_voucher_ledger",
                ["期间", "凭证号", "日期", "项目编码", "费用科目", "科目名称", "金额", "非研发混用"],
                d["expenses"], lambda r: [
                    r.get("accounting_period"), r.get("voucher_no"), r["document_date"],
                    r.get("project_code"), r.get("account_code"), r.get("account_name"),
                    money(r.get("amount")), _yn(r.get("mixed_use_alert"))]),
        _detail("rd_compliance_redlights",
                ["红灯类型", "红灯编码", "业务日期", "单据类型", "单据号", "项目编码", "涉及金额", "说明"],
                d["alerts"], lambda r: [
                    r["alert_label"], r["alert_code"], r["document_date"],
                    c.DOCUMENT_LABELS.get(r["document_type"]), r["document_no"], r["project_code"],
                    r["amount_impact"], r["message"]]),
    ]


def _closure_rate(materials: List[Row]) -> str:
    total = _sum(materials, "amount")
    closed = _sum([r for r in materials if not r.get("disposition_open")], "amount")
    return f"{closed * 100 / total:.2f}" if total else ""


def _summary_table(d: Dict[str, List[Row]]) -> Row:
    materials, expenses = d["materials"], d["expenses"]
    rows: List[List[Any]] = [
        ["研发项目数", len(d["projects"]), "与报告期有交集或本期有发生额"],
        ["研发人员数", len({r.get("employee_code") for r in d["timesheets"]}), ""],
        ["研发工时合计", fmt(_sum(d["timesheets"], "quantity")), "小时"],
        ["研发领料金额合计", money(_sum(materials, "amount")), ""],
    ]
    for kind, label in c.RD_DISPOSITION_LABELS.items():
        subset = [r for r in materials if r.get("disposition_type") == kind]
        rows.append([f"处置金额-{label}", money(_sum(subset, "amount")), f"{len(subset)} 条"])
    rows += [
        ["领料处置闭环率(%)", _closure_rate(materials), "已闭环金额 / 领料金额"],
        ["冲减金额合计", money(_sum(materials, "offset_amount")), ""],
        ["研发费用净额", money(_sum(expenses, "amount")), "冲减与红字按负数计入"],
    ]
    by_account: Dict[str, List[Row]] = defaultdict(list)
    for r in expenses:
        by_account[r.get("account_code") or ""].append(r)
    for code, subset in sorted(by_account.items()):
        rows.append([f"费用科目-{code}", money(_sum(subset, "amount")), subset[0].get("account_name") or ""])
    counts = Counter(a["alert_code"] for a in d["alerts"])
    rows.append(["合规红灯合计", len(d["alerts"]), ""])
    rows += [[f"红灯-{label}", counts[code], code] for code, label in c.RD_ALERT_LABELS.items()]
    return _table("rd_compliance_summary", ["指标", "数值", "说明"], rows)


def attach_rdm_cycle(cycle: Row, adapters: SourceAdapters, start: date, end: date) -> Row:
    d = load_rdm(adapters, start, end)
    cycle["tables"] = [*cycle["tables"], _summary_table(d), *_detail_tables(d)]
    issues = len({(a["alert_code"], a["project_code"]) for a in d["alerts"]})
    cycle["issue_count"] += issues
    cycle["health_score"] = max(0, cycle["health_score"] - min(60, issues * 5))
    cycle["rdm_summary"] = {
        "project_count": len(d["projects"]),
        "total_hours": float(_sum(d["timesheets"], "quantity")),
        "material_amount": float(_sum(d["materials"], "amount")),
        "closure_rate": _closure_rate(d["materials"]) or None,
        "expense_amount": float(_sum(d["expenses"], "amount")),
        "alert_count": len(d["alerts"]),
        "alerts_by_type": [
            {"code": code, "label": c.RD_ALERT_LABELS.get(code, code), "count": n}
            for code, n in Counter(a["alert_code"] for a in d["alerts"]).most_common()
        ],
        "recent_alerts": [
            {k: a[k] for k in ("id", "alert_label", "document_date", "project_code", "message")}
            for a in d["alerts"][-5:][::-1]
        ],
    }
    return cycle
