# -*- coding: utf-8 -*-
"""零冲突聚合适配器：表缺失时优雅降级，绝不因并行 PR 未合入而崩溃。"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional, Sequence

from sqlalchemy import inspect as sa_inspect
from sqlalchemy.exc import OperationalError, ProgrammingError
from sqlalchemy.orm import Session


ZERO = Decimal("0")


def table_ready(db: Session, model: Any) -> bool:
    """检测模型对应表是否已安装。"""
    try:
        name = getattr(model, "__tablename__", None)
        if not name:
            return False
        return bool(sa_inspect(db.bind).has_table(name))
    except Exception:
        return False


def _d(value: Any) -> Decimal:
    if value is None:
        return ZERO
    try:
        return Decimal(str(value))
    except Exception:
        return ZERO


def _as_date(value: Any) -> Optional[date]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except Exception:
        return None


class SourceAdapters:
    """从仓库已有表只读聚合；任一源不可用则返回空列表并记录缺口。"""

    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id
        self.gaps: List[str] = []

    def _safe_query(self, model: Any, label: str):
        if not table_ready(self.db, model):
            self.gaps.append(f"表未安装: {label}")
            return None
        try:
            q = self.db.query(model)
            if hasattr(model, "tenant_id"):
                q = q.filter(model.tenant_id == self.tenant_id)
            return q
        except (OperationalError, ProgrammingError):
            self.gaps.append(f"表查询失败: {label}")
            return None
        except Exception:
            self.gaps.append(f"表适配异常: {label}")
            return None

    def list_projects(self) -> List[Any]:
        from app.models.project.core import Project

        q = self._safe_query(Project, "projects")
        if q is None:
            return []
        try:
            return (
                q.filter(Project.is_active.is_(True))
                .order_by(Project.id.asc())
                .all()
            )
        except Exception:
            self.gaps.append("项目列表查询失败")
            return []

    def list_contracts(
        self, period_start: date, period_end: date
    ) -> List[Dict[str, Any]]:
        try:
            from app.models.sales.contracts import Contract
        except Exception:
            self.gaps.append("合同模型不可用")
            return []
        q = self._safe_query(Contract, "contracts")
        if q is None:
            return []
        try:
            rows = q.all()
        except Exception:
            self.gaps.append("合同查询失败")
            return []
        out: List[Dict[str, Any]] = []
        for c in rows:
            signed = _as_date(getattr(c, "signing_date", None))
            if signed and (signed < period_start or signed > period_end):
                # 仍纳入台账，但标记期间外；底稿合同台账需要完整
                in_period = False
            else:
                in_period = True if signed else True
            out.append(
                {
                    "contract_id": c.id,
                    "contract_code": getattr(c, "contract_code", None),
                    "project_id": getattr(c, "project_id", None),
                    "total_amount": float(_d(getattr(c, "total_amount", None))),
                    "amount_without_tax": float(
                        _d(getattr(c, "amount_without_tax", None))
                    ),
                    "received_amount": float(_d(getattr(c, "received_amount", None))),
                    "signing_date": signed.isoformat() if signed else "",
                    "status": getattr(c, "status", None),
                    "in_period": in_period,
                }
            )
        return out

    def list_deliveries(
        self, period_start: date, period_end: date
    ) -> List[Dict[str, Any]]:
        try:
            from app.models.business_support.delivery import DeliveryOrder
        except Exception:
            self.gaps.append("发货模型不可用")
            return []
        q = self._safe_query(DeliveryOrder, "delivery_orders")
        if q is None:
            return []
        try:
            rows = q.all()
        except Exception:
            self.gaps.append("发货查询失败")
            return []
        out = []
        for d in rows:
            dd = _as_date(getattr(d, "delivery_date", None))
            if dd and (dd < period_start or dd > period_end):
                continue
            out.append(
                {
                    "delivery_no": getattr(d, "delivery_no", None),
                    "project_id": getattr(d, "project_id", None),
                    "contract_id": getattr(d, "contract_id", None),
                    "delivery_date": dd.isoformat() if dd else "",
                    "receive_date": (
                        _as_date(getattr(d, "receive_date", None)).isoformat()
                        if _as_date(getattr(d, "receive_date", None))
                        else ""
                    ),
                    "delivery_status": getattr(d, "delivery_status", None),
                }
            )
        return out

    def list_acceptances(
        self, period_start: date, period_end: date
    ) -> List[Dict[str, Any]]:
        try:
            from app.models.acceptance import AcceptanceOrder
        except Exception:
            self.gaps.append("验收模型不可用")
            return []
        q = self._safe_query(AcceptanceOrder, "acceptance_orders")
        if q is None:
            return []
        try:
            rows = q.all()
        except Exception:
            self.gaps.append("验收查询失败")
            return []
        out = []
        for a in rows:
            completed = _as_date(
                getattr(a, "officially_completed_at", None)
                or getattr(a, "customer_signed_at", None)
            )
            if completed and (completed < period_start or completed > period_end):
                continue
            out.append(
                {
                    "order_no": getattr(a, "order_no", None),
                    "project_id": getattr(a, "project_id", None),
                    "acceptance_type": getattr(a, "acceptance_type", None),
                    "completed_at": completed.isoformat() if completed else "",
                    "is_officially_completed": bool(
                        getattr(a, "is_officially_completed", False)
                    ),
                    "customer_signed_at": (
                        _as_date(getattr(a, "customer_signed_at", None)).isoformat()
                        if _as_date(getattr(a, "customer_signed_at", None))
                        else ""
                    ),
                }
            )
        return out

    def list_payment_plans(self) -> List[Dict[str, Any]]:
        try:
            from app.models.project.financial import ProjectPaymentPlan
        except Exception:
            self.gaps.append("回款计划模型不可用")
            return []
        q = self._safe_query(ProjectPaymentPlan, "project_payment_plans")
        if q is None:
            return []
        try:
            rows = q.all()
        except Exception:
            self.gaps.append("回款计划查询失败")
            return []
        today = date.today()
        out = []
        for p in rows:
            planned = _d(getattr(p, "planned_amount", None))
            actual = _d(getattr(p, "actual_amount", None))
            due = _as_date(getattr(p, "planned_date", None) or getattr(p, "due_date", None))
            overdue_days = 0
            if due and actual < planned and due < today:
                overdue_days = (today - due).days
            bucket = _aging_bucket(overdue_days)
            out.append(
                {
                    "project_id": getattr(p, "project_id", None),
                    "payment_type": getattr(p, "payment_type", None),
                    "planned_amount": float(planned),
                    "actual_amount": float(actual),
                    "due_date": due.isoformat() if due else "",
                    "overdue_days": overdue_days,
                    "aging_bucket": bucket,
                    "status": getattr(p, "status", None),
                }
            )
        return out

    def list_project_costs(
        self, period_start: Optional[date] = None, period_end: Optional[date] = None
    ) -> List[Dict[str, Any]]:
        try:
            from app.models.project.financial import ProjectCost
        except Exception:
            self.gaps.append("项目成本模型不可用")
            return []
        q = self._safe_query(ProjectCost, "project_costs")
        if q is None:
            return []
        try:
            rows = q.all()
        except Exception:
            self.gaps.append("项目成本查询失败")
            return []
        out = []
        for c in rows:
            cd = _as_date(getattr(c, "cost_date", None))
            if period_start and cd and cd < period_start:
                continue
            if period_end and cd and cd > period_end:
                continue
            out.append(
                {
                    "id": c.id,
                    "project_id": getattr(c, "project_id", None),
                    "cost_type": getattr(c, "cost_type", None),
                    "cost_basis": getattr(c, "cost_basis", None),
                    "amount": float(_d(getattr(c, "amount", None))),
                    "cost_date": cd.isoformat() if cd else "",
                    "source_module": getattr(c, "source_module", None),
                    "source_type": getattr(c, "source_type", None),
                    "source_id": getattr(c, "source_id", None),
                }
            )
        return out

    def list_timesheets(
        self, period_start: date, period_end: date
    ) -> List[Dict[str, Any]]:
        try:
            from app.models.timesheet import Timesheet
        except Exception:
            self.gaps.append("工时模型不可用")
            return []
        q = self._safe_query(Timesheet, "timesheets")
        if q is None:
            return []
        try:
            rows = q.all()
        except Exception:
            self.gaps.append("工时查询失败")
            return []
        out = []
        for t in rows:
            wd = _as_date(getattr(t, "work_date", None))
            if wd and (wd < period_start or wd > period_end):
                continue
            out.append(
                {
                    "id": t.id,
                    "project_id": getattr(t, "project_id", None),
                    "rd_project_id": getattr(t, "rd_project_id", None),
                    "user_id": getattr(t, "user_id", None)
                    or getattr(t, "employee_id", None),
                    "work_date": wd.isoformat() if wd else "",
                    "hours": float(_d(getattr(t, "hours", None))),
                    "status": getattr(t, "status", None),
                }
            )
        return out

    def list_requisitions(
        self, period_start: date, period_end: date
    ) -> List[Dict[str, Any]]:
        try:
            from app.models.production.material import MaterialRequisition
        except Exception:
            self.gaps.append("领料模型不可用")
            return []
        q = self._safe_query(MaterialRequisition, "material_requisitions")
        if q is None:
            return []
        try:
            rows = q.all()
        except Exception:
            self.gaps.append("领料查询失败")
            return []
        out = []
        for r in rows:
            rd = _as_date(
                getattr(r, "requisition_date", None)
                or getattr(r, "created_at", None)
            )
            if rd and (rd < period_start or rd > period_end):
                continue
            out.append(
                {
                    "requisition_no": getattr(r, "requisition_no", None),
                    "project_id": getattr(r, "project_id", None),
                    "status": getattr(r, "status", None),
                    "requisition_date": rd.isoformat() if rd else "",
                    "total_amount": float(
                        _d(
                            getattr(r, "total_amount", None)
                            or getattr(r, "amount", None)
                        )
                    ),
                }
            )
        return out

    def list_bom_headers(self) -> List[Dict[str, Any]]:
        try:
            from app.models.material import BomHeader
        except Exception:
            self.gaps.append("BOM模型不可用")
            return []
        q = self._safe_query(BomHeader, "bom_headers")
        if q is None:
            return []
        try:
            rows = q.all()
        except Exception:
            self.gaps.append("BOM查询失败")
            return []
        return [
            {
                "bom_no": getattr(b, "bom_no", None),
                "project_id": getattr(b, "project_id", None),
                "total_amount": float(_d(getattr(b, "total_amount", None))),
                "status": getattr(b, "status", None),
            }
            for b in rows
        ]

    def list_final_acceptance_dates(self) -> Dict[int, date]:
        """项目终验完成日映射。"""
        try:
            from app.models.acceptance import AcceptanceOrder
        except Exception:
            return {}
        q = self._safe_query(AcceptanceOrder, "acceptance_orders")
        if q is None:
            return {}
        try:
            rows = (
                q.filter(AcceptanceOrder.acceptance_type.in_(("FINAL", "SAT")))
                .all()
            )
        except Exception:
            return {}
        result: Dict[int, date] = {}
        for a in rows:
            pid = getattr(a, "project_id", None)
            if not pid:
                continue
            completed = _as_date(
                getattr(a, "officially_completed_at", None)
                or getattr(a, "customer_signed_at", None)
            )
            if not completed and not getattr(a, "is_officially_completed", False):
                continue
            if completed:
                prev = result.get(pid)
                if prev is None or completed < prev:
                    result[pid] = completed
        # 回退质保开始日
        for p in self.list_projects():
            if p.id in result:
                continue
            ws = _as_date(getattr(p, "warranty_start_date", None))
            if ws:
                result[p.id] = ws
        return result

    def list_voucher_batches(
        self, period_start: date, period_end: date
    ) -> List[Dict[str, Any]]:
        try:
            from app.models.finance_voucher_export import FinanceVoucherExportBatch
        except Exception:
            self.gaps.append("凭证导出批次模型不可用")
            return []
        q = self._safe_query(FinanceVoucherExportBatch, "finance_voucher_export_batches")
        if q is None:
            return []
        try:
            rows = q.all()
        except Exception:
            self.gaps.append("凭证批次查询失败")
            return []
        out = []
        for b in rows:
            created = _as_date(getattr(b, "created_at", None))
            if created and (created < period_start or created > period_end):
                continue
            out.append(
                {
                    "batch_no": getattr(b, "batch_no", None)
                    or getattr(b, "export_no", None)
                    or str(b.id),
                    "status": getattr(b, "status", None),
                    "created_at": created.isoformat() if created else "",
                    "row_count": getattr(b, "row_count", None)
                    or getattr(b, "record_count", None)
                    or 0,
                }
            )
        return out

    def list_rd_projects(self) -> List[Dict[str, Any]]:
        try:
            from app.models.rd_project import RdProject
        except Exception:
            self.gaps.append("研发项目模型不可用")
            return []
        q = self._safe_query(RdProject, "rd_projects")
        if q is None:
            return []
        try:
            rows = q.all()
        except Exception:
            self.gaps.append("研发项目查询失败")
            return []
        return [
            {
                "id": r.id,
                "code": getattr(r, "code", None) or getattr(r, "project_code", None),
                "name": getattr(r, "name", None) or getattr(r, "project_name", None),
                "status": getattr(r, "status", None),
            }
            for r in rows
        ]

    def list_feishu_rdm_records(
        self,
        document_type: str,
        *,
        period_start: Optional[date] = None,
        period_end: Optional[date] = None,
    ) -> List[Dict[str, Any]]:
        """读取飞书 RDM 清洗后的标准化记录（erp_cleaned_records）。"""
        try:
            from app.models.erp_connector import ErpCleanedRecord
            from app.services.erp_connector.constants import CONNECTOR_FEISHU_RDM
            from app.services.erp_connector.parsing import loads_payload
        except Exception:
            self.gaps.append("飞书 RDM 清洗台账不可用")
            return []
        q = self._safe_query(ErpCleanedRecord, "erp_cleaned_records")
        if q is None:
            return []
        try:
            q = q.filter(
                ErpCleanedRecord.connector_type == CONNECTOR_FEISHU_RDM,
                ErpCleanedRecord.document_type == document_type,
            )
            if period_start is not None:
                q = q.filter(ErpCleanedRecord.document_date >= period_start)
            if period_end is not None:
                q = q.filter(ErpCleanedRecord.document_date <= period_end)
            rows = q.order_by(ErpCleanedRecord.id.asc()).all()
        except Exception:
            self.gaps.append(f"飞书 RDM {document_type} 查询失败")
            return []
        out: List[Dict[str, Any]] = []
        for r in rows:
            payload = loads_payload(getattr(r, "normalized_json", None), {}) or {}
            out.append(
                {
                    "id": r.id,
                    "document_no": r.document_no,
                    "document_date": (
                        r.document_date.isoformat() if r.document_date else ""
                    ),
                    "accounting_period": r.accounting_period,
                    "project_code": r.project_code or payload.get("project_code"),
                    "project_name": payload.get("project_name"),
                    "account_code": r.account_code,
                    "account_name": r.account_name,
                    "material_code": r.material_code,
                    "amount": float(_d(r.amount)),
                    "quantity": float(_d(r.quantity)) if r.quantity is not None else None,
                    "summary": r.summary,
                    "employee_code": payload.get("employee_code"),
                    "employee_name": payload.get("employee_name"),
                    "approver_code": payload.get("approver_code"),
                    "approval_status": payload.get("approval_status"),
                    "attendance_hours": payload.get("attendance_hours"),
                    "attendance_diff_flag": payload.get("attendance_diff_flag"),
                    "disposition_type": payload.get("disposition_type"),
                    "offset_amount": payload.get("offset_amount"),
                    "pick_order_no": payload.get("pick_order_no"),
                    "tech_goal": payload.get("tech_goal"),
                    "capitalize_stage": payload.get("capitalize_stage"),
                    "start_date": payload.get("start_date"),
                    "end_date": payload.get("end_date"),
                    "mixed_use_alert": payload.get("mixed_use_alert"),
                    "source_hash": r.source_hash,
                }
            )
        return out

    def list_feishu_rdm_alerts(
        self,
        *,
        period_start: Optional[date] = None,
        period_end: Optional[date] = None,
    ) -> List[Dict[str, Any]]:
        try:
            from app.models.erp_connector import ErpRdComplianceAlert, ErpSyncBatch
            from app.services.erp_connector import constants as erp_c
        except Exception:
            self.gaps.append("飞书 RDM 合规告警模型不可用")
            return []
        q = self._safe_query(ErpRdComplianceAlert, "erp_rd_compliance_alerts")
        if q is None:
            return []
        try:
            if period_start is not None or period_end is not None:
                q = q.join(ErpSyncBatch, ErpSyncBatch.id == ErpRdComplianceAlert.batch_id)
                if period_start is not None:
                    q = q.filter(
                        (ErpSyncBatch.accounting_period.is_(None))
                        | (ErpSyncBatch.accounting_period >= period_start.strftime("%Y-%m"))
                    )
                if period_end is not None:
                    q = q.filter(
                        (ErpSyncBatch.accounting_period.is_(None))
                        | (ErpSyncBatch.accounting_period <= period_end.strftime("%Y-%m"))
                    )
            rows = q.order_by(ErpRdComplianceAlert.id.asc()).limit(2000).all()
        except Exception:
            self.gaps.append("飞书 RDM 合规告警查询失败")
            return []
        return [
            {
                "id": r.id,
                "alert_code": r.alert_code,
                "alert_label": erp_c.ERROR_LABELS.get(r.alert_code, r.alert_code),
                "severity": r.severity,
                "document_type": r.document_type,
                "document_no": r.document_no,
                "project_code": r.project_code,
                "message": r.message,
                "created_at": r.created_at.isoformat() if r.created_at else "",
            }
            for r in rows
        ]

    def list_ecn_cost_records(self) -> List[Dict[str, Any]]:
        try:
            from app.modules.ecn.models.cost_record import EcnCostRecord
        except Exception:
            self.gaps.append("ECN成本记录模型不可用")
            return []
        q = self._safe_query(EcnCostRecord, "ecn_cost_records")
        if q is None:
            return []
        try:
            rows = q.all()
        except Exception:
            self.gaps.append("ECN成本记录查询失败")
            return []
        return [
            {
                "id": r.id,
                "project_id": getattr(r, "project_id", None),
                "amount": float(_d(getattr(r, "amount", None))),
                "cost_bucket": getattr(r, "cost_bucket", None),
                "cost_date": (
                    _as_date(getattr(r, "cost_date", None)).isoformat()
                    if _as_date(getattr(r, "cost_date", None))
                    else ""
                ),
            }
            for r in rows
        ]

    def list_after_sales_costs(self) -> List[Dict[str, Any]]:
        try:
            from app.models.after_sales import AfterSalesCostEntry
        except Exception:
            self.gaps.append("售后费用模型不可用")
            return []
        q = self._safe_query(AfterSalesCostEntry, "after_sales_cost_entries")
        if q is None:
            return []
        try:
            rows = q.all()
        except Exception:
            self.gaps.append("售后费用查询失败")
            return []
        return [
            {
                "id": r.id,
                "project_id": getattr(r, "project_id", None),
                "amount": float(_d(getattr(r, "amount", None))),
                "expense_category": getattr(r, "expense_category", None),
                "cost_date": (
                    _as_date(
                        getattr(r, "cost_date", None) or getattr(r, "occurred_at", None)
                    ).isoformat()
                    if _as_date(
                        getattr(r, "cost_date", None) or getattr(r, "occurred_at", None)
                    )
                    else ""
                ),
            }
            for r in rows
        ]


def _aging_bucket(overdue_days: int) -> str:
    if overdue_days <= 0:
        return "CURRENT"
    if overdue_days <= 30:
        return "D1_30"
    if overdue_days <= 60:
        return "D31_60"
    if overdue_days <= 90:
        return "D61_90"
    return "D90_PLUS"


def project_margin_rows(
    projects: Sequence[Any],
    costs: Sequence[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """按项目汇总成本并估算毛利率。"""
    cost_by_pid: Dict[int, Decimal] = {}
    for c in costs:
        pid = c.get("project_id")
        if not pid:
            continue
        cost_by_pid[pid] = cost_by_pid.get(pid, ZERO) + _d(c.get("amount"))

    rows = []
    for p in projects:
        revenue = _d(getattr(p, "contract_amount", None))
        cost = cost_by_pid.get(p.id, ZERO)
        if revenue > 0:
            margin_pct = (revenue - cost) / revenue * Decimal("100")
        else:
            margin_pct = ZERO
        rows.append(
            {
                "project_id": p.id,
                "project_code": getattr(p, "project_code", None),
                "project_name": getattr(p, "project_name", None),
                "customer_id": getattr(p, "customer_id", None),
                "customer_name": getattr(p, "customer_name", None),
                "project_type": getattr(p, "project_type", None)
                or getattr(p, "product_category", None),
                "project_category": getattr(p, "project_category", None),
                "industry": getattr(p, "industry", None),
                "stage": getattr(p, "stage", None),
                "planned_end_date": (
                    _as_date(getattr(p, "planned_end_date", None)).isoformat()
                    if _as_date(getattr(p, "planned_end_date", None))
                    else ""
                ),
                "revenue": float(revenue),
                "cost": float(cost),
                "margin_pct": float(margin_pct),
            }
        )
    return rows
