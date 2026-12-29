# -*- coding: utf-8 -*-
"""关账前截止性（Cut-off）自检清单。"""

from typing import Any, Dict, List

from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session

from app.common.date_range import get_month_range_by_ym
from app.models.period_closing import AccountingPeriod, PeriodClosingChecklistItem


class PeriodClosingChecklistService:
    def __init__(self, db: Session):
        self.db = db

    def run(self, period: AccountingPeriod) -> Dict[str, Any]:
        """扫描期间内截止性异常并落库清单。"""
        self.db.query(PeriodClosingChecklistItem).filter_by(
            tenant_id=period.tenant_id, period_id=period.id
        ).delete(synchronize_session=False)

        year, month = int(period.period[:4]), int(period.period[5:7])
        start, end = get_month_range_by_ym(year, month)
        items: List[PeriodClosingChecklistItem] = []

        items.extend(self._scan_unapproved_timesheets(period, start, end))
        items.extend(self._scan_unapproved_requisitions(period, start, end))
        items.extend(self._scan_goods_receipts(period, start, end))
        items.extend(self._scan_acceptance_cutoff(period, start, end))
        items.extend(self._scan_invoice_acceptance_gap(period, start, end))

        for item in items:
            self.db.add(item)
        self.db.flush()

        blockers = [i for i in items if i.severity == "BLOCKER" and i.status == "OPEN"]
        warnings = [i for i in items if i.severity == "WARNING" and i.status == "OPEN"]
        return {
            "period": period.period,
            "period_id": period.id,
            "blocker_count": len(blockers),
            "warning_count": len(warnings),
            "items": items,
            "can_close": len(blockers) == 0,
        }

    def _add(
        self,
        period: AccountingPeriod,
        category: str,
        title: str,
        severity: str,
        count: int,
        detail: str,
        ref_type: str = None,
    ) -> PeriodClosingChecklistItem:
        return PeriodClosingChecklistItem(
            tenant_id=period.tenant_id,
            period_id=period.id,
            category=category,
            title=title,
            severity=severity if count else "INFO",
            status="OPEN" if count else "PASSED",
            ref_type=ref_type,
            detail=detail,
            count=count,
        )

    def _scan_unapproved_timesheets(self, period, start, end):
        try:
            from app.models.timesheet import Timesheet
        except Exception:
            return []
        q = self.db.query(func.count(Timesheet.id)).filter(
            Timesheet.tenant_id == period.tenant_id,
            Timesheet.work_date >= start,
            Timesheet.work_date <= end,
        )
        # 兼容不同状态字段
        status_col = getattr(Timesheet, "status", None) or getattr(
            Timesheet, "approval_status", None
        )
        if status_col is not None:
            q = q.filter(
                or_(
                    status_col.in_(["DRAFT", "SUBMITTED", "PENDING", "REJECTED"]),
                    status_col.is_(None),
                )
            )
        count = int(q.scalar() or 0)
        return [
            self._add(
                period,
                "TIMESHEET",
                "未审批工时",
                "BLOCKER",
                count,
                f"期间内存在 {count} 条未审批/草稿工时，关账前须完成审批或剔除。",
                "timesheet",
            )
        ]

    def _scan_unapproved_requisitions(self, period, start, end):
        try:
            from app.models.production.material import MaterialRequisition
        except Exception:
            return []
        q = self.db.query(func.count(MaterialRequisition.id))
        filters = []
        if hasattr(MaterialRequisition, "tenant_id"):
            filters.append(MaterialRequisition.tenant_id == period.tenant_id)
        date_col = getattr(MaterialRequisition, "requisition_date", None) or getattr(
            MaterialRequisition, "created_at", None
        )
        if date_col is not None:
            filters.append(date_col >= start)
            filters.append(date_col <= end)
        status_col = getattr(MaterialRequisition, "status", None)
        if status_col is not None:
            filters.append(
                status_col.in_(["DRAFT", "SUBMITTED", "PENDING", "REJECTED"])
            )
        if filters:
            q = q.filter(and_(*filters))
        count = int(q.scalar() or 0)
        return [
            self._add(
                period,
                "REQUISITION",
                "未审核领料单",
                "BLOCKER",
                count,
                f"期间内存在 {count} 条未审核领料单。",
                "material_requisition",
            )
        ]

    def _scan_goods_receipts(self, period, start, end):
        try:
            from app.models.purchase import GoodsReceipt
        except Exception:
            try:
                from app.models.material import GoodsReceipt  # type: ignore
            except Exception:
                return []
        q = self.db.query(func.count(GoodsReceipt.id))
        filters = []
        if hasattr(GoodsReceipt, "tenant_id"):
            filters.append(GoodsReceipt.tenant_id == period.tenant_id)
        date_col = getattr(GoodsReceipt, "receipt_date", None) or getattr(
            GoodsReceipt, "created_at", None
        )
        if date_col is not None:
            filters.append(date_col >= start)
            filters.append(date_col <= end)
        status_col = getattr(GoodsReceipt, "status", None)
        if status_col is not None:
            filters.append(
                status_col.in_(["DRAFT", "PENDING", "SUBMITTED", "UNCONFIRMED"])
            )
        if filters:
            q = q.filter(and_(*filters))
        count = int(q.scalar() or 0)
        return [
            self._add(
                period,
                "GOODS_RECEIPT",
                "未审核入库单",
                "BLOCKER",
                count,
                f"期间内存在 {count} 条未审核入库单。",
                "goods_receipt",
            )
        ]

    def _scan_acceptance_cutoff(self, period, start, end):
        try:
            from app.models.acceptance import AcceptanceOrder
        except Exception:
            return []
        q = self.db.query(func.count(AcceptanceOrder.id))
        filters = []
        if hasattr(AcceptanceOrder, "tenant_id"):
            filters.append(AcceptanceOrder.tenant_id == period.tenant_id)
        # 已发货未核销或跨期验收：验收日期落在期间但发货在其他期间，或状态未完成核销
        date_col = getattr(AcceptanceOrder, "acceptance_date", None) or getattr(
            AcceptanceOrder, "planned_date", None
        )
        if date_col is not None:
            filters.append(date_col >= start)
            filters.append(date_col <= end)
        status_col = getattr(AcceptanceOrder, "status", None)
        if status_col is not None:
            filters.append(
                status_col.in_(
                    ["DRAFT", "SUBMITTED", "TESTING", "IN_PROGRESS", "PENDING"]
                )
            )
        if filters:
            q = q.filter(and_(*filters))
        count = int(q.scalar() or 0)
        return [
            self._add(
                period,
                "ACCEPTANCE",
                "已发货未核销或跨期验收单",
                "WARNING",
                count,
                f"期间内存在 {count} 条未完结验收单，请核查跨期截止性。",
                "acceptance_order",
            )
        ]

    def _scan_invoice_acceptance_gap(self, period, start, end):
        """未开票已验收异常（尽力扫描，表不存在则跳过）。"""
        try:
            from app.models.acceptance import AcceptanceOrder
        except Exception:
            return []
        q = self.db.query(func.count(AcceptanceOrder.id))
        filters = []
        if hasattr(AcceptanceOrder, "tenant_id"):
            filters.append(AcceptanceOrder.tenant_id == period.tenant_id)
        status_col = getattr(AcceptanceOrder, "status", None)
        if status_col is not None:
            filters.append(status_col.in_(["PASSED", "COMPLETED", "ACCEPTED"]))
        date_col = getattr(AcceptanceOrder, "acceptance_date", None)
        if date_col is not None:
            filters.append(date_col >= start)
            filters.append(date_col <= end)
        invoice_flag = getattr(AcceptanceOrder, "invoice_status", None) or getattr(
            AcceptanceOrder, "is_invoiced", None
        )
        if invoice_flag is not None:
            if hasattr(invoice_flag, "type") or hasattr(invoice_flag, "property"):
                # Column
                try:
                    filters.append(
                        or_(invoice_flag.in_(["NONE", "PENDING", "UNINVOICED"]), invoice_flag.is_(False))
                    )
                except Exception:
                    filters.append(invoice_flag.is_(False))
        elif filters:
            # 无开票字段时仅作 INFO 提示
            count = int(q.filter(and_(*filters)).scalar() or 0)
            return [
                self._add(
                    period,
                    "INVOICE",
                    "已验收项需核对开票状态",
                    "INFO",
                    count,
                    f"期间内已验收 {count} 单，请人工核对是否已开票。",
                    "acceptance_order",
                )
            ]
        if filters:
            q = q.filter(and_(*filters))
        count = int(q.scalar() or 0)
        return [
            self._add(
                period,
                "INVOICE",
                "未开票已验收异常项",
                "WARNING",
                count,
                f"期间内存在 {count} 条已验收未开票记录。",
                "acceptance_order",
            )
        ]
