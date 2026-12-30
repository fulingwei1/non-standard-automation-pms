# -*- coding: utf-8 -*-
"""跨项目成本异常与串项扫描引擎（4 类红灯）。"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Dict, List, Optional, Sequence

from app.services.ipo_workpaper_hub.adapters import (
    SourceAdapters,
    _as_date,
    _d,
    project_margin_rows,
)
from app.services.ipo_workpaper_hub.constants import (
    ANOMALY_CROSS_TRANSFER,
    ANOMALY_MARGIN_DEVIATION,
    ANOMALY_POST_ACCEPTANCE_COGS,
    ANOMALY_RD_PROD_MIX,
    ANOMALY_LABELS,
    ANOMALY_TO_CYCLE,
    MARGIN_DEVIATION_THRESHOLD_PCT,
    MATERIAL_TRANSFER_AMOUNT_THRESHOLD,
    NEAR_CLOSEOUT_WINDOW_DAYS,
    TIMESHEET_TRANSFER_HOURS_THRESHOLD,
)

ZERO = Decimal("0")


def _peer_key(row: Dict[str, Any]) -> str:
    ptype = (row.get("project_type") or "UNKNOWN").upper()
    industry = (row.get("industry") or "").upper()
    customer = str(row.get("customer_id") or row.get("customer_name") or "NA")
    if industry:
        return f"{ptype}|{industry}"
    return f"{ptype}|CUST:{customer}"


def scan_margin_peer_deviation(
    margin_rows: Sequence[Dict[str, Any]],
    *,
    threshold_pct: Decimal = MARGIN_DEVIATION_THRESHOLD_PCT,
) -> List[Dict[str, Any]]:
    """同类均值毛利率偏离超阈值标红。"""
    groups: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for row in margin_rows:
        if _d(row.get("revenue")) <= 0:
            continue
        groups[_peer_key(row)].append(row)

    findings: List[Dict[str, Any]] = []
    for key, peers in groups.items():
        if len(peers) < 2:
            continue
        mean = sum((_d(p.get("margin_pct")) for p in peers), ZERO) / Decimal(
            len(peers)
        )
        for p in peers:
            margin = _d(p.get("margin_pct"))
            deviation = margin - mean
            if abs(deviation) < threshold_pct:
                continue
            direction = "偏高" if deviation > 0 else "骤降"
            findings.append(
                {
                    "anomaly_type": ANOMALY_MARGIN_DEVIATION,
                    "cycle_key": ANOMALY_TO_CYCLE[ANOMALY_MARGIN_DEVIATION],
                    "severity": "RED",
                    "project_id": p.get("project_id"),
                    "related_project_id": None,
                    "title": f"{ANOMALY_LABELS[ANOMALY_MARGIN_DEVIATION]}（{direction}）",
                    "amount_impact": float(
                        abs(_d(p.get("revenue")) * deviation / Decimal("100"))
                    ),
                    "detail": {
                        "peer_key": key,
                        "peer_count": len(peers),
                        "project_margin_pct": float(margin),
                        "peer_mean_margin_pct": float(mean),
                        "deviation_pct": float(deviation),
                        "threshold_pct": float(threshold_pct),
                        "project_code": p.get("project_code"),
                        "project_name": p.get("project_name"),
                    },
                }
            )
    return findings


def scan_cross_project_transfers(
    *,
    projects: Sequence[Any],
    timesheets: Sequence[Dict[str, Any]],
    requisitions: Sequence[Dict[str, Any]],
    period_end: date,
    window_days: int = NEAR_CLOSEOUT_WINDOW_DAYS,
) -> List[Dict[str, Any]]:
    """临近结项/资产负债表日前夕，工时或大额物料跨项目集中转移。"""
    project_map = {p.id: p for p in projects}
    window_start = period_end - timedelta(days=window_days)

    # 人员在窗口内跨项目工时
    by_user: Dict[Any, Dict[int, Decimal]] = defaultdict(lambda: defaultdict(lambda: ZERO))
    for t in timesheets:
        wd = _as_date(t.get("work_date"))
        if not wd or wd < window_start or wd > period_end:
            continue
        pid = t.get("project_id")
        uid = t.get("user_id")
        if not pid or not uid:
            continue
        by_user[uid][pid] += _d(t.get("hours"))

    findings: List[Dict[str, Any]] = []
    noise_floor = Decimal("8")
    for uid, pid_hours in by_user.items():
        if len(pid_hours) < 2:
            continue
        ranked = sorted(pid_hours.items(), key=lambda x: x[1], reverse=True)
        primary_pid, primary_hours = ranked[0]
        for other_pid, hours in ranked[1:]:
            if hours < noise_floor:
                continue
            # 转入侧或合计工时达到阈值，才视为「集中转移」
            if (
                primary_hours < TIMESHEET_TRANSFER_HOURS_THRESHOLD
                and (primary_hours + hours) < TIMESHEET_TRANSFER_HOURS_THRESHOLD
            ):
                continue
            src = project_map.get(other_pid)
            dst = project_map.get(primary_pid)
            near_close = _is_near_closeout(src, period_end, window_days) or _is_near_closeout(
                dst, period_end, window_days
            )
            loss_like = _is_loss_like(src) or _is_loss_like(dst)
            if not near_close and not loss_like:
                continue
            findings.append(
                {
                    "anomaly_type": ANOMALY_CROSS_TRANSFER,
                    "cycle_key": ANOMALY_TO_CYCLE[ANOMALY_CROSS_TRANSFER],
                    "severity": "RED",
                    "project_id": other_pid,
                    "related_project_id": primary_pid,
                    "title": ANOMALY_LABELS[ANOMALY_CROSS_TRANSFER] + "（工时）",
                    "amount_impact": None,
                    "detail": {
                        "transfer_kind": "TIMESHEET",
                        "user_id": uid,
                        "from_project_id": other_pid,
                        "to_project_id": primary_pid,
                        "from_hours": float(hours),
                        "to_hours": float(primary_hours),
                        "window_start": window_start.isoformat(),
                        "window_end": period_end.isoformat(),
                        "near_closeout": near_close,
                    },
                }
            )

    # 大额领料：同一窗口内多项目大额领用
    by_project_mat: Dict[int, Decimal] = defaultdict(lambda: ZERO)
    for r in requisitions:
        rd = _as_date(r.get("requisition_date"))
        if not rd or rd < window_start or rd > period_end:
            continue
        pid = r.get("project_id")
        if not pid:
            continue
        by_project_mat[pid] += _d(r.get("total_amount"))

    hot = [
        (pid, amt)
        for pid, amt in by_project_mat.items()
        if amt >= MATERIAL_TRANSFER_AMOUNT_THRESHOLD
    ]
    if len(hot) >= 2:
        hot.sort(key=lambda x: x[1], reverse=True)
        for i, (pid_a, amt_a) in enumerate(hot):
            for pid_b, amt_b in hot[i + 1 :]:
                pa = project_map.get(pid_a)
                pb = project_map.get(pid_b)
                if not (
                    _is_near_closeout(pa, period_end, window_days)
                    or _is_near_closeout(pb, period_end, window_days)
                    or _is_loss_like(pa)
                    or _is_loss_like(pb)
                ):
                    continue
                findings.append(
                    {
                        "anomaly_type": ANOMALY_CROSS_TRANSFER,
                        "cycle_key": ANOMALY_TO_CYCLE[ANOMALY_CROSS_TRANSFER],
                        "severity": "RED",
                        "project_id": pid_a,
                        "related_project_id": pid_b,
                        "title": ANOMALY_LABELS[ANOMALY_CROSS_TRANSFER] + "（领料）",
                        "amount_impact": float(amt_a + amt_b),
                        "detail": {
                            "transfer_kind": "MATERIAL",
                            "project_a_id": pid_a,
                            "project_b_id": pid_b,
                            "amount_a": float(amt_a),
                            "amount_b": float(amt_b),
                            "window_start": window_start.isoformat(),
                            "window_end": period_end.isoformat(),
                        },
                    }
                )
    return findings


def _is_near_closeout(
    project: Optional[Any], period_end: date, window_days: int
) -> bool:
    if project is None:
        return False
    stage = (getattr(project, "stage", None) or "").upper()
    if stage in ("S8", "S9", "CLOSED"):
        return True
    planned = _as_date(getattr(project, "planned_end_date", None))
    if planned and abs((planned - period_end).days) <= window_days:
        return True
    return False


def _is_loss_like(project: Optional[Any]) -> bool:
    if project is None:
        return False
    health = (getattr(project, "health", None) or "").upper()
    return health in ("H3", "H2")


def scan_post_acceptance_cogs(
    *,
    costs: Sequence[Dict[str, Any]],
    final_dates: Dict[int, date],
    ecn_records: Sequence[Dict[str, Any]],
    after_sales: Sequence[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """终验后发生的物料/人工/差旅误入 COGS，未归入 AFTER_SALES_EXPENSE。"""
    findings: List[Dict[str, Any]] = []
    after_sales_keys = {
        (r.get("project_id"), round(_d(r.get("amount")), 2))
        for r in after_sales
        if (r.get("expense_category") or "").upper()
        in ("AFTER_SALES_EXPENSE", "WARRANTY_EXPENSE", "AFTER_SALES")
    }
    ecn_after = {
        r.get("project_id")
        for r in ecn_records
        if (r.get("cost_bucket") or "").upper()
        in ("AFTER_SALES_EXPENSE", "PERIOD_EXPENSE", "AFTER_SALES")
    }

    for c in costs:
        pid = c.get("project_id")
        if not pid or pid not in final_dates:
            continue
        cd = _as_date(c.get("cost_date"))
        if not cd or cd <= final_dates[pid]:
            continue
        basis = (c.get("cost_basis") or "ACTUAL").upper()
        if basis not in ("ACTUAL", "ACTUAL_COST", ""):
            continue
        ctype = (c.get("cost_type") or "").upper()
        # 已明确售后口径的跳过
        if "AFTER_SALES" in ctype or "WARRANTY" in ctype:
            continue
        amount = _d(c.get("amount"))
        if amount <= 0:
            continue
        key = (pid, round(amount, 2))
        if key in after_sales_keys or pid in ecn_after and "ECN" in (
            c.get("source_module") or ""
        ).upper():
            # ECN 已按售后归集的不再标红；金额已在售后台账的跳过
            if key in after_sales_keys:
                continue
        findings.append(
            {
                "anomaly_type": ANOMALY_POST_ACCEPTANCE_COGS,
                "cycle_key": ANOMALY_TO_CYCLE[ANOMALY_POST_ACCEPTANCE_COGS],
                "severity": "RED",
                "project_id": pid,
                "related_project_id": None,
                "title": ANOMALY_LABELS[ANOMALY_POST_ACCEPTANCE_COGS],
                "amount_impact": float(amount),
                "detail": {
                    "cost_id": c.get("id"),
                    "cost_type": c.get("cost_type"),
                    "cost_date": cd.isoformat(),
                    "final_acceptance_date": final_dates[pid].isoformat(),
                    "expected_accounting": "AFTER_SALES_EXPENSE",
                    "amount": float(amount),
                    "source_module": c.get("source_module"),
                },
            }
        )
    return findings


def scan_rd_production_boundary_mix(
    *,
    projects: Sequence[Any],
    timesheets: Sequence[Dict[str, Any]],
    requisitions: Sequence[Dict[str, Any]],
    rd_projects: Sequence[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """研发项目与客户交付项目之间领料/工时双重归集。"""
    findings: List[Dict[str, Any]] = []
    rd_ids = {r["id"] for r in rd_projects}
    delivery_ids = set()
    rd_like_delivery = set()
    for p in projects:
        cat = (getattr(p, "project_category", None) or "").upper()
        ptype = (getattr(p, "project_type", None) or "").upper()
        if cat in ("研发", "RD", "R&D", "RESEARCH") or ptype in ("RD", "R&D"):
            rd_like_delivery.add(p.id)
        else:
            delivery_ids.add(p.id)

    # 同一用户同一天既填交付项目又填研发项目
    by_user_day: Dict[tuple, Dict[str, set]] = defaultdict(
        lambda: {"delivery": set(), "rd": set()}
    )
    for t in timesheets:
        uid = t.get("user_id")
        wd = t.get("work_date")
        if not uid or not wd:
            continue
        key = (uid, wd)
        pid = t.get("project_id")
        rpid = t.get("rd_project_id")
        if rpid and rpid in rd_ids:
            by_user_day[key]["rd"].add(f"RD:{rpid}")
        if pid and pid in delivery_ids:
            by_user_day[key]["delivery"].add(pid)
        if pid and pid in rd_like_delivery:
            by_user_day[key]["rd"].add(f"P:{pid}")

    for (uid, wd), buckets in by_user_day.items():
        if buckets["delivery"] and buckets["rd"]:
            delivery_pid = next(iter(buckets["delivery"]))
            findings.append(
                {
                    "anomaly_type": ANOMALY_RD_PROD_MIX,
                    "cycle_key": ANOMALY_TO_CYCLE[ANOMALY_RD_PROD_MIX],
                    "severity": "RED",
                    "project_id": delivery_pid,
                    "related_project_id": None,
                    "title": ANOMALY_LABELS[ANOMALY_RD_PROD_MIX] + "（工时双重归集）",
                    "amount_impact": None,
                    "detail": {
                        "mix_kind": "TIMESHEET",
                        "user_id": uid,
                        "work_date": wd,
                        "delivery_projects": sorted(buckets["delivery"]),
                        "rd_refs": sorted(buckets["rd"]),
                    },
                }
            )

    # 领料：研发类项目与交付项目在同日大额交叉（提示边界混同）
    by_day_cat: Dict[str, Dict[str, List[Dict[str, Any]]]] = defaultdict(
        lambda: {"delivery": [], "rd": []}
    )
    for r in requisitions:
        pid = r.get("project_id")
        rd = r.get("requisition_date") or ""
        if not pid or not rd:
            continue
        if pid in delivery_ids:
            by_day_cat[rd]["delivery"].append(r)
        elif pid in rd_like_delivery:
            by_day_cat[rd]["rd"].append(r)

    for day, buckets in by_day_cat.items():
        if not buckets["delivery"] or not buckets["rd"]:
            continue
        d_amt = sum((_d(x.get("total_amount")) for x in buckets["delivery"]), ZERO)
        r_amt = sum((_d(x.get("total_amount")) for x in buckets["rd"]), ZERO)
        if d_amt + r_amt < MATERIAL_TRANSFER_AMOUNT_THRESHOLD:
            continue
        findings.append(
            {
                "anomaly_type": ANOMALY_RD_PROD_MIX,
                "cycle_key": ANOMALY_TO_CYCLE[ANOMALY_RD_PROD_MIX],
                "severity": "YELLOW",
                "project_id": buckets["delivery"][0].get("project_id"),
                "related_project_id": buckets["rd"][0].get("project_id"),
                "title": ANOMALY_LABELS[ANOMALY_RD_PROD_MIX] + "（领料同日交叉）",
                "amount_impact": float(d_amt + r_amt),
                "detail": {
                    "mix_kind": "MATERIAL",
                    "requisition_date": day,
                    "delivery_amount": float(d_amt),
                    "rd_amount": float(r_amt),
                },
            }
        )
    return findings


class CrossProjectCostAnomalyScanner:
    """编排 4 类跨项目成本异常扫描。"""

    def __init__(self, adapters: SourceAdapters):
        self.adapters = adapters

    def scan(
        self,
        *,
        period_start: date,
        period_end: date,
    ) -> Dict[str, Any]:
        projects = self.adapters.list_projects()
        costs = self.adapters.list_project_costs(
            period_start=period_start, period_end=period_end
        )
        # 成本扫描需要含终验后跨期的成本，另取全量成本做终验后校验
        all_costs = self.adapters.list_project_costs()
        timesheets = self.adapters.list_timesheets(period_start, period_end)
        requisitions = self.adapters.list_requisitions(period_start, period_end)
        final_dates = self.adapters.list_final_acceptance_dates()
        ecn_records = self.adapters.list_ecn_cost_records()
        after_sales = self.adapters.list_after_sales_costs()
        rd_projects = self.adapters.list_rd_projects()
        margins = project_margin_rows(projects, costs)

        findings: List[Dict[str, Any]] = []
        findings.extend(scan_margin_peer_deviation(margins))
        findings.extend(
            scan_cross_project_transfers(
                projects=projects,
                timesheets=timesheets,
                requisitions=requisitions,
                period_end=period_end,
            )
        )
        findings.extend(
            scan_post_acceptance_cogs(
                costs=all_costs,
                final_dates=final_dates,
                ecn_records=ecn_records,
                after_sales=after_sales,
            )
        )
        findings.extend(
            scan_rd_production_boundary_mix(
                projects=projects,
                timesheets=timesheets,
                requisitions=requisitions,
                rd_projects=rd_projects,
            )
        )
        findings.extend(
            self._feishu_rdm_alerts_as_findings(period_start=period_start, period_end=period_end)
        )

        by_type: Dict[str, int] = defaultdict(int)
        for f in findings:
            by_type[f["anomaly_type"]] += 1

        return {
            "period_start": period_start.isoformat(),
            "period_end": period_end.isoformat(),
            "redlight_count": len(findings),
            "by_type": dict(by_type),
            "findings": findings,
            "gaps": list(self.adapters.gaps),
            "margin_rows": margins,
        }

    def _feishu_rdm_alerts_as_findings(
        self, *, period_start: date, period_end: date
    ) -> List[Dict[str, Any]]:
        """将飞书 RDM 合规红灯映射为迎检异常发现。"""
        from app.services.ipo_workpaper_hub.constants import ANOMALY_TO_CYCLE

        alerts = self.adapters.list_feishu_rdm_alerts(
            period_start=period_start, period_end=period_end
        )
        findings: List[Dict[str, Any]] = []
        for a in alerts:
            code = a.get("alert_code") or "RD_COMPLIANCE"
            findings.append(
                {
                    "anomaly_type": code,
                    "cycle_key": ANOMALY_TO_CYCLE.get(code, "VOUCHER"),
                    "severity": a.get("severity") or "RED",
                    "project_id": None,
                    "related_project_id": None,
                    "title": a.get("message") or a.get("alert_label") or code,
                    "amount_impact": 0,
                    "detail": {
                        "source": "FEISHU_RDM",
                        "document_type": a.get("document_type"),
                        "document_no": a.get("document_no"),
                        "project_code": a.get("project_code"),
                        "alert_id": a.get("id"),
                    },
                }
            )
        return findings
