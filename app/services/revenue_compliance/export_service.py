# -*- coding: utf-8 -*-
"""IPO 收入穿行底稿包导出（JSON / CSV / Markdown）。"""

from __future__ import annotations

import csv
import io
import json
from datetime import date
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.revenue_compliance import (
    PreContractStockingRecord,
    RevenueRecognitionRecord,
)
from app.models.user import User
from app.services.revenue_compliance.constants import RECORD_CONFIRMED
from app.services.revenue_compliance.helpers import require_tenant_id
from app.services.revenue_compliance.rule_engine import RevenueRuleEngine
from app.services.revenue_compliance.walkthrough_service import WalkthroughService


class RevenueComplianceExportService:
    """一键导出 IPO 收入确认汇总 + 六单穿行 + 先备货台账 + 截止性红灯。"""

    def __init__(self, db: Session):
        self.db = db

    def build_pack(
        self,
        user: User,
        *,
        project_id: Optional[int] = None,
        period_start: Optional[date] = None,
        period_end: Optional[date] = None,
        as_of: Optional[date] = None,
    ) -> Dict[str, Any]:
        tid = require_tenant_id(user)
        as_of = as_of or date.today()

        recog_q = self.db.query(RevenueRecognitionRecord).filter(
            RevenueRecognitionRecord.tenant_id == tid,
            RevenueRecognitionRecord.status == RECORD_CONFIRMED,
        )
        if project_id:
            recog_q = recog_q.filter(
                RevenueRecognitionRecord.project_id == project_id
            )
        if period_start:
            recog_q = recog_q.filter(
                RevenueRecognitionRecord.recognized_date >= period_start
            )
        if period_end:
            recog_q = recog_q.filter(
                RevenueRecognitionRecord.recognized_date <= period_end
            )
        recog_rows = recog_q.order_by(RevenueRecognitionRecord.recognized_date).all()

        revenue_summary = [
            {
                "record_no": r.record_no,
                "contract_id": r.contract_id,
                "project_id": r.project_id,
                "mode": r.recognition_mode,
                "recognized_date": r.recognized_date.isoformat(),
                "amount_net": str(r.recognized_amount),
                "amount_tax": str(r.recognized_amount_tax),
                "amount_gross": str(r.recognized_amount_gross),
                "cutoff_risk_flag": r.cutoff_risk_flag,
                "voucher_batch_no": r.voucher_batch_no,
            }
            for r in recog_rows
        ]

        walkthroughs = WalkthroughService(self.db).list_walkthroughs(
            user, project_id=project_id, as_of=as_of, limit=100
        )

        stocking_q = self.db.query(PreContractStockingRecord).filter(
            PreContractStockingRecord.tenant_id == tid
        )
        if project_id:
            stocking_q = stocking_q.filter(
                PreContractStockingRecord.project_id == project_id
            )
        stocking_rows = stocking_q.order_by(PreContractStockingRecord.id.desc()).all()
        stocking_ledger = [
            {
                "stocking_no": s.stocking_no,
                "project_id": s.project_id,
                "opportunity_id": s.opportunity_id,
                "contract_id": s.contract_id,
                "trigger_type": s.trigger_type,
                "trigger_ref": s.trigger_ref,
                "first_action_date": s.first_action_date.isoformat(),
                "estimated_amount": str(s.estimated_amount),
                "expected_contract_date": s.expected_contract_date.isoformat(),
                "actual_contract_date": (
                    s.actual_contract_date.isoformat()
                    if s.actual_contract_date
                    else None
                ),
                "days_to_contract": s.days_to_contract,
                "status": s.status,
                "is_overdue": s.is_overdue,
                "revenue_blocked": s.revenue_blocked,
                "special_reason": s.special_reason,
            }
            for s in stocking_rows
        ]

        cutoff_flags = RevenueRuleEngine(self.db).scan_cutoff_risks(
            tid, as_of=as_of, project_id=project_id
        )
        # 合并穿行红灯中的截止性
        for wt in walkthroughs:
            for f in wt.get("red_flags") or []:
                if f.get("flag") in ("CUTOFF_RISK", "TIMELINE_ANOMALY"):
                    cutoff_flags.append(
                        {
                            **f,
                            "contract_id": wt.get("contract_id"),
                            "contract_code": wt.get("contract_code"),
                        }
                    )

        return {
            "meta": {
                "tenant_id": tid,
                "as_of": as_of.isoformat(),
                "period_start": period_start.isoformat() if period_start else None,
                "period_end": period_end.isoformat() if period_end else None,
                "project_id": project_id,
                "pack_title": "IPO 收入确认穿行底稿包",
            },
            "revenue_summary": revenue_summary,
            "walkthroughs": walkthroughs,
            "pre_contract_stocking_ledger": stocking_ledger,
            "cutoff_red_flags": cutoff_flags,
        }

    def export(
        self,
        user: User,
        fmt: str = "json",
        **kwargs,
    ) -> tuple[str, str, str]:
        """返回 (content, media_type, filename)。"""
        pack = self.build_pack(user, **kwargs)
        fmt = (fmt or "json").lower()
        as_of = pack["meta"]["as_of"]
        if fmt == "csv":
            return (
                self._to_csv(pack),
                "text/csv; charset=utf-8",
                f"ipo_revenue_walkthrough_{as_of}.csv",
            )
        if fmt == "markdown" or fmt == "md":
            return (
                self._to_markdown(pack),
                "text/markdown; charset=utf-8",
                f"ipo_revenue_walkthrough_{as_of}.md",
            )
        content = json.dumps(pack, ensure_ascii=False, indent=2, default=str)
        return (
            content,
            "application/json; charset=utf-8",
            f"ipo_revenue_walkthrough_{as_of}.json",
        )

    def _to_csv(self, pack: Dict[str, Any]) -> str:
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["# IPO收入确认汇总表"])
        writer.writerow(
            [
                "record_no",
                "contract_id",
                "project_id",
                "mode",
                "recognized_date",
                "amount_gross",
                "cutoff_risk_flag",
            ]
        )
        for r in pack["revenue_summary"]:
            writer.writerow(
                [
                    r["record_no"],
                    r["contract_id"],
                    r["project_id"],
                    r["mode"],
                    r["recognized_date"],
                    r["amount_gross"],
                    r["cutoff_risk_flag"],
                ]
            )
        writer.writerow([])
        writer.writerow(["# 六单穿行测试底稿"])
        writer.writerow(
            [
                "contract_code",
                "project_id",
                "completeness_ratio",
                "red_flag_count",
                "red_flags",
            ]
        )
        for w in pack["walkthroughs"]:
            writer.writerow(
                [
                    w.get("contract_code"),
                    w.get("project_id"),
                    w.get("completeness_ratio"),
                    w.get("red_flag_count"),
                    "; ".join(
                        f.get("message", "") for f in (w.get("red_flags") or [])
                    ),
                ]
            )
        writer.writerow([])
        writer.writerow(["# 先备货后签合同专项台账"])
        writer.writerow(
            [
                "stocking_no",
                "project_id",
                "status",
                "is_overdue",
                "first_action_date",
                "expected_contract_date",
                "actual_contract_date",
                "days_to_contract",
            ]
        )
        for s in pack["pre_contract_stocking_ledger"]:
            writer.writerow(
                [
                    s["stocking_no"],
                    s["project_id"],
                    s["status"],
                    s["is_overdue"],
                    s["first_action_date"],
                    s["expected_contract_date"],
                    s["actual_contract_date"],
                    s["days_to_contract"],
                ]
            )
        writer.writerow([])
        writer.writerow(["# 截止性红灯清单"])
        writer.writerow(["flag", "message", "ref_no", "contract_code"])
        for f in pack["cutoff_red_flags"]:
            writer.writerow(
                [
                    f.get("flag"),
                    f.get("message"),
                    f.get("ref_no"),
                    f.get("contract_code"),
                ]
            )
        return buf.getvalue()

    def _to_markdown(self, pack: Dict[str, Any]) -> str:
        meta = pack["meta"]
        lines: List[str] = [
            f"# {meta['pack_title']}",
            "",
            f"- 基准日: {meta['as_of']}",
            f"- 期间: {meta.get('period_start') or '-'} ~ {meta.get('period_end') or '-'}",
            f"- 项目过滤: {meta.get('project_id') or '全部'}",
            "",
            "## 一、IPO 收入确认汇总表",
            "",
            "| 单号 | 合同 | 模式 | 确认日 | 含税金额 | 截止性 |",
            "|---|---|---|---|---|---|",
        ]
        for r in pack["revenue_summary"]:
            lines.append(
                f"| {r['record_no']} | {r['contract_id']} | {r['mode']} | "
                f"{r['recognized_date']} | {r['amount_gross']} | "
                f"{r['cutoff_risk_flag'] or '-'} |"
            )
        lines.extend(["", "## 二、六单穿行测试底稿", ""])
        for w in pack["walkthroughs"]:
            lines.append(
                f"### 合同 {w.get('contract_code')}（完整率 "
                f"{w.get('completeness_ratio')}，红灯 {w.get('red_flag_count')}）"
            )
            lines.append("")
            lines.append("| 单据 | 是否具备 | 单号 | 日期 |")
            lines.append("|---|---|---|---|")
            for d in w.get("documents") or []:
                lines.append(
                    f"| {d['label']} | {'是' if d['present'] else '**否**'} | "
                    f"{d.get('ref_no') or '-'} | {d.get('date') or '-'} |"
                )
            if w.get("red_flags"):
                lines.append("")
                lines.append("红灯：")
                for f in w["red_flags"]:
                    lines.append(f"- [{f.get('flag')}] {f.get('message')}")
            lines.append("")

        lines.extend(
            [
                "## 三、先备货后签合同专项台账",
                "",
                "| 特批单号 | 项目 | 状态 | 逾期 | 首次动作日 | 预计补签日 | 实际补签日 | 间隔天 |",
                "|---|---|---|---|---|---|---|---|",
            ]
        )
        for s in pack["pre_contract_stocking_ledger"]:
            lines.append(
                f"| {s['stocking_no']} | {s['project_id']} | {s['status']} | "
                f"{'是' if s['is_overdue'] else '否'} | {s['first_action_date']} | "
                f"{s['expected_contract_date']} | {s['actual_contract_date'] or '-'} | "
                f"{s['days_to_contract'] if s['days_to_contract'] is not None else '-'} |"
            )

        lines.extend(
            [
                "",
                "## 四、截止性红灯清单",
                "",
            ]
        )
        if not pack["cutoff_red_flags"]:
            lines.append("无红灯记录。")
        else:
            for f in pack["cutoff_red_flags"]:
                lines.append(
                    f"- [{f.get('flag')}] {f.get('message')} "
                    f"(ref={f.get('ref_no') or f.get('contract_code') or '-'})"
                )
        lines.append("")
        return "\n".join(lines)
