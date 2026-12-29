# -*- coding: utf-8 -*-
"""8 大证据节点只读扫描器。"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional, Sequence

from sqlalchemy.orm import Session

from app.services.ipo_audit_pack.constants import (
    APPROVED_INITIATION_STATUSES,
    APPROVED_TIMESHEET_STATUSES,
    ISSUED_INVOICE_STATUSES,
    ISSUED_REQUISITION_STATUSES,
    PASSED_ACCEPTANCE_STATUSES,
    RECEIVED_DELIVERY_STATUSES,
    SIGNED_CONTRACT_STATUSES,
    STATUS_ABNORMAL,
    STATUS_COMPLETE,
    STATUS_MISSING,
)
from app.services.ipo_audit_pack.scoring import empty_node_result


def _as_str(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    return str(value)


def _status_of(obj: Any, *attrs: str) -> str:
    for attr in attrs:
        val = getattr(obj, attr, None)
        if val is not None:
            return str(val)
    return ""


def _build_result(
    key: str,
    *,
    status: str,
    items: List[Dict[str, Any]],
    gaps: List[str],
) -> Dict[str, Any]:
    base = empty_node_result(key, gaps, status=status)
    base["evidence_count"] = len(items)
    base["evidence_items"] = items
    if status == STATUS_COMPLETE and gaps:
        # 完整节点不应携带缺口；异常/缺失才保留
        base["gaps"] = []
    else:
        base["gaps"] = gaps
    return base


class EvidenceScanners:
    """按项目扫描 IPO 证据节点（纯 ORM 只读）。"""

    def __init__(self, db: Session):
        self.db = db

    def scan_all(
        self,
        project: Any,
        *,
        period_start: Optional[date] = None,
        period_end: Optional[date] = None,
    ) -> List[Dict[str, Any]]:
        """扫描全部 8 个节点。"""
        project_id = int(project.id)
        return [
            self.scan_initiation_approval(project),
            self.scan_contract_signing(project_id, period_start, period_end),
            self.scan_bom_procurement(project_id, period_start, period_end),
            self.scan_production_labor(project_id, period_start, period_end),
            self.scan_delivery_receipt(project_id, period_start, period_end),
            self.scan_final_acceptance(project_id, period_start, period_end),
            self.scan_invoice_payment(project_id, period_start, period_end),
            self.scan_aftersales_warranty(project, period_start, period_end),
        ]

    # ----- 1. 立项审批 -----
    def scan_initiation_approval(self, project: Any) -> Dict[str, Any]:
        from app.models.approval.instance import ApprovalInstance
        from app.models.pmo.initiation_phase import PmoProjectInitiation

        items: List[Dict[str, Any]] = []
        gaps: List[str] = []
        project_id = int(project.id)

        initiations = (
            self.db.query(PmoProjectInitiation)
            .filter(PmoProjectInitiation.project_id == project_id)
            .all()
        )
        if not initiations and getattr(project, "initiation_id", None):
            one = (
                self.db.query(PmoProjectInitiation)
                .filter(PmoProjectInitiation.id == project.initiation_id)
                .first()
            )
            if one:
                initiations = [one]

        for init in initiations:
            items.append(
                {
                    "id": init.id,
                    "ref_no": init.application_no,
                    "status": _status_of(init, "status"),
                    "approved_at": _as_str(getattr(init, "approved_at", None)),
                    "event_at": _as_str(
                        getattr(init, "approved_at", None)
                        or getattr(init, "apply_time", None)
                        or getattr(init, "created_at", None)
                    ),
                    "summary": f"立项申请 {init.application_no}",
                }
            )

        approval_status = _status_of(project, "approval_status")
        if getattr(project, "approval_record_id", None):
            inst = (
                self.db.query(ApprovalInstance)
                .filter(ApprovalInstance.id == project.approval_record_id)
                .first()
            )
            if inst:
                items.append(
                    {
                        "id": inst.id,
                        "ref_no": getattr(inst, "instance_no", None),
                        "status": _status_of(inst, "status"),
                        "approved_at": _as_str(getattr(inst, "completed_at", None)),
                        "event_at": _as_str(
                            getattr(inst, "completed_at", None)
                            or getattr(inst, "submitted_at", None)
                            or getattr(inst, "created_at", None)
                        ),
                        "summary": f"审批实例 {getattr(inst, 'instance_no', inst.id)}",
                    }
                )

        approved_init = [
            i
            for i in initiations
            if _status_of(i, "status") in APPROVED_INITIATION_STATUSES
        ]
        project_approved = approval_status in APPROVED_INITIATION_STATUSES

        if not initiations and not getattr(project, "approval_record_id", None):
            gaps.append("缺少立项申请或项目审批记录")
            return _build_result(
                "initiation_approval", status=STATUS_MISSING, items=items, gaps=gaps
            )

        if approved_init or project_approved:
            return _build_result(
                "initiation_approval", status=STATUS_COMPLETE, items=items, gaps=[]
            )

        gaps.append("立项/审批尚未通过")
        return _build_result(
            "initiation_approval", status=STATUS_ABNORMAL, items=items, gaps=gaps
        )

    # ----- 2. 合同签署 -----
    def scan_contract_signing(
        self,
        project_id: int,
        period_start: Optional[date],
        period_end: Optional[date],
    ) -> Dict[str, Any]:
        from app.models.sales.contracts import Contract

        q = self.db.query(Contract).filter(Contract.project_id == project_id)
        contracts = q.all()
        items: List[Dict[str, Any]] = []
        for c in contracts:
            signing = getattr(c, "signing_date", None)
            if period_start and signing and signing < period_start:
                continue
            if period_end and signing and signing > period_end:
                continue
            items.append(
                {
                    "id": c.id,
                    "ref_no": c.contract_code,
                    "status": _status_of(c, "status"),
                    "signing_date": _as_str(signing),
                    "total_amount": _as_str(getattr(c, "total_amount", None)),
                    "event_at": _as_str(
                        signing
                        or getattr(c, "effective_date", None)
                        or getattr(c, "created_at", None)
                    ),
                    "summary": f"合同 {c.contract_code}",
                }
            )

        if not items:
            # 无期间过滤时若库中有合同但被期间滤掉，仍算缺失于本期间
            if contracts and (period_start or period_end):
                return _build_result(
                    "contract_signing",
                    status=STATUS_MISSING,
                    items=[],
                    gaps=["会计期间内无合同签署记录"],
                )
            return _build_result(
                "contract_signing",
                status=STATUS_MISSING,
                items=[],
                gaps=["缺少关联销售合同"],
            )

        signed = [
            i for i in items if i.get("status") in SIGNED_CONTRACT_STATUSES
        ]
        if signed:
            return _build_result(
                "contract_signing", status=STATUS_COMPLETE, items=items, gaps=[]
            )
        return _build_result(
            "contract_signing",
            status=STATUS_ABNORMAL,
            items=items,
            gaps=["合同存在但尚未签署/执行"],
        )

    # ----- 3. BOM / 采购 / 入库 -----
    def scan_bom_procurement(
        self,
        project_id: int,
        period_start: Optional[date],
        period_end: Optional[date],
    ) -> Dict[str, Any]:
        from app.models.material import BomHeader
        from app.models.purchase import GoodsReceipt, PurchaseOrder

        items: List[Dict[str, Any]] = []
        gaps: List[str] = []

        boms = self.db.query(BomHeader).filter(BomHeader.project_id == project_id).all()
        for bom in boms:
            items.append(
                {
                    "id": bom.id,
                    "ref_no": getattr(bom, "bom_no", None),
                    "kind": "bom",
                    "status": _status_of(bom, "status"),
                    "event_at": _as_str(
                        getattr(bom, "approved_at", None)
                        or getattr(bom, "created_at", None)
                    ),
                    "summary": f"BOM {getattr(bom, 'bom_no', bom.id)}",
                }
            )

        pos = (
            self.db.query(PurchaseOrder)
            .filter(PurchaseOrder.project_id == project_id)
            .all()
        )
        po_ids: List[int] = []
        for po in pos:
            order_date = getattr(po, "order_date", None)
            if period_start and order_date and order_date < period_start:
                continue
            if period_end and order_date and order_date > period_end:
                continue
            po_ids.append(int(po.id))
            items.append(
                {
                    "id": po.id,
                    "ref_no": getattr(po, "order_no", None),
                    "kind": "purchase_order",
                    "status": _status_of(po, "status"),
                    "event_at": _as_str(
                        order_date or getattr(po, "created_at", None)
                    ),
                    "summary": f"采购单 {getattr(po, 'order_no', po.id)}",
                }
            )

        receipts: Sequence[Any] = []
        if po_ids:
            receipts = (
                self.db.query(GoodsReceipt)
                .filter(GoodsReceipt.order_id.in_(po_ids))
                .all()
            )
        for gr in receipts:
            receipt_date = getattr(gr, "receipt_date", None)
            if period_start and receipt_date and receipt_date < period_start:
                continue
            if period_end and receipt_date and receipt_date > period_end:
                continue
            items.append(
                {
                    "id": gr.id,
                    "ref_no": getattr(gr, "receipt_no", None),
                    "kind": "goods_receipt",
                    "status": _status_of(gr, "status"),
                    "event_at": _as_str(
                        receipt_date
                        or getattr(gr, "warehoused_at", None)
                        or getattr(gr, "created_at", None)
                    ),
                    "summary": f"入库单 {getattr(gr, 'receipt_no', gr.id)}",
                }
            )

        has_bom = any(i.get("kind") == "bom" for i in items)
        has_po = any(i.get("kind") == "purchase_order" for i in items)
        has_gr = any(i.get("kind") == "goods_receipt" for i in items)

        if not has_bom:
            gaps.append("缺少项目 BOM")
        if not has_po:
            gaps.append("缺少采购订单")
        if has_po and not has_gr:
            gaps.append("有采购单但缺少入库凭证")

        if has_bom and has_po and has_gr:
            return _build_result(
                "bom_procurement", status=STATUS_COMPLETE, items=items, gaps=[]
            )
        if items:
            return _build_result(
                "bom_procurement", status=STATUS_ABNORMAL, items=items, gaps=gaps
            )
        return _build_result(
            "bom_procurement",
            status=STATUS_MISSING,
            items=[],
            gaps=gaps or ["缺少 BOM/采购/入库证据"],
        )

    # ----- 4. 领料与工时 -----
    def scan_production_labor(
        self,
        project_id: int,
        period_start: Optional[date],
        period_end: Optional[date],
    ) -> Dict[str, Any]:
        from app.models.production.material import MaterialRequisition
        from app.models.timesheet import Timesheet

        items: List[Dict[str, Any]] = []
        gaps: List[str] = []

        requisitions = (
            self.db.query(MaterialRequisition)
            .filter(MaterialRequisition.project_id == project_id)
            .all()
        )
        for req in requisitions:
            apply_time = getattr(req, "apply_time", None)
            apply_date = (
                apply_time.date()
                if isinstance(apply_time, datetime)
                else apply_time
                if isinstance(apply_time, date)
                else None
            )
            if period_start and apply_date and apply_date < period_start:
                continue
            if period_end and apply_date and apply_date > period_end:
                continue
            items.append(
                {
                    "id": req.id,
                    "ref_no": getattr(req, "requisition_no", None),
                    "kind": "material_requisition",
                    "status": _status_of(req, "status"),
                    "event_at": _as_str(
                        getattr(req, "issued_at", None)
                        or apply_time
                        or getattr(req, "created_at", None)
                    ),
                    "summary": f"领料单 {getattr(req, 'requisition_no', req.id)}",
                }
            )

        timesheets = (
            self.db.query(Timesheet).filter(Timesheet.project_id == project_id).all()
        )
        for ts in timesheets:
            work_date = getattr(ts, "work_date", None)
            if period_start and work_date and work_date < period_start:
                continue
            if period_end and work_date and work_date > period_end:
                continue
            items.append(
                {
                    "id": ts.id,
                    "ref_no": f"TS-{ts.id}",
                    "kind": "timesheet",
                    "status": _status_of(ts, "status"),
                    "hours": _as_str(getattr(ts, "hours", None)),
                    "work_date": _as_str(work_date),
                    "event_at": _as_str(
                        work_date or getattr(ts, "created_at", None)
                    ),
                    "summary": f"工时 {getattr(ts, 'hours', '')}h @ {_as_str(work_date)}",
                }
            )

        issued_req = [
            i
            for i in items
            if i.get("kind") == "material_requisition"
            and i.get("status") in ISSUED_REQUISITION_STATUSES
        ]
        approved_ts = [
            i
            for i in items
            if i.get("kind") == "timesheet"
            and i.get("status") in APPROVED_TIMESHEET_STATUSES
        ]
        has_req = any(i.get("kind") == "material_requisition" for i in items)
        has_ts = any(i.get("kind") == "timesheet" for i in items)

        if not has_req:
            gaps.append("缺少生产领料单")
        elif not issued_req:
            gaps.append("领料单未发放/完成")
        if not has_ts:
            gaps.append("缺少工时归集记录")
        elif not approved_ts:
            gaps.append("工时尚未审批通过")

        if issued_req and approved_ts:
            return _build_result(
                "production_labor", status=STATUS_COMPLETE, items=items, gaps=[]
            )
        if items:
            return _build_result(
                "production_labor", status=STATUS_ABNORMAL, items=items, gaps=gaps
            )
        return _build_result(
            "production_labor",
            status=STATUS_MISSING,
            items=[],
            gaps=gaps or ["缺少领料与工时证据"],
        )

    # ----- 5. 发货/签收 -----
    def scan_delivery_receipt(
        self,
        project_id: int,
        period_start: Optional[date],
        period_end: Optional[date],
    ) -> Dict[str, Any]:
        from app.models.business_support.delivery import DeliveryOrder

        deliveries = (
            self.db.query(DeliveryOrder)
            .filter(DeliveryOrder.project_id == project_id)
            .all()
        )
        items: List[Dict[str, Any]] = []
        for d in deliveries:
            delivery_date = getattr(d, "delivery_date", None)
            if period_start and delivery_date and delivery_date < period_start:
                continue
            if period_end and delivery_date and delivery_date > period_end:
                continue
            items.append(
                {
                    "id": d.id,
                    "ref_no": d.delivery_no,
                    "status": _status_of(d, "delivery_status"),
                    "tracking_no": getattr(d, "tracking_no", None),
                    "receive_date": _as_str(getattr(d, "receive_date", None)),
                    "receiver_phone": getattr(d, "receiver_phone", None),
                    "event_at": _as_str(
                        getattr(d, "receive_date", None)
                        or delivery_date
                        or getattr(d, "ship_date", None)
                        or getattr(d, "created_at", None)
                    ),
                    "summary": f"发货单 {d.delivery_no}",
                }
            )

        if not items:
            return _build_result(
                "delivery_receipt",
                status=STATUS_MISSING,
                items=[],
                gaps=["缺少发货/签收凭证"],
            )

        received = [
            i for i in items if i.get("status") in RECEIVED_DELIVERY_STATUSES
        ]
        signed = [i for i in items if i.get("receive_date")]
        if received or signed:
            return _build_result(
                "delivery_receipt", status=STATUS_COMPLETE, items=items, gaps=[]
            )
        return _build_result(
            "delivery_receipt",
            status=STATUS_ABNORMAL,
            items=items,
            gaps=["发货单存在但尚未签收"],
        )

    # ----- 6. 终验签章 -----
    def scan_final_acceptance(
        self,
        project_id: int,
        period_start: Optional[date],
        period_end: Optional[date],
    ) -> Dict[str, Any]:
        from app.models.acceptance import AcceptanceOrder

        orders = (
            self.db.query(AcceptanceOrder)
            .filter(AcceptanceOrder.project_id == project_id)
            .all()
        )
        items: List[Dict[str, Any]] = []
        for order in orders:
            end_dt = getattr(order, "actual_end_date", None)
            end_date = (
                end_dt.date()
                if isinstance(end_dt, datetime)
                else end_dt
                if isinstance(end_dt, date)
                else None
            )
            if period_start and end_date and end_date < period_start:
                continue
            if period_end and end_date and end_date > period_end:
                continue
            items.append(
                {
                    "id": order.id,
                    "ref_no": order.order_no,
                    "acceptance_type": getattr(order, "acceptance_type", None),
                    "status": _status_of(order, "status"),
                    "overall_result": getattr(order, "overall_result", None),
                    "customer_signed_at": _as_str(
                        getattr(order, "customer_signed_at", None)
                    ),
                    "customer_signature": getattr(order, "customer_signature", None),
                    "report_file_path": getattr(order, "report_file_path", None),
                    "customer_signed_file_path": getattr(
                        order, "customer_signed_file_path", None
                    ),
                    "is_officially_completed": bool(
                        getattr(order, "is_officially_completed", False)
                    ),
                    "event_at": _as_str(
                        getattr(order, "customer_signed_at", None)
                        or end_dt
                        or getattr(order, "created_at", None)
                    ),
                    "summary": (
                        f"{getattr(order, 'acceptance_type', 'ACC')} "
                        f"{order.order_no}"
                    ),
                }
            )

        if not items:
            return _build_result(
                "final_acceptance",
                status=STATUS_MISSING,
                items=[],
                gaps=["缺少验收记录"],
            )

        finals = [
            i
            for i in items
            if str(i.get("acceptance_type") or "").upper() in ("FINAL", "SAT")
        ]
        signed_finals = [
            i
            for i in finals
            if i.get("customer_signed_at")
            or i.get("customer_signed_file_path")
            or i.get("is_officially_completed")
            or (
                str(i.get("overall_result") or "").upper() == "PASSED"
                and str(i.get("status") or "") in PASSED_ACCEPTANCE_STATUSES
            )
        ]
        if signed_finals:
            return _build_result(
                "final_acceptance", status=STATUS_COMPLETE, items=items, gaps=[]
            )
        if finals:
            return _build_result(
                "final_acceptance",
                status=STATUS_ABNORMAL,
                items=items,
                gaps=["终验/SAT 存在但缺少客户签章报告"],
            )
        return _build_result(
            "final_acceptance",
            status=STATUS_ABNORMAL,
            items=items,
            gaps=["仅有 FAT 等非终验记录，缺少终验签章"],
        )

    # ----- 7. 开票与回款 -----
    def scan_invoice_payment(
        self,
        project_id: int,
        period_start: Optional[date],
        period_end: Optional[date],
    ) -> Dict[str, Any]:
        from app.models.project.financial import ProjectPaymentPlan
        from app.models.sales.invoices import Invoice

        items: List[Dict[str, Any]] = []
        gaps: List[str] = []

        invoices = (
            self.db.query(Invoice).filter(Invoice.project_id == project_id).all()
        )
        for inv in invoices:
            issue_date = getattr(inv, "issue_date", None)
            if period_start and issue_date and issue_date < period_start:
                continue
            if period_end and issue_date and issue_date > period_end:
                continue
            items.append(
                {
                    "id": inv.id,
                    "ref_no": inv.invoice_code,
                    "kind": "invoice",
                    "status": _status_of(inv, "status"),
                    "payment_status": getattr(inv, "payment_status", None),
                    "total_amount": _as_str(getattr(inv, "total_amount", None)),
                    "paid_amount": _as_str(getattr(inv, "paid_amount", None)),
                    "paid_date": _as_str(getattr(inv, "paid_date", None)),
                    "buyer_tax_no": getattr(inv, "buyer_tax_no", None),
                    "event_at": _as_str(
                        getattr(inv, "paid_date", None)
                        or issue_date
                        or getattr(inv, "created_at", None)
                    ),
                    "summary": f"发票 {inv.invoice_code}",
                }
            )

        plans = (
            self.db.query(ProjectPaymentPlan)
            .filter(ProjectPaymentPlan.project_id == project_id)
            .all()
        )
        for plan in plans:
            actual_date = getattr(plan, "actual_date", None)
            if period_start and actual_date and actual_date < period_start:
                continue
            if period_end and actual_date and actual_date > period_end:
                continue
            items.append(
                {
                    "id": plan.id,
                    "ref_no": f"PAY-{plan.id}",
                    "kind": "payment_plan",
                    "status": _status_of(plan, "status"),
                    "payment_type": getattr(plan, "payment_type", None),
                    "planned_amount": _as_str(getattr(plan, "planned_amount", None)),
                    "actual_amount": _as_str(getattr(plan, "actual_amount", None)),
                    "actual_date": _as_str(actual_date),
                    "event_at": _as_str(
                        actual_date
                        or getattr(plan, "planned_date", None)
                        or getattr(plan, "created_at", None)
                    ),
                    "summary": (
                        f"回款节点 {getattr(plan, 'payment_type', plan.id)}"
                    ),
                }
            )

        issued = [
            i
            for i in items
            if i.get("kind") == "invoice"
            and i.get("status") in ISSUED_INVOICE_STATUSES
        ]
        paid_inv = [
            i
            for i in items
            if i.get("kind") == "invoice"
            and (
                str(i.get("payment_status") or "").upper() in ("PAID", "PARTIAL")
                or (i.get("paid_amount") and str(i.get("paid_amount")) not in ("0", "0.00", "None"))
                or i.get("paid_date")
            )
        ]
        completed_plans = [
            i
            for i in items
            if i.get("kind") == "payment_plan"
            and str(i.get("status") or "").upper() in ("COMPLETED", "PARTIAL", "INVOICED")
            and i.get("actual_amount")
        ]

        has_invoice = any(i.get("kind") == "invoice" for i in items)
        if not has_invoice:
            gaps.append("缺少开票记录")
        elif not issued:
            gaps.append("发票尚未开具/审批通过")
        if not paid_inv and not completed_plans:
            gaps.append("缺少银行回款匹配记录")

        if issued and (paid_inv or completed_plans):
            return _build_result(
                "invoice_payment", status=STATUS_COMPLETE, items=items, gaps=[]
            )
        if items:
            return _build_result(
                "invoice_payment", status=STATUS_ABNORMAL, items=items, gaps=gaps
            )
        return _build_result(
            "invoice_payment",
            status=STATUS_MISSING,
            items=[],
            gaps=gaps or ["缺少开票与回款证据"],
        )

    # ----- 8. 售后/质保 -----
    def scan_aftersales_warranty(
        self,
        project: Any,
        period_start: Optional[date],
        period_end: Optional[date],
    ) -> Dict[str, Any]:
        from app.models.after_sales import AfterSalesWarranty
        from app.models.service.ticket import ServiceTicket

        project_id = int(project.id)
        items: List[Dict[str, Any]] = []
        gaps: List[str] = []

        warranties = (
            self.db.query(AfterSalesWarranty)
            .filter(AfterSalesWarranty.project_id == project_id)
            .all()
        )
        for w in warranties:
            items.append(
                {
                    "id": w.id,
                    "ref_no": getattr(w, "warranty_no", None),
                    "kind": "warranty",
                    "status": _status_of(w, "status"),
                    "warranty_start": _as_str(getattr(w, "warranty_start", None)),
                    "warranty_end": _as_str(getattr(w, "warranty_end", None)),
                    "event_at": _as_str(
                        getattr(w, "warranty_start", None)
                        or getattr(w, "created_at", None)
                    ),
                    "summary": f"质保 {getattr(w, 'warranty_no', w.id)}",
                }
            )

        # 项目表上的质保字段也算证据
        if getattr(project, "warranty_start_date", None) or getattr(
            project, "warranty_period_months", None
        ):
            items.append(
                {
                    "id": project_id,
                    "ref_no": getattr(project, "project_code", None),
                    "kind": "project_warranty",
                    "status": "ACTIVE",
                    "warranty_start": _as_str(
                        getattr(project, "warranty_start_date", None)
                    ),
                    "warranty_end": _as_str(
                        getattr(project, "warranty_end_date", None)
                    ),
                    "warranty_period_months": getattr(
                        project, "warranty_period_months", None
                    ),
                    "event_at": _as_str(
                        getattr(project, "warranty_start_date", None)
                        or getattr(project, "actual_end_date", None)
                    ),
                    "summary": "项目质保信息",
                }
            )

        tickets = (
            self.db.query(ServiceTicket)
            .filter(ServiceTicket.project_id == project_id)
            .all()
        )
        for t in tickets:
            reported = getattr(t, "reported_time", None) or getattr(
                t, "created_at", None
            )
            reported_date = (
                reported.date()
                if isinstance(reported, datetime)
                else reported
                if isinstance(reported, date)
                else None
            )
            if period_start and reported_date and reported_date < period_start:
                continue
            if period_end and reported_date and reported_date > period_end:
                continue
            items.append(
                {
                    "id": t.id,
                    "ref_no": getattr(t, "ticket_no", None),
                    "kind": "service_ticket",
                    "status": _status_of(t, "status"),
                    "event_at": _as_str(reported),
                    "summary": f"服务工单 {getattr(t, 'ticket_no', t.id)}",
                }
            )

        has_warranty = any(
            i.get("kind") in ("warranty", "project_warranty") for i in items
        )
        if not has_warranty:
            gaps.append("缺少质保起止记录")

        # 售后工单非强制，有质保即完整；无质保但有售后记为异常
        if has_warranty:
            return _build_result(
                "aftersales_warranty", status=STATUS_COMPLETE, items=items, gaps=[]
            )
        if items:
            return _build_result(
                "aftersales_warranty",
                status=STATUS_ABNORMAL,
                items=items,
                gaps=gaps,
            )
        return _build_result(
            "aftersales_warranty",
            status=STATUS_MISSING,
            items=[],
            gaps=gaps or ["缺少售后/质保记录"],
        )
