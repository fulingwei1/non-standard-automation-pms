# -*- coding: utf-8 -*-
"""四大循环纯表底稿组装。"""

from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Sequence

from app.services.ipo_workpaper_hub.adapters import SourceAdapters, _as_date, _d
from app.services.ipo_workpaper_hub.constants import CYCLES


def _table(name: str, headers: List[str], rows: List[List[Any]]) -> Dict[str, Any]:
    # 表头去斜杠，便于 Excel / CSV 复用
    clean_headers = [h.replace("/", "-").replace("\\", "-") for h in headers]
    return {
        "name": name.replace("/", "-"),
        "headers": clean_headers,
        "rows": rows,
        "row_count": len(rows),
    }


def build_revenue_cycle(
    adapters: SourceAdapters,
    *,
    period_start: date,
    period_end: date,
) -> Dict[str, Any]:
    contracts = adapters.list_contracts(period_start, period_end)
    deliveries = adapters.list_deliveries(period_start, period_end)
    acceptances = adapters.list_acceptances(period_start, period_end)
    payments = adapters.list_payment_plans()

    contract_table = _table(
        "contract_ledger",
        [
            "合同编号",
            "项目ID",
            "含税金额",
            "未税金额",
            "已回款",
            "签署日",
            "状态",
            "是否期内",
        ],
        [
            [
                c.get("contract_code"),
                c.get("project_id"),
                c.get("total_amount"),
                c.get("amount_without_tax"),
                c.get("received_amount"),
                c.get("signing_date"),
                c.get("status"),
                "Y" if c.get("in_period") else "N",
            ]
            for c in contracts
        ],
    )
    delivery_table = _table(
        "delivery_receipt_detail",
        ["发货单号", "项目ID", "合同ID", "发货日", "签收日", "状态"],
        [
            [
                d.get("delivery_no"),
                d.get("project_id"),
                d.get("contract_id"),
                d.get("delivery_date"),
                d.get("receive_date"),
                d.get("delivery_status"),
            ]
            for d in deliveries
        ],
    )
    acceptance_table = _table(
        "acceptance_detail",
        ["验收单号", "项目ID", "类型", "完成日", "正式完成", "客户签署日"],
        [
            [
                a.get("order_no"),
                a.get("project_id"),
                a.get("acceptance_type"),
                a.get("completed_at"),
                "Y" if a.get("is_officially_completed") else "N",
                a.get("customer_signed_at"),
            ]
            for a in acceptances
        ],
    )
    aging_table = _table(
        "collection_aging_detail",
        [
            "项目ID",
            "回款类型",
            "计划金额",
            "实收金额",
            "到期日",
            "逾期天数",
            "账龄桶",
            "状态",
        ],
        [
            [
                p.get("project_id"),
                p.get("payment_type"),
                p.get("planned_amount"),
                p.get("actual_amount"),
                p.get("due_date"),
                p.get("overdue_days"),
                p.get("aging_bucket"),
                p.get("status"),
            ]
            for p in payments
        ],
    )

    # 截止性：发货日在期末前后 5 天 & 验收跨期
    cutoff_rows: List[List[Any]] = []
    for d in deliveries:
        dd = _as_date(d.get("delivery_date"))
        if not dd:
            continue
        delta = abs((dd - period_end).days)
        if delta <= 5:
            cutoff_rows.append(
                [
                    "DELIVERY",
                    d.get("delivery_no"),
                    d.get("project_id"),
                    dd.isoformat(),
                    period_end.isoformat(),
                    delta,
                    "发货临近资产负债日",
                ]
            )
    for a in acceptances:
        completed = _as_date(a.get("completed_at"))
        if not completed:
            continue
        if completed > period_end and a.get("acceptance_type") in ("FINAL", "SAT"):
            cutoff_rows.append(
                [
                    "ACCEPTANCE",
                    a.get("order_no"),
                    a.get("project_id"),
                    completed.isoformat(),
                    period_end.isoformat(),
                    (completed - period_end).days,
                    "验收跨期截止性风险",
                ]
            )
    cutoff_table = _table(
        "cutoff_checklist",
        ["类型", "单号", "项目ID", "业务日", "资产负债日", "间隔天", "风险说明"],
        cutoff_rows,
    )

    tables = [contract_table, delivery_table, acceptance_table, aging_table, cutoff_table]
    return {
        "key": "REVENUE",
        "name": "收入循环",
        "dir": "01_revenue",
        "tables": tables,
        "health_score": _cycle_health(tables, cutoff_rows),
        "issue_count": len(cutoff_rows),
    }


def build_cost_cycle(
    adapters: SourceAdapters,
    *,
    period_start: date,
    period_end: date,
    anomaly_findings: Sequence[Dict[str, Any]],
    margin_rows: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    costs = adapters.list_project_costs(period_start, period_end)
    after_sales = adapters.list_after_sales_costs()
    final_dates = adapters.list_final_acceptance_dates()

    breakdown = _table(
        "project_cost_breakdown",
        ["项目ID", "成本类型", "成本基础", "金额", "成本日", "来源模块", "来源类型"],
        [
            [
                c.get("project_id"),
                c.get("cost_type"),
                c.get("cost_basis"),
                c.get("amount"),
                c.get("cost_date"),
                c.get("source_module"),
                c.get("source_type"),
            ]
            for c in costs
        ],
    )
    waterfall = _table(
        "margin_waterfall_summary",
        ["项目编码", "项目名称", "收入", "成本", "毛利率pct", "类型", "客户", "阶段"],
        [
            [
                m.get("project_code"),
                m.get("project_name"),
                m.get("revenue"),
                m.get("cost"),
                m.get("margin_pct"),
                m.get("project_type"),
                m.get("customer_name"),
                m.get("stage"),
            ]
            for m in margin_rows
        ],
    )
    redlights = _table(
        "cross_project_anomaly_redlights",
        [
            "异常类型",
            "严重度",
            "项目ID",
            "对端项目ID",
            "标题",
            "金额影响",
            "明细JSON摘要",
        ],
        [
            [
                f.get("anomaly_type"),
                f.get("severity"),
                f.get("project_id"),
                f.get("related_project_id"),
                f.get("title"),
                f.get("amount_impact"),
                str(f.get("detail") or {})[:500],
            ]
            for f in anomaly_findings
        ],
    )
    post_rows = []
    for a in after_sales:
        pid = a.get("project_id")
        final_d = final_dates.get(pid)
        post_rows.append(
            [
                a.get("id"),
                pid,
                a.get("expense_category"),
                a.get("amount"),
                a.get("cost_date"),
                final_d.isoformat() if final_d else "",
                "AFTER_SALES_EXPENSE",
            ]
        )
    # 同时列示终验后仍落在项目成本的费用（供勾稽）
    for c in adapters.list_project_costs():
        pid = c.get("project_id")
        if not pid or pid not in final_dates:
            continue
        cd = _as_date(c.get("cost_date"))
        if not cd or cd <= final_dates[pid]:
            continue
        post_rows.append(
            [
                c.get("id"),
                pid,
                c.get("cost_type"),
                c.get("amount"),
                c.get("cost_date"),
                final_dates[pid].isoformat(),
                "NEEDS_REVIEW_COGS",
            ]
        )
    after_table = _table(
        "post_acceptance_after_sales",
        ["记录ID", "项目ID", "费用口径", "金额", "发生日", "终验日", "会计处理"],
        post_rows,
    )
    tables = [breakdown, waterfall, redlights, after_table]
    return {
        "key": "COST",
        "name": "成本循环",
        "dir": "02_cost",
        "tables": tables,
        "health_score": max(0, 100 - len(anomaly_findings) * 5),
        "issue_count": len(anomaly_findings),
    }


def build_inventory_cycle(
    adapters: SourceAdapters,
    *,
    period_start: date,
    period_end: date,
    margin_rows: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    deliveries = adapters.list_deliveries(period_start, period_end)
    acceptances = adapters.list_acceptances(period_start, period_end)
    accepted_pids = {
        a.get("project_id")
        for a in acceptances
        if a.get("acceptance_type") in ("FINAL", "SAT")
        and a.get("is_officially_completed")
    }
    requisitions = adapters.list_requisitions(period_start, period_end)
    boms = adapters.list_bom_headers()
    bom_by_pid = {b.get("project_id"): b for b in boms if b.get("project_id")}

    wip_rows = []
    for m in margin_rows:
        stage = (m.get("stage") or "").upper()
        pid = m.get("project_id")
        if pid in accepted_pids or stage in ("S9", "CLOSED"):
            continue
        wip_rows.append(
            [
                m.get("project_code"),
                m.get("project_name"),
                m.get("stage"),
                m.get("cost"),
                m.get("revenue"),
                "WIP",
            ]
        )
    wip_table = _table(
        "wip_project_cost_balance",
        ["项目编码", "项目名称", "阶段", "在制成本", "合同收入", "存货分类"],
        wip_rows,
    )

    shipped = []
    for d in deliveries:
        pid = d.get("project_id")
        if pid in accepted_pids:
            continue
        shipped.append(
            [
                d.get("delivery_no"),
                pid,
                d.get("delivery_date"),
                d.get("receive_date"),
                d.get("delivery_status"),
                "发出商品",
            ]
        )
    shipped_table = _table(
        "shipped_goods_detail",
        ["发货单号", "项目ID", "发货日", "签收日", "状态", "存货分类"],
        shipped,
    )

    req_by_pid: Dict[int, float] = {}
    for r in requisitions:
        pid = r.get("project_id")
        if not pid:
            continue
        req_by_pid[pid] = req_by_pid.get(pid, 0.0) + float(_d(r.get("total_amount")))

    variance_rows = []
    for pid, issued in req_by_pid.items():
        bom = bom_by_pid.get(pid)
        bom_amt = float(_d(bom.get("total_amount") if bom else 0))
        variance_rows.append(
            [
                pid,
                bom.get("bom_no") if bom else "",
                bom_amt,
                issued,
                round(issued - bom_amt, 2),
            ]
        )
    variance_table = _table(
        "material_issue_bom_variance",
        ["项目ID", "BOM编号", "BOM金额", "领用金额", "差异金额"],
        variance_rows,
    )
    tables = [wip_table, shipped_table, variance_table]
    issue_count = sum(1 for r in variance_rows if abs(float(r[4] or 0)) > 0)
    return {
        "key": "INVENTORY",
        "name": "存货循环",
        "dir": "03_inventory",
        "tables": tables,
        "health_score": max(0, 100 - issue_count * 3),
        "issue_count": issue_count,
    }


def build_voucher_cycle(
    adapters: SourceAdapters,
    *,
    period_start: date,
    period_end: date,
    anomaly_findings: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    from app.services.erp_connector.constants import (
        DOC_RD_EXPENSE_VOUCHER,
        DOC_RD_MATERIAL_DISPOSITION,
        DOC_RD_PROJECT,
        DOC_RD_TIMESHEET,
    )

    vouchers = adapters.list_voucher_batches(period_start, period_end)
    timesheets = adapters.list_timesheets(period_start, period_end)
    rd_projects = adapters.list_rd_projects()
    rd_ids = {r["id"] for r in rd_projects}
    rdm_projects = adapters.list_feishu_rdm_records(
        DOC_RD_PROJECT, period_start=period_start, period_end=period_end
    )
    rdm_timesheets = adapters.list_feishu_rdm_records(
        DOC_RD_TIMESHEET, period_start=period_start, period_end=period_end
    )
    rdm_materials = adapters.list_feishu_rdm_records(
        DOC_RD_MATERIAL_DISPOSITION, period_start=period_start, period_end=period_end
    )
    rdm_expenses = adapters.list_feishu_rdm_records(
        DOC_RD_EXPENSE_VOUCHER, period_start=period_start, period_end=period_end
    )
    rdm_alerts = adapters.list_feishu_rdm_alerts(
        period_start=period_start, period_end=period_end
    )

    voucher_table = _table(
        "finance_voucher_summary",
        ["批次号", "状态", "生成日", "行数"],
        [
            [
                v.get("batch_no"),
                v.get("status"),
                v.get("created_at"),
                v.get("row_count"),
            ]
            for v in vouchers
        ],
    )

    # 研发工时一致性：有 rd_project_id 的工时 vs 交付项目工时
    rd_hours = 0.0
    delivery_hours = 0.0
    dual = 0
    by_user_day: Dict[tuple, set] = {}
    for t in timesheets:
        hours = float(_d(t.get("hours")))
        if t.get("rd_project_id") and t.get("rd_project_id") in rd_ids:
            rd_hours += hours
        if t.get("project_id"):
            delivery_hours += hours
        key = (t.get("user_id"), t.get("work_date"))
        bucket = by_user_day.setdefault(key, set())
        if t.get("rd_project_id"):
            bucket.add("RD")
        if t.get("project_id"):
            bucket.add("DELIVERY")
    for flags in by_user_day.values():
        if "RD" in flags and "DELIVERY" in flags:
            dual += 1
    rdm_hours = sum(float(_d(r.get("quantity") or r.get("amount"))) for r in rdm_timesheets)

    consistency_rows = [
        ["研发工时合计", rd_hours, ""],
        ["飞书RDM工时合计", rdm_hours, "FEISHU_RDM 清洗台账"],
        ["交付项目工时合计", delivery_hours, ""],
        ["同日研发+交付双重填报人次日", dual, "应复核考勤一致性"],
        ["研发项目数", len(rd_projects), ""],
        ["飞书RDM立项数", len(rdm_projects), ""],
        [
            "边界混同红灯数",
            sum(
                1
                for f in anomaly_findings
                if f.get("anomaly_type") == "RD_PRODUCTION_BOUNDARY_MIX"
            ),
            "",
        ],
        ["飞书RDM合规红灯数", len(rdm_alerts), ""],
    ]
    consistency_table = _table(
        "rd_expense_timesheet_consistency",
        ["指标", "数值", "备注"],
        consistency_rows,
    )
    project_table = _table(
        "rd_project_ledger",
        ["单据号", "项目编码", "项目名称", "开始日", "结束日", "审批状态", "资本化费用化", "技术目标"],
        [
            [
                r.get("document_no"),
                r.get("project_code"),
                r.get("project_name"),
                r.get("start_date"),
                r.get("end_date"),
                r.get("approval_status"),
                r.get("capitalize_stage"),
                r.get("tech_goal") or r.get("summary"),
            ]
            for r in rdm_projects
        ],
    )
    timesheet_table = _table(
        "rd_timesheet_detail",
        ["单据号", "日期", "员工", "项目编码", "工时", "考勤工时", "审批人", "审批状态", "考勤差异"],
        [
            [
                r.get("document_no"),
                r.get("document_date"),
                r.get("employee_code"),
                r.get("project_code"),
                r.get("quantity") if r.get("quantity") is not None else r.get("amount"),
                r.get("attendance_hours"),
                r.get("approver_code"),
                r.get("approval_status"),
                "Y" if r.get("attendance_diff_flag") else "N",
            ]
            for r in rdm_timesheets
        ],
    )
    material_table = _table(
        "rd_material_disposition_ledger",
        ["单据号", "领料单号", "项目编码", "物料", "金额", "处置方式", "冲减金额", "日期"],
        [
            [
                r.get("document_no"),
                r.get("pick_order_no"),
                r.get("project_code"),
                r.get("material_code"),
                r.get("amount"),
                r.get("disposition_type"),
                r.get("offset_amount"),
                r.get("document_date"),
            ]
            for r in rdm_materials
        ],
    )
    expense_table = _table(
        "rd_expense_voucher_ledger",
        ["凭证号", "期间", "项目编码", "科目", "科目名称", "金额", "混用告警", "日期"],
        [
            [
                r.get("document_no"),
                r.get("accounting_period"),
                r.get("project_code"),
                r.get("account_code"),
                r.get("account_name"),
                r.get("amount"),
                "Y" if r.get("mixed_use_alert") else "N",
                r.get("document_date"),
            ]
            for r in rdm_expenses
        ],
    )
    alert_table = _table(
        "rd_compliance_redlights",
        ["告警编码", "告警名称", "严重度", "单据类型", "单据号", "项目编码", "说明"],
        [
            [
                a.get("alert_code"),
                a.get("alert_label"),
                a.get("severity"),
                a.get("document_type"),
                a.get("document_no"),
                a.get("project_code"),
                a.get("message"),
            ]
            for a in rdm_alerts
        ],
    )
    tables = [
        voucher_table,
        consistency_table,
        project_table,
        timesheet_table,
        material_table,
        expense_table,
        alert_table,
    ]
    issue_count = dual + len(rdm_alerts)
    return {
        "key": "VOUCHER",
        "name": "凭证与研发循环",
        "dir": "04_voucher_rd",
        "tables": tables,
        "health_score": max(0, 100 - dual * 5 - len(rdm_alerts) * 3),
        "issue_count": issue_count,
    }


def build_all_cycles(
    adapters: SourceAdapters,
    *,
    period_start: date,
    period_end: date,
    anomaly_result: Dict[str, Any],
) -> List[Dict[str, Any]]:
    findings = anomaly_result.get("findings") or []
    margins = anomaly_result.get("margin_rows") or []
    return [
        build_revenue_cycle(adapters, period_start=period_start, period_end=period_end),
        build_cost_cycle(
            adapters,
            period_start=period_start,
            period_end=period_end,
            anomaly_findings=findings,
            margin_rows=margins,
        ),
        build_inventory_cycle(
            adapters,
            period_start=period_start,
            period_end=period_end,
            margin_rows=margins,
        ),
        build_voucher_cycle(
            adapters,
            period_start=period_start,
            period_end=period_end,
            anomaly_findings=findings,
        ),
    ]


def _cycle_health(tables: Sequence[Dict[str, Any]], issue_rows: Sequence) -> int:
    base = 100
    if not any(t.get("row_count") for t in tables):
        base -= 20
    base -= min(40, len(issue_rows) * 4)
    return max(0, base)


def cycle_catalog() -> List[Dict[str, Any]]:
    return [
        {
            "key": c["key"],
            "name": c["name"],
            "dir": c["dir"],
            "tables": list(c["tables"]),
        }
        for c in CYCLES
    ]
