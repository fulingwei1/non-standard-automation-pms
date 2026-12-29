# -*- coding: utf-8 -*-
"""ECN 责任复盘看板统计服务。"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.ecn.core import Ecn
from app.models.ecn.cost_record import EcnCostRecord
from app.models.ecn.linked_impact import EcnLinkedImpactAssessment
from app.models.ecn.material_impact import EcnMaterialDisposition
from app.models.ecn_variation_order import (
    RESP_CUSTOMER_REQUEST,
    RESP_DESIGN_ERROR,
    RESP_SITE_CONDITION,
    RESP_SUPPLIER_CHANGE,
)
from app.models.project import Project
from app.models.user import User
from app.modules.ecn.services.disposition_pnl import (
    BUCKET_AFTER_SALES,
    BUCKET_PERIOD,
    BUCKET_PROJECT_COGS,
    DISP_REWORK,
    DISP_SCRAP,
    normalize_disposition,
)

RESP_LABELS = {
    RESP_CUSTOMER_REQUEST: "客户需求",
    RESP_DESIGN_ERROR: "设计错误",
    RESP_SUPPLIER_CHANGE: "供应商变更",
    RESP_SITE_CONDITION: "现场条件",
}


class ResponsibilityDashboardService:
    """按设计人员/部门/客户统计变更频次、成本与返工成本率。"""

    def __init__(self, db: Session):
        self.db = db

    def _parse_date(self, value: Optional[str]) -> Optional[date]:
        if not value:
            return None
        if isinstance(value, date) and not isinstance(value, datetime):
            return value
        return date.fromisoformat(str(value)[:10])

    def _base_ecn_query(
        self,
        *,
        date_from: Optional[date],
        date_to: Optional[date],
        tenant_id: Optional[int],
    ):
        q = self.db.query(Ecn)
        if tenant_id is not None:
            q = q.filter((Ecn.tenant_id == tenant_id) | (Ecn.tenant_id.is_(None)))
        if date_from:
            q = q.filter(Ecn.created_at >= datetime.combine(date_from, datetime.min.time()))
        if date_to:
            q = q.filter(Ecn.created_at <= datetime.combine(date_to, datetime.max.time()))
        return q

    def _responsibility_of(self, ecn_id: int) -> Optional[str]:
        assessment = (
            self.db.query(EcnLinkedImpactAssessment)
            .filter(EcnLinkedImpactAssessment.ecn_id == ecn_id)
            .order_by(EcnLinkedImpactAssessment.id.desc())
            .first()
        )
        if assessment and assessment.responsibility_party:
            return assessment.responsibility_party
        return None

    def _cost_for_ecn(self, ecn_id: int) -> Dict[str, Decimal]:
        cost_rows = (
            self.db.query(EcnCostRecord)
            .filter(EcnCostRecord.ecn_id == ecn_id)
            .all()
        )
        change_cost = Decimal("0")
        rework_cost = Decimal("0")
        scrap_cost = Decimal("0")
        after_sales = Decimal("0")
        for row in cost_rows:
            # 旧料处置净损益以处置单为准，跳过同源成本记录，避免看板重复累计
            if (row.cost_category or "").startswith("DISPOSITION:"):
                continue
            amt = Decimal(str(row.actual_amount or row.estimated_amount or 0))
            bucket = row.cost_bucket or BUCKET_PROJECT_COGS
            if bucket in (BUCKET_AFTER_SALES, BUCKET_PERIOD):
                after_sales += amt
            else:
                change_cost += amt
            if row.cost_type == "REWORK":
                rework_cost += amt
            if row.cost_type == "SCRAP":
                scrap_cost += amt

        # 补充旧料处置净损益
        dispositions = (
            self.db.query(EcnMaterialDisposition)
            .filter(EcnMaterialDisposition.ecn_id == ecn_id)
            .all()
        )
        for d in dispositions:
            pnl = Decimal(str(d.net_pnl or d.actual_loss or 0))
            code = normalize_disposition(d.disposition or "")
            bucket = d.cost_bucket or BUCKET_PROJECT_COGS
            if bucket in (BUCKET_AFTER_SALES, BUCKET_PERIOD):
                after_sales += pnl
            else:
                change_cost += pnl
            if code == DISP_REWORK:
                rework_cost += Decimal(str(d.rework_cost or d.disposition_cost or pnl))
            if code == DISP_SCRAP:
                scrap_cost += pnl

        return {
            "change_cost": change_cost,
            "rework_cost": rework_cost,
            "scrap_cost": scrap_cost,
            "after_sales_expense": after_sales,
        }

    def _accumulate(
        self,
        bucket: Dict[str, Dict[str, Any]],
        key: str,
        *,
        label: str,
        costs: Dict[str, Decimal],
        responsibility: Optional[str],
    ) -> None:
        if key not in bucket:
            bucket[key] = {
                "key": key,
                "label": label,
                "ecn_count": 0,
                "change_cost": Decimal("0"),
                "rework_cost": Decimal("0"),
                "scrap_cost": Decimal("0"),
                "after_sales_expense": Decimal("0"),
                "by_responsibility": {},
            }
        row = bucket[key]
        row["ecn_count"] += 1
        for field in (
            "change_cost",
            "rework_cost",
            "scrap_cost",
            "after_sales_expense",
        ):
            row[field] += costs[field]
        resp = responsibility or "UNKNOWN"
        row["by_responsibility"][resp] = row["by_responsibility"].get(resp, 0) + 1

    def _finalize(self, rows: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
        result = []
        for row in rows.values():
            change = float(row["change_cost"])
            rework = float(row["rework_cost"])
            scrap = float(row["scrap_cost"])
            after = float(row["after_sales_expense"])
            denom = change if change > 0 else (rework + scrap)
            rate = round((rework / denom) * 100, 2) if denom > 0 else 0.0
            result.append(
                {
                    "key": row["key"],
                    "label": row["label"],
                    "ecn_count": row["ecn_count"],
                    "change_cost": round(change, 2),
                    "rework_cost": round(rework, 2),
                    "scrap_cost": round(scrap, 2),
                    "after_sales_expense": round(after, 2),
                    "rework_cost_rate": rate,
                    "by_responsibility": {
                        k: {
                            "code": k,
                            "label": RESP_LABELS.get(k, k),
                            "count": v,
                        }
                        for k, v in row["by_responsibility"].items()
                    },
                }
            )
        result.sort(key=lambda x: (-x["ecn_count"], -x["change_cost"]))
        return result

    def get_dashboard(
        self,
        *,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        tenant_id: Optional[int] = None,
        dimension: str = "all",
    ) -> Dict[str, Any]:
        d_from = self._parse_date(date_from)
        d_to = self._parse_date(date_to)
        ecns = self._base_ecn_query(
            date_from=d_from, date_to=d_to, tenant_id=tenant_id
        ).all()

        by_designer: Dict[str, Dict[str, Any]] = {}
        by_department: Dict[str, Dict[str, Any]] = {}
        by_customer: Dict[str, Dict[str, Any]] = {}
        totals = {
            "ecn_count": 0,
            "change_cost": Decimal("0"),
            "rework_cost": Decimal("0"),
            "scrap_cost": Decimal("0"),
            "after_sales_expense": Decimal("0"),
        }
        resp_dist = {
            RESP_CUSTOMER_REQUEST: 0,
            RESP_DESIGN_ERROR: 0,
            RESP_SUPPLIER_CHANGE: 0,
            RESP_SITE_CONDITION: 0,
            "UNKNOWN": 0,
        }

        user_cache: Dict[int, User] = {}
        project_cache: Dict[int, Project] = {}

        for ecn in ecns:
            costs = self._cost_for_ecn(ecn.id)
            responsibility = self._responsibility_of(ecn.id)
            resp_key = responsibility if responsibility in resp_dist else "UNKNOWN"
            if responsibility and responsibility not in resp_dist:
                resp_dist[responsibility] = resp_dist.get(responsibility, 0)
            resp_dist[resp_key] = resp_dist.get(resp_key, 0) + 1

            totals["ecn_count"] += 1
            for field in (
                "change_cost",
                "rework_cost",
                "scrap_cost",
                "after_sales_expense",
            ):
                totals[field] += costs[field]

            # 设计人员：优先申请人
            designer_id = ecn.applicant_id or ecn.created_by
            designer_label = ecn.applicant_name or "未知设计人员"
            if designer_id:
                if designer_id not in user_cache:
                    user_cache[designer_id] = (
                        self.db.query(User).filter(User.id == designer_id).first()
                    )
                user = user_cache.get(designer_id)
                if user:
                    designer_label = (
                        getattr(user, "full_name", None)
                        or getattr(user, "username", None)
                        or designer_label
                    )
            self._accumulate(
                by_designer,
                str(designer_id or "unknown"),
                label=designer_label,
                costs=costs,
                responsibility=responsibility,
            )

            # 部门
            dept = ecn.applicant_dept or "未知部门"
            self._accumulate(
                by_department,
                dept,
                label=dept,
                costs=costs,
                responsibility=responsibility,
            )

            # 客户（经项目）
            customer_label = "未关联客户"
            customer_key = "none"
            if ecn.project_id:
                if ecn.project_id not in project_cache:
                    project_cache[ecn.project_id] = (
                        self.db.query(Project).filter(Project.id == ecn.project_id).first()
                    )
                project = project_cache.get(ecn.project_id)
                if project:
                    customer_id = getattr(project, "customer_id", None)
                    customer_name = getattr(project, "customer_name", None)
                    if customer_id:
                        customer_key = str(customer_id)
                    if customer_name:
                        customer_label = customer_name
                    elif getattr(project, "project_name", None):
                        customer_label = f"项目:{project.project_name}"
            self._accumulate(
                by_customer,
                customer_key,
                label=customer_label,
                costs=costs,
                responsibility=responsibility,
            )

        change = float(totals["change_cost"])
        rework = float(totals["rework_cost"])
        overall_rate = round((rework / change) * 100, 2) if change > 0 else 0.0

        payload = {
            "date_from": d_from.isoformat() if d_from else None,
            "date_to": d_to.isoformat() if d_to else None,
            "totals": {
                "ecn_count": totals["ecn_count"],
                "change_cost": round(change, 2),
                "rework_cost": round(rework, 2),
                "scrap_cost": round(float(totals["scrap_cost"]), 2),
                "after_sales_expense": round(
                    float(totals["after_sales_expense"]), 2
                ),
                "rework_cost_rate": overall_rate,
            },
            "responsibility_distribution": [
                {
                    "code": k,
                    "label": RESP_LABELS.get(k, k),
                    "count": v,
                }
                for k, v in resp_dist.items()
                if v > 0
            ],
            "by_designer": self._finalize(by_designer),
            "by_department": self._finalize(by_department),
            "by_customer": self._finalize(by_customer),
        }

        if dimension == "designer":
            return {**payload, "rows": payload["by_designer"]}
        if dimension == "department":
            return {**payload, "rows": payload["by_department"]}
        if dimension == "customer":
            return {**payload, "rows": payload["by_customer"]}
        return payload
