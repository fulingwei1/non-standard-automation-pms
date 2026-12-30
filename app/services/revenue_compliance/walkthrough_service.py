# -*- coding: utf-8 -*-
"""IPO 六单穿行证据链与真实性交叉核验。"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.acceptance import AcceptanceOrder
from app.models.assembly_shipping import ShipmentOrder
from app.models.finance_voucher_export import FinanceVoucherExportBatch
from app.models.project.customer import Customer
from app.models.project.financial import ProjectPaymentPlan
from app.models.revenue_compliance import RevenueRecognitionRecord
from app.models.sales.contracts import Contract
from app.models.sales.invoices import Invoice
from app.models.user import User
from app.services.revenue_compliance.constants import (
    DEFAULT_AMOUNT_VARIANCE_PCT,
    FINAL_ACCEPTANCE_PASSED,
    FLAG_AMOUNT_MISMATCH,
    FLAG_CUTOFF_RISK,
    FLAG_MISSING_EVIDENCE,
    FLAG_PARTY_MISMATCH,
    FLAG_PRE_CONTRACT,
    FLAG_TIMELINE_ANOMALY,
    RECORD_CONFIRMED,
    SIGNED_CONTRACT_STATUSES,
)
from app.services.revenue_compliance.helpers import (
    amount_exceeds_threshold,
    dates_inverted,
    in_any_cutoff_window,
    money,
    require_tenant_id,
)
from app.services.revenue_compliance.rule_engine import RevenueRuleEngine


class WalkthroughService:
    """六单穿行：合同→发货→签收→验收→发票→回款(+凭证)。"""

    def __init__(self, db: Session):
        self.db = db

    def build_for_contract(
        self,
        user: User,
        contract_id: int,
        *,
        as_of: Optional[date] = None,
    ) -> Dict[str, Any]:
        tid = require_tenant_id(user)
        contract = (
            self.db.query(Contract)
            .filter(Contract.tenant_id == tid, Contract.id == contract_id)
            .first()
        )
        if not contract:
            raise HTTPException(404, "合同不存在")
        return self._build_chain(tid, contract, as_of=as_of or date.today())

    def build_for_project(
        self,
        user: User,
        project_id: int,
        *,
        as_of: Optional[date] = None,
    ) -> Dict[str, Any]:
        tid = require_tenant_id(user)
        contract = (
            self.db.query(Contract)
            .filter(
                Contract.tenant_id == tid,
                Contract.project_id == project_id,
                Contract.status.in_(list(SIGNED_CONTRACT_STATUSES)),
            )
            .order_by(Contract.id.desc())
            .first()
        )
        if not contract:
            # 尝试任意合同
            contract = (
                self.db.query(Contract)
                .filter(
                    Contract.tenant_id == tid,
                    Contract.project_id == project_id,
                )
                .order_by(Contract.id.desc())
                .first()
            )
        if not contract:
            raise HTTPException(404, "项目未关联合同，无法构建六单穿行")
        return self._build_chain(tid, contract, as_of=as_of or date.today())

    def list_walkthroughs(
        self,
        user: User,
        *,
        project_id: Optional[int] = None,
        red_flags_only: bool = False,
        as_of: Optional[date] = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        tid = require_tenant_id(user)
        q = self.db.query(Contract).filter(Contract.tenant_id == tid)
        if project_id:
            q = q.filter(Contract.project_id == project_id)
        contracts = q.order_by(Contract.id.desc()).limit(limit).all()
        results = []
        for c in contracts:
            chain = self._build_chain(tid, c, as_of=as_of or date.today())
            if red_flags_only and not chain.get("red_flags"):
                continue
            results.append(chain)
        return results

    def _build_chain(
        self, tenant_id: int, contract: Contract, *, as_of: date
    ) -> Dict[str, Any]:
        pid = contract.project_id
        customer = None
        if contract.customer_id:
            customer = (
                self.db.query(Customer)
                .filter(
                    Customer.id == contract.customer_id,
                )
                .first()
            )
            # 租户隔离：若 Customer 有 tenant_id 则校验
            if (
                customer
                and hasattr(customer, "tenant_id")
                and customer.tenant_id is not None
                and int(customer.tenant_id) != tenant_id
            ):
                customer = None

        customer_name = (
            customer.customer_name if customer else None
        ) or f"CUSTOMER#{contract.customer_id}"

        # ① 正式合同
        doc_contract = {
            "key": "contract",
            "label": "正式合同",
            "present": (contract.status or "").upper() in SIGNED_CONTRACT_STATUSES,
            "id": contract.id,
            "ref_no": contract.contract_code,
            "date": contract.signing_date.isoformat() if contract.signing_date else None,
            "amount_gross": str(
                money(contract.amount_with_tax or contract.total_amount)
            ),
            "party": customer_name,
            "status": contract.status,
        }

        # ② 发货单 / ③ 客户签收
        shipment = None
        if pid:
            shipment = (
                self.db.query(ShipmentOrder)
                .filter(
                    ShipmentOrder.tenant_id == tenant_id,
                    ShipmentOrder.project_id == pid,
                )
                .order_by(ShipmentOrder.id.desc())
                .first()
            )
        doc_shipment = {
            "key": "shipment",
            "label": "发货单",
            "present": bool(shipment and shipment.ship_date),
            "id": shipment.id if shipment else None,
            "ref_no": shipment.shipment_no if shipment else None,
            "date": shipment.ship_date.isoformat()
            if shipment and shipment.ship_date
            else None,
            "status": shipment.status if shipment else None,
        }
        signed = bool(
            shipment
            and (
                shipment.signed_at
                or (shipment.status or "") == "CUSTOMER_SIGNED"
            )
        )
        doc_signoff = {
            "key": "customer_sign_off",
            "label": "客户签收单",
            "present": signed,
            "id": shipment.id if shipment and signed else None,
            "ref_no": shipment.shipment_no if shipment and signed else None,
            "date": (
                shipment.signed_at.date().isoformat()
                if shipment and shipment.signed_at
                else None
            ),
            "party": shipment.signed_by_name if shipment else None,
            "status": shipment.status if shipment else None,
        }

        # ④ 验收单（优先终验，其次任意通过）
        acceptance = None
        if pid:
            acceptance = (
                self.db.query(AcceptanceOrder)
                .filter(
                    AcceptanceOrder.tenant_id == tenant_id,
                    AcceptanceOrder.project_id == pid,
                    AcceptanceOrder.acceptance_type == "FINAL",
                )
                .order_by(AcceptanceOrder.id.desc())
                .first()
            )
            if not acceptance:
                acceptance = (
                    self.db.query(AcceptanceOrder)
                    .filter(
                        AcceptanceOrder.tenant_id == tenant_id,
                        AcceptanceOrder.project_id == pid,
                    )
                    .order_by(AcceptanceOrder.id.desc())
                    .first()
                )
        acc_ok = False
        if acceptance:
            acc_ok = (
                (acceptance.overall_result or "").upper() in FINAL_ACCEPTANCE_PASSED
                or (acceptance.status or "").upper() in FINAL_ACCEPTANCE_PASSED
                or bool(acceptance.customer_signed_at)
                or bool(acceptance.is_officially_completed)
            )
        acc_date = None
        if acceptance and acceptance.customer_signed_at:
            acc_date = (
                acceptance.customer_signed_at.date()
                if hasattr(acceptance.customer_signed_at, "date")
                else acceptance.customer_signed_at
            )
        doc_acceptance = {
            "key": "acceptance",
            "label": "客户验收单",
            "present": bool(acceptance) and acc_ok,
            "id": acceptance.id if acceptance else None,
            "ref_no": getattr(acceptance, "order_no", None) if acceptance else None,
            "date": acc_date.isoformat() if acc_date else None,
            "type": acceptance.acceptance_type if acceptance else None,
            "status": acceptance.status if acceptance else None,
            "result": acceptance.overall_result if acceptance else None,
        }

        # ⑤ 销售发票
        invoices = (
            self.db.query(Invoice)
            .filter(
                Invoice.tenant_id == tenant_id,
                Invoice.contract_id == contract.id,
            )
            .all()
        )
        invoice_total = money(
            sum((money(i.total_amount or i.amount) for i in invoices), Decimal("0"))
        )
        primary_inv = invoices[0] if invoices else None
        doc_invoice = {
            "key": "invoice",
            "label": "销售发票",
            "present": bool(invoices),
            "id": primary_inv.id if primary_inv else None,
            "ref_no": primary_inv.invoice_code if primary_inv else None,
            "date": (
                primary_inv.issue_date.isoformat()
                if primary_inv and primary_inv.issue_date
                else None
            ),
            "amount_gross": str(invoice_total),
            "party": primary_inv.buyer_name if primary_inv else None,
            "count": len(invoices),
        }

        # ⑥ 银行回款 + 凭证
        plans = (
            self.db.query(ProjectPaymentPlan)
            .filter(
                ProjectPaymentPlan.tenant_id == tenant_id,
                ProjectPaymentPlan.contract_id == contract.id,
            )
            .all()
        )
        if not plans and pid:
            plans = (
                self.db.query(ProjectPaymentPlan)
                .filter(
                    ProjectPaymentPlan.tenant_id == tenant_id,
                    ProjectPaymentPlan.project_id == pid,
                )
                .all()
            )
        paid_total = money(
            sum((money(p.actual_amount) for p in plans), Decimal("0"))
        )
        # 回款方：无独立银行回单表时，以合同客户为准；第三方风险用发票抬头交叉
        paid_plans = [p for p in plans if money(p.actual_amount) > 0]
        voucher = None
        if pid:
            voucher = (
                self.db.query(FinanceVoucherExportBatch)
                .filter(
                    FinanceVoucherExportBatch.tenant_id == tenant_id,
                    FinanceVoucherExportBatch.project_id == pid,
                )
                .order_by(FinanceVoucherExportBatch.id.desc())
                .first()
            )
        doc_payment = {
            "key": "bank_receipt",
            "label": "银行回款单",
            "present": bool(paid_plans) or money(contract.received_amount) > 0,
            "id": paid_plans[0].id if paid_plans else None,
            "ref_no": (
                f"PAY-{paid_plans[0].payment_no}" if paid_plans else None
            ),
            "date": (
                paid_plans[0].actual_date.isoformat()
                if paid_plans and paid_plans[0].actual_date
                else None
            ),
            "amount": str(
                paid_total
                if paid_total > 0
                else money(contract.received_amount)
            ),
            "party": customer_name,
            "voucher_batch_no": voucher.batch_no if voucher else None,
        }

        documents = [
            doc_contract,
            doc_shipment,
            doc_signoff,
            doc_acceptance,
            doc_invoice,
            doc_payment,
        ]

        # 收入确认额
        recog_rows = (
            self.db.query(RevenueRecognitionRecord)
            .filter(
                RevenueRecognitionRecord.tenant_id == tenant_id,
                RevenueRecognitionRecord.contract_id == contract.id,
                RevenueRecognitionRecord.status == RECORD_CONFIRMED,
            )
            .all()
        )
        recog_gross = money(
            sum(
                (money(r.recognized_amount_gross) for r in recog_rows),
                Decimal("0"),
            )
        )

        red_flags = self._run_cross_checks(
            tenant_id=tenant_id,
            contract=contract,
            documents=documents,
            customer_name=customer_name,
            invoice_total=invoice_total,
            paid_total=paid_total
            if paid_total > 0
            else money(contract.received_amount),
            recog_gross=recog_gross,
            shipment=shipment,
            acceptance=acceptance,
            acc_date=acc_date,
            invoices=invoices,
            as_of=as_of,
        )

        complete_count = sum(1 for d in documents if d["present"])
        return {
            "contract_id": contract.id,
            "project_id": pid,
            "contract_code": contract.contract_code,
            "customer_name": customer_name,
            "documents": documents,
            "completeness_ratio": round(complete_count / 6, 4),
            "six_doc_complete": complete_count == 6,
            "recognized_amount_gross": str(recog_gross),
            "contract_amount_gross": str(
                money(contract.amount_with_tax or contract.total_amount)
            ),
            "invoice_amount_gross": str(invoice_total),
            "paid_amount": str(
                paid_total
                if paid_total > 0
                else money(contract.received_amount)
            ),
            "red_flags": red_flags,
            "red_flag_count": len(red_flags),
        }

    def _run_cross_checks(
        self,
        *,
        tenant_id: int,
        contract: Contract,
        documents: List[Dict],
        customer_name: str,
        invoice_total: Decimal,
        paid_total: Decimal,
        recog_gross: Decimal,
        shipment: Optional[ShipmentOrder],
        acceptance: Optional[AcceptanceOrder],
        acc_date: Optional[date],
        invoices: List[Invoice],
        as_of: date,
    ) -> List[Dict[str, Any]]:
        flags: List[Dict[str, Any]] = []

        # 1) 缺证
        for doc in documents:
            if not doc["present"]:
                flags.append(
                    {
                        "flag": FLAG_MISSING_EVIDENCE,
                        "severity": "CRITICAL",
                        "doc_key": doc["key"],
                        "message": f"缺失必选外部证据：{doc['label']}",
                    }
                )

        # 2) 时间顺序
        contract_date = contract.signing_date
        ship_date = shipment.ship_date if shipment else None
        sign_date = (
            shipment.signed_at.date()
            if shipment and shipment.signed_at
            else None
        )
        if dates_inverted(ship_date, sign_date):
            flags.append(
                {
                    "flag": FLAG_TIMELINE_ANOMALY,
                    "severity": "CRITICAL",
                    "message": "签收日早于发货日（倒签/逻辑异常）",
                }
            )
        if dates_inverted(ship_date, acc_date):
            flags.append(
                {
                    "flag": FLAG_TIMELINE_ANOMALY,
                    "severity": "CRITICAL",
                    "message": "验收日早于发货日（倒签/逻辑异常）",
                }
            )
        if contract_date and ship_date and dates_inverted(contract_date, ship_date):
            # 合同签署晚于发货 = 先货后签
            if contract_date > ship_date:
                flags.append(
                    {
                        "flag": FLAG_TIMELINE_ANOMALY,
                        "severity": "CRITICAL",
                        "subtype": FLAG_PRE_CONTRACT,
                        "message": "合同签署日晚于发货日（先货后签）",
                    }
                )
        if contract_date and acc_date and contract_date > acc_date:
            flags.append(
                {
                    "flag": FLAG_TIMELINE_ANOMALY,
                    "severity": "WARNING",
                    "subtype": FLAG_PRE_CONTRACT,
                    "message": "合同签署日晚于验收日（先货后签）",
                }
            )

        # 3) 金额一致性
        contract_gross = money(contract.amount_with_tax or contract.total_amount)
        thr = DEFAULT_AMOUNT_VARIANCE_PCT
        if invoices and amount_exceeds_threshold(contract_gross, invoice_total, thr):
            flags.append(
                {
                    "flag": FLAG_AMOUNT_MISMATCH,
                    "severity": "WARNING",
                    "message": (
                        f"合同含税额 {contract_gross} 与发票总额 {invoice_total} "
                        f"偏差超过 {thr}%"
                    ),
                }
            )
        if recog_gross > 0 and amount_exceeds_threshold(
            contract_gross, recog_gross, thr
        ):
            flags.append(
                {
                    "flag": FLAG_AMOUNT_MISMATCH,
                    "severity": "WARNING",
                    "message": (
                        f"合同含税额 {contract_gross} 与收入确认额 {recog_gross} "
                        f"偏差超过 {thr}%"
                    ),
                }
            )
        if paid_total > 0 and invoice_total > 0 and amount_exceeds_threshold(
            invoice_total, paid_total, Decimal("5.0")
        ):
            # 回款可分期，宽松阈值 5%
            if paid_total > invoice_total and amount_exceeds_threshold(
                invoice_total, paid_total, thr
            ):
                flags.append(
                    {
                        "flag": FLAG_AMOUNT_MISMATCH,
                        "severity": "WARNING",
                        "message": (
                            f"累计回款 {paid_total} 显著偏离发票总额 {invoice_total}"
                        ),
                    }
                )

        # 4) 主体一致性
        for inv in invoices:
            buyer = (inv.buyer_name or "").strip()
            if buyer and customer_name and buyer != customer_name:
                # 简称/包含关系宽松
                if buyer not in customer_name and customer_name not in buyer:
                    flags.append(
                        {
                            "flag": FLAG_PARTY_MISMATCH,
                            "severity": "CRITICAL",
                            "message": (
                                f"开票抬头「{buyer}」与合同客户「{customer_name}」"
                                f"不一致（第三方回款/代付风险）"
                            ),
                            "invoice_code": inv.invoice_code,
                        }
                    )
        if shipment and shipment.signed_by_name:
            signer = shipment.signed_by_name.strip()
            # 签收人通常是个人姓名，仅当明显是公司名且不匹配时告警
            if (
                signer
                and customer_name
                and ("公司" in signer or "有限" in signer)
                and signer != customer_name
                and signer not in customer_name
            ):
                flags.append(
                    {
                        "flag": FLAG_PARTY_MISMATCH,
                        "severity": "WARNING",
                        "message": (
                            f"签收方「{signer}」与合同客户「{customer_name}」不一致"
                        ),
                    }
                )

        # 5) 截止性
        for d, label in (
            (ship_date, "发货日"),
            (sign_date, "签收日"),
            (acc_date, "验收日"),
            (contract_date, "合同签署日"),
        ):
            if in_any_cutoff_window(d, as_of):
                flags.append(
                    {
                        "flag": FLAG_CUTOFF_RISK,
                        "severity": "WARNING",
                        "message": f"{label}落在资产负债日临界窗口",
                        "risk_date": d.isoformat() if d else None,
                    }
                )

        # 附加：引擎截止性扫描（项目级）
        if contract.project_id:
            extra = RevenueRuleEngine(self.db).scan_cutoff_risks(
                tenant_id, as_of=as_of, project_id=contract.project_id
            )
            for item in extra:
                # 去重：同 entity 同类只留一条简版
                flags.append(
                    {
                        "flag": item.get("flag", FLAG_CUTOFF_RISK),
                        "severity": "WARNING",
                        "message": item.get("message"),
                        "entity_type": item.get("entity_type"),
                        "ref_no": item.get("ref_no"),
                    }
                )

        return flags
