# -*- coding: utf-8 -*-
"""项目毛利动态预警与成本红线看板服务（只读聚合 + 阈值/处置配置）。"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.auth import check_permission
from app.models.margin_cost_redline import (
    MarginCostRedlineDisposition,
    MarginCostRedlineThreshold,
)
from app.models.project import Project
from app.models.user import User
from app.services.cost.controls import require_project, safe_cost_fields, visible
from app.services.margin_cost_redline.aggregation import (
    aggregate_projects,
    breakdown_to_float,
    detect_overrun_sources,
    list_active_projects,
)
from app.services.margin_cost_redline.alerts import (
    build_root_causes,
    build_suggested_actions,
    evaluate_risk_level,
    score_for_sort,
    thresholds_as_dict,
)
from app.services.margin_cost_redline.defaults import (
    DEFAULT_THRESHOLDS,
    VALID_DISPOSITIONS,
)
from app.services.payroll_cost.rules import money

COST_VIEW_PERMISSIONS = (
    "cost:read",
    "cost:accounting:read",
    "finance:report:read",
)


class MarginCostRedlineService:
    """看板聚合与阈值 / 处置管理。"""

    def __init__(self, db: Session, user: User):
        self.db = db
        self.user = user
        if not user.tenant_id:
            raise HTTPException(403, "请选择有效公司")

    # ------------------------------------------------------------------
    # 权限
    # ------------------------------------------------------------------
    def can_view_amounts(self) -> bool:
        return any(
            check_permission(self.user, code, self.db) for code in COST_VIEW_PERMISSIONS
        )

    def require_amount_access(self) -> None:
        if not self.can_view_amounts():
            raise HTTPException(403, "需要成本或财务报告查看权限，敏感金额不可见")

    # ------------------------------------------------------------------
    # 阈值
    # ------------------------------------------------------------------
    def get_threshold(self, project_id: Optional[int] = None) -> Dict[str, Any]:
        row = None
        if project_id is not None:
            row = (
                self.db.query(MarginCostRedlineThreshold)
                .filter(
                    MarginCostRedlineThreshold.tenant_id == self.user.tenant_id,
                    MarginCostRedlineThreshold.project_id == project_id,
                    MarginCostRedlineThreshold.is_active.is_(True),
                )
                .first()
            )
        if row is None:
            row = (
                self.db.query(MarginCostRedlineThreshold)
                .filter(
                    MarginCostRedlineThreshold.tenant_id == self.user.tenant_id,
                    MarginCostRedlineThreshold.project_id.is_(None),
                    MarginCostRedlineThreshold.is_active.is_(True),
                )
                .first()
            )
        return thresholds_as_dict(row)

    def upsert_threshold(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        self.require_amount_access()
        project_id = payload.get("project_id")
        if project_id is not None:
            require_project(self.db, self.user, project_id)

        query = self.db.query(MarginCostRedlineThreshold).filter(
            MarginCostRedlineThreshold.tenant_id == self.user.tenant_id
        )
        if project_id is not None:
            query = query.filter(MarginCostRedlineThreshold.project_id == project_id)
        else:
            query = query.filter(MarginCostRedlineThreshold.project_id.is_(None))
        row = query.first()
        if row is None:
            row = MarginCostRedlineThreshold(
                tenant_id=self.user.tenant_id,
                project_id=project_id,
                **{k: DEFAULT_THRESHOLDS[k] for k in DEFAULT_THRESHOLDS},
            )
            self.db.add(row)

        for key in DEFAULT_THRESHOLDS:
            if key in payload and payload[key] is not None:
                setattr(row, key, Decimal(str(payload[key])))
        if "remark" in payload:
            row.remark = payload.get("remark")
        if "is_active" in payload and payload["is_active"] is not None:
            row.is_active = bool(payload["is_active"])
        row.updated_by = self.user.id
        self.db.commit()
        self.db.refresh(row)
        return thresholds_as_dict(row)

    # ------------------------------------------------------------------
    # 看板
    # ------------------------------------------------------------------
    def get_dashboard(
        self,
        *,
        risk_level: Optional[str] = None,
        pm_id: Optional[int] = None,
        department_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        amounts_visible = self.can_view_amounts()
        scoped = visible(self.db, self.user)
        scoped_ids = {p.id for p in scoped.with_entities(Project.id).all()}
        projects = list_active_projects(self.db, self.user.tenant_id, scoped_ids)
        if pm_id is not None:
            projects = [p for p in projects if p.pm_id == pm_id]
        if department_id is not None:
            projects = [p for p in projects if p.dept_id == department_id]

        threshold = self.get_threshold()
        aggregated = aggregate_projects(self.db, projects)
        dispositions = self._latest_dispositions([p.id for p in projects])

        rows: List[Dict[str, Any]] = []
        for p in projects:
            data = aggregated.get(p.id)
            if not data:
                continue
            row = self._build_row(p, data, threshold, dispositions.get(p.id), amounts_visible)
            if risk_level and row["risk_level"] != risk_level.upper():
                continue
            rows.append(row)

        rows.sort(
            key=lambda r: score_for_sort(r["risk_level"], r.get("forecast_margin_rate"))
        )

        summary = self._build_summary(rows, amounts_visible)
        return {
            "summary": summary,
            "projects": rows,
            "threshold": threshold,
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }

    def get_project_drilldown(self, project_id: int) -> Dict[str, Any]:
        project = require_project(self.db, self.user, project_id)
        amounts_visible = self.can_view_amounts()
        if not amounts_visible:
            raise HTTPException(403, "需要成本或财务报告查看权限，敏感金额不可见")

        threshold = self.get_threshold(project_id)
        aggregated = aggregate_projects(self.db, [project])
        data = aggregated.get(project_id)
        if not data:
            raise HTTPException(404, "项目无可用聚合数据")

        dispositions = self._latest_dispositions([project_id])
        overrun = detect_overrun_sources(
            data["budget_breakdown"], data["actual_breakdown"]
        )
        row = self._build_row(
            project, data, threshold, dispositions.get(project_id), True, overrun
        )
        return {
            "project": row,
            "budget_breakdown": breakdown_to_float(data["budget_breakdown"]),
            "actual_breakdown": breakdown_to_float(data["actual_breakdown"]),
            "forecast_breakdown": breakdown_to_float(data["forecast_breakdown"]),
            "overrun_sources": overrun,
            "threshold": threshold,
            # 演示 safe_cost_fields 口径：人工来源标识对前端脱敏
            "labor_source_policy": safe_cost_fields(
                type("C", (), {"source_type": "LABOR_COST"})()
            ),
        }

    def update_disposition(
        self, project_id: int, status: str, management_note: Optional[str]
    ) -> Dict[str, Any]:
        self.require_amount_access()
        project = require_project(self.db, self.user, project_id)
        status = (status or "").upper()
        if status not in VALID_DISPOSITIONS:
            raise HTTPException(422, "处置状态无效")

        threshold = self.get_threshold(project_id)
        aggregated = aggregate_projects(self.db, [project])
        data = aggregated[project_id]
        overrun = detect_overrun_sources(
            data["budget_breakdown"], data["actual_breakdown"]
        )
        risk = evaluate_risk_level(
            budget_burn_pct=data["budget_burn_pct"],
            progress_pct=data["progress_pct"],
            current_margin_rate=data["current_margin_rate"],
            forecast_margin_rate=data["forecast_margin_rate"],
            thresholds=threshold,
        )
        causes = build_root_causes(
            risk_level=risk,
            budget_burn_pct=data["budget_burn_pct"],
            progress_pct=data["progress_pct"],
            current_margin_rate=data["current_margin_rate"],
            forecast_margin_rate=data["forecast_margin_rate"],
            overrun_sources=overrun,
            thresholds=threshold,
        )
        actions = build_suggested_actions(risk, overrun)

        record = MarginCostRedlineDisposition(
            tenant_id=self.user.tenant_id,
            project_id=project_id,
            risk_level=risk,
            status=status,
            root_causes=json.dumps(causes, ensure_ascii=False),
            suggested_actions=json.dumps(actions, ensure_ascii=False),
            management_note=management_note,
            handled_by=self.user.id,
            handled_at=datetime.now(timezone.utc),
        )
        self.db.add(record)
        self.db.commit()
        self.db.refresh(record)
        return {
            "id": record.id,
            "project_id": project_id,
            "risk_level": risk,
            "status": status,
            "root_causes": causes,
            "suggested_actions": actions,
            "management_note": management_note,
            "handled_at": record.handled_at.isoformat() if record.handled_at else None,
        }

    def export_weekly_csv_rows(
        self,
        *,
        risk_level: Optional[str] = None,
        pm_id: Optional[int] = None,
        department_id: Optional[int] = None,
    ) -> List[List[str]]:
        self.require_amount_access()
        board = self.get_dashboard(
            risk_level=risk_level, pm_id=pm_id, department_id=department_id
        )
        header = [
            "项目编码",
            "项目名称",
            "阶段",
            "进度%",
            "项目经理",
            "部门",
            "合同额(未税)",
            "预算成本",
            "已发生成本",
            "预计完工成本EAC",
            "预算消耗率%",
            "当前毛利率%",
            "预计毛利率%",
            "风险等级",
            "风险原因",
            "建议动作",
            "处置状态",
        ]
        rows = [header]
        for p in board["projects"]:
            rows.append(
                [
                    p.get("project_code") or "",
                    p.get("project_name") or "",
                    p.get("stage") or "",
                    _csv_num(p.get("progress_pct")),
                    p.get("pm_name") or "",
                    p.get("department_name") or "",
                    _csv_num(p.get("contract_amount_ex_tax")),
                    _csv_num(p.get("budget_cost")),
                    _csv_num(p.get("actual_cost")),
                    _csv_num(p.get("eac_cost")),
                    _csv_num(p.get("budget_burn_pct")),
                    _csv_num(p.get("current_margin_rate")),
                    _csv_num(p.get("forecast_margin_rate")),
                    p.get("risk_level") or "",
                    "；".join(p.get("root_causes") or []),
                    "；".join(p.get("suggested_actions") or []),
                    p.get("disposition_status") or "",
                ]
            )
        return rows

    # ------------------------------------------------------------------
    # 内部
    # ------------------------------------------------------------------
    def _latest_dispositions(
        self, project_ids: List[int]
    ) -> Dict[int, MarginCostRedlineDisposition]:
        if not project_ids:
            return {}
        rows = (
            self.db.query(MarginCostRedlineDisposition)
            .filter(
                MarginCostRedlineDisposition.tenant_id == self.user.tenant_id,
                MarginCostRedlineDisposition.project_id.in_(project_ids),
            )
            .order_by(
                MarginCostRedlineDisposition.project_id,
                MarginCostRedlineDisposition.id.desc(),
            )
            .all()
        )
        latest: Dict[int, MarginCostRedlineDisposition] = {}
        for row in rows:
            if row.project_id not in latest:
                latest[row.project_id] = row
        return latest

    def _build_row(
        self,
        project: Project,
        data: Dict[str, Any],
        threshold: Dict[str, Any],
        disposition: Optional[MarginCostRedlineDisposition],
        amounts_visible: bool,
        overrun: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        overrun = overrun or detect_overrun_sources(
            data["budget_breakdown"], data["actual_breakdown"]
        )
        risk = evaluate_risk_level(
            budget_burn_pct=data["budget_burn_pct"],
            progress_pct=data["progress_pct"],
            current_margin_rate=data["current_margin_rate"],
            forecast_margin_rate=data["forecast_margin_rate"],
            thresholds=threshold,
        )
        causes = build_root_causes(
            risk_level=risk,
            budget_burn_pct=data["budget_burn_pct"],
            progress_pct=data["progress_pct"],
            current_margin_rate=data["current_margin_rate"],
            forecast_margin_rate=data["forecast_margin_rate"],
            overrun_sources=overrun,
            thresholds=threshold,
        )
        actions = build_suggested_actions(risk, overrun)

        pm_name = None
        if project.manager is not None:
            pm_name = project.manager.real_name or project.manager.username
        dept_name = None
        if project.department is not None:
            dept_name = project.department.dept_name

        row = {
            "project_id": project.id,
            "project_code": project.project_code,
            "project_name": project.project_name,
            "stage": project.stage,
            "progress_pct": data["progress_pct"],
            "pm_id": project.pm_id,
            "pm_name": pm_name,
            "department_id": project.dept_id,
            "department_name": dept_name,
            "risk_level": risk,
            "root_causes": causes,
            "suggested_actions": actions,
            "disposition_status": disposition.status if disposition else None,
            "amounts_visible": amounts_visible,
        }
        if amounts_visible:
            row.update(
                {
                    "contract_amount_ex_tax": float(data["contract_amount_ex_tax"]),
                    "budget_cost": float(data["budget_cost"]),
                    "actual_cost": float(data["actual_cost"]),
                    "eac_cost": float(data["eac_cost"]),
                    "budget_burn_pct": data["budget_burn_pct"],
                    "current_margin_rate": data["current_margin_rate"],
                    "forecast_margin_rate": data["forecast_margin_rate"],
                }
            )
        else:
            # 无成本权限：仅暴露风险灯与非金额元数据，不泄露金额
            row.update(
                {
                    "contract_amount_ex_tax": None,
                    "budget_cost": None,
                    "actual_cost": None,
                    "eac_cost": None,
                    "budget_burn_pct": None,
                    "current_margin_rate": None,
                    "forecast_margin_rate": None,
                    "root_causes": ["金额明细需成本/财务权限"],
                    "suggested_actions": [],
                }
            )
        return row

    def _build_summary(
        self, rows: List[Dict[str, Any]], amounts_visible: bool
    ) -> Dict[str, Any]:
        green = yellow = red = 0
        high_risk_amount = Decimal("0")
        forecast_rates: List[float] = []
        for row in rows:
            level = row["risk_level"]
            if level == "GREEN":
                green += 1
            elif level == "YELLOW":
                yellow += 1
            else:
                red += 1
            if amounts_visible and level in ("YELLOW", "RED"):
                high_risk_amount += Decimal(str(row.get("contract_amount_ex_tax") or 0))
            if amounts_visible and row.get("forecast_margin_rate") is not None:
                forecast_rates.append(float(row["forecast_margin_rate"]))

        avg = (
            round(sum(forecast_rates) / len(forecast_rates), 2) if forecast_rates else 0.0
        )
        return {
            "green_count": green,
            "yellow_count": yellow,
            "red_count": red,
            "total_projects": len(rows),
            "high_risk_contract_amount": float(money(high_risk_amount))
            if amounts_visible
            else None,
            "avg_forecast_margin_rate": avg if amounts_visible else None,
            "amounts_visible": amounts_visible,
        }


def _csv_num(value) -> str:
    if value is None:
        return ""
    return f"{float(value):.2f}"
