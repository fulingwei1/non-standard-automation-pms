# -*- coding: utf-8 -*-
"""
关联方及关联交易管控服务

覆盖：关联方认定、公允性偏差门禁、分级审批/回避表决、
资金占用红线阻断、母子公司往来对账、审计导出。
"""

from __future__ import annotations

import csv
import io
import json
from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.models.related_party_control import (
    FundOccupationAlert,
    IntercompanyFundLedger,
    RelatedParty,
    RelatedPartyAuditLog,
    RelatedPartyControlConfig,
    RelatedPartyReview,
    RelatedPartyTransaction,
)

DEFAULT_VARIANCE_PCT = Decimal("10")
DEFAULT_MATERIAL_AMOUNT = Decimal("1000000")
DEFAULT_BOARD_AMOUNT = Decimal("5000000")
DEFAULT_SHAREHOLDERS_AMOUNT = Decimal("30000000")

NON_OPERATING_NATURES = {"资金拆借", "代收代付", "统借统还"}
OPERATING_NATURES = {"内部采购", "内部销售", "费用分摊"}

RELATION_TYPES = {
    "控股股东",
    "实控人",
    "董监高及近亲属",
    "控制或参股企业",
    "母子公司",
    "其他",
}

TRANSACTION_TYPES = {
    "关联销售",
    "关联采购",
    "关联租赁",
    "关联担保",
    "费用代付分摊",
    "关联拆借",
}


class RelatedPartyControlService:
    """关联方管控领域服务（强制 tenant_id 隔离）"""

    def __init__(self, db: Session, tenant_id: int, actor_id: Optional[int] = None):
        if tenant_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="缺少租户上下文，无法执行关联方管控操作",
            )
        self.db = db
        self.tenant_id = tenant_id
        self.actor_id = actor_id

    # ---------- config ----------

    def get_or_create_config(self) -> RelatedPartyControlConfig:
        cfg = (
            self.db.query(RelatedPartyControlConfig)
            .filter(RelatedPartyControlConfig.tenant_id == self.tenant_id)
            .first()
        )
        if cfg:
            return cfg
        cfg = RelatedPartyControlConfig(
            tenant_id=self.tenant_id,
            price_variance_threshold_pct=DEFAULT_VARIANCE_PCT,
            material_amount_threshold=DEFAULT_MATERIAL_AMOUNT,
            board_amount_threshold=DEFAULT_BOARD_AMOUNT,
            shareholders_amount_threshold=DEFAULT_SHAREHOLDERS_AMOUNT,
        )
        self.db.add(cfg)
        self.db.commit()
        self.db.refresh(cfg)
        return cfg

    def update_config(self, data: Dict[str, Any]) -> RelatedPartyControlConfig:
        cfg = self.get_or_create_config()
        for key in (
            "price_variance_threshold_pct",
            "material_amount_threshold",
            "board_amount_threshold",
            "shareholders_amount_threshold",
        ):
            if key in data and data[key] is not None:
                setattr(cfg, key, data[key])
        self.db.commit()
        self.db.refresh(cfg)
        return cfg

    # ---------- related parties ----------

    def _snapshot(self, party: RelatedParty) -> str:
        return json.dumps(
            {
                "id": party.id,
                "party_name": party.party_name,
                "unified_social_credit_code": party.unified_social_credit_code,
                "relation_type": party.relation_type,
                "recognition_date": str(party.recognition_date),
                "status": party.status,
                "penetration_note": party.penetration_note,
                "mapped_customer_id": party.mapped_customer_id,
                "mapped_supplier_id": party.mapped_supplier_id,
                "is_controlling_shareholder": party.is_controlling_shareholder,
            },
            ensure_ascii=False,
        )

    def _write_audit(
        self,
        party_id: Optional[int],
        action: str,
        before: Optional[str],
        after: Optional[str],
        note: Optional[str] = None,
    ) -> None:
        log = RelatedPartyAuditLog(
            tenant_id=self.tenant_id,
            related_party_id=party_id,
            actor_id=self.actor_id,
            action=action,
            before_snapshot=before,
            after_snapshot=after,
            note=note,
        )
        self.db.add(log)

    def create_related_party(self, data: Dict[str, Any]) -> RelatedParty:
        if data.get("relation_type") not in RELATION_TYPES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"无效关联关系类型，允许值: {sorted(RELATION_TYPES)}",
            )
        party = RelatedParty(tenant_id=self.tenant_id, **data)
        self.db.add(party)
        self.db.flush()
        self._write_audit(party.id, "CREATE", None, self._snapshot(party))
        self.db.commit()
        self.db.refresh(party)
        return party

    def update_related_party(self, party_id: int, data: Dict[str, Any]) -> RelatedParty:
        party = self.get_related_party(party_id)
        before = self._snapshot(party)
        if "relation_type" in data and data["relation_type"] is not None:
            if data["relation_type"] not in RELATION_TYPES:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"无效关联关系类型，允许值: {sorted(RELATION_TYPES)}",
                )
        for key, value in data.items():
            if value is not None:
                setattr(party, key, value)
        self._write_audit(party.id, "UPDATE", before, self._snapshot(party))
        self.db.commit()
        self.db.refresh(party)
        return party

    def get_related_party(self, party_id: int) -> RelatedParty:
        party = (
            self.db.query(RelatedParty)
            .filter(
                RelatedParty.id == party_id,
                RelatedParty.tenant_id == self.tenant_id,
            )
            .first()
        )
        if not party:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="关联方不存在"
            )
        return party

    def list_related_parties(
        self,
        keyword: Optional[str],
        status_filter: Optional[str],
        offset: int,
        limit: int,
    ) -> Tuple[List[RelatedParty], int]:
        query = self.db.query(RelatedParty).filter(
            RelatedParty.tenant_id == self.tenant_id
        )
        if status_filter:
            query = query.filter(RelatedParty.status == status_filter)
        query = apply_keyword_filter(
            query,
            RelatedParty,
            keyword,
            ["party_name", "unified_social_credit_code", "relation_type"],
        )
        total = query.count()
        items = apply_pagination(
            query.order_by(RelatedParty.id.desc()), offset, limit
        ).all()
        return items, total

    def create_review(self, data: Dict[str, Any]) -> RelatedPartyReview:
        self.get_related_party(data["related_party_id"])
        review = RelatedPartyReview(
            tenant_id=self.tenant_id,
            reviewer_id=self.actor_id,
            **data,
        )
        self.db.add(review)
        self.db.commit()
        self.db.refresh(review)
        return review

    def list_reviews(
        self, related_party_id: Optional[int], offset: int, limit: int
    ) -> Tuple[List[RelatedPartyReview], int]:
        query = self.db.query(RelatedPartyReview).filter(
            RelatedPartyReview.tenant_id == self.tenant_id
        )
        if related_party_id:
            query = query.filter(
                RelatedPartyReview.related_party_id == related_party_id
            )
        total = query.count()
        items = apply_pagination(
            query.order_by(RelatedPartyReview.id.desc()), offset, limit
        ).all()
        return items, total

    def list_audit_logs(
        self, related_party_id: Optional[int], offset: int, limit: int
    ) -> Tuple[List[RelatedPartyAuditLog], int]:
        query = self.db.query(RelatedPartyAuditLog).filter(
            RelatedPartyAuditLog.tenant_id == self.tenant_id
        )
        if related_party_id:
            query = query.filter(
                RelatedPartyAuditLog.related_party_id == related_party_id
            )
        total = query.count()
        items = apply_pagination(
            query.order_by(RelatedPartyAuditLog.id.desc()), offset, limit
        ).all()
        return items, total

    # ---------- transactions / fairness gate ----------

    def _calc_variance_pct(
        self, amount_tax_excl: Decimal, comparable_avg_price: Optional[Decimal]
    ) -> Optional[Decimal]:
        if comparable_avg_price is None or comparable_avg_price == 0:
            return None
        return (
            (amount_tax_excl - comparable_avg_price) / comparable_avg_price * Decimal("100")
        ).quantize(Decimal("0.0001"))

    def _determine_approval_level(
        self,
        amount: Decimal,
        variance_pct: Optional[Decimal],
        cfg: RelatedPartyControlConfig,
    ) -> Tuple[bool, str]:
        threshold = Decimal(str(cfg.price_variance_threshold_pct))
        variance_hit = (
            variance_pct is not None and abs(variance_pct) > threshold
        )
        material_hit = amount >= Decimal(str(cfg.material_amount_threshold))
        if not variance_hit and not material_hit:
            return False, "NONE"
        if amount >= Decimal(str(cfg.shareholders_amount_threshold)):
            return True, "SHAREHOLDERS"
        if amount >= Decimal(str(cfg.board_amount_threshold)):
            return True, "BOARD"
        return True, "CFO"

    def create_transaction(self, data: Dict[str, Any]) -> RelatedPartyTransaction:
        if data.get("transaction_type") not in TRANSACTION_TYPES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"无效交易类型，允许值: {sorted(TRANSACTION_TYPES)}",
            )
        party = self.get_related_party(data["related_party_id"])
        if party.status != "ACTIVE":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="关联方已失效，不可新增关联交易",
            )
        cfg = self.get_or_create_config()
        amount_excl = Decimal(str(data["amount_tax_excl"]))
        comparable = data.get("comparable_avg_price")
        comparable_dec = Decimal(str(comparable)) if comparable is not None else None
        variance = self._calc_variance_pct(amount_excl, comparable_dec)
        requires, level = self._determine_approval_level(amount_excl, variance, cfg)

        txn = RelatedPartyTransaction(
            tenant_id=self.tenant_id,
            related_party_id=data["related_party_id"],
            transaction_type=data["transaction_type"],
            contract_no=data.get("contract_no"),
            amount_tax_incl=Decimal(str(data["amount_tax_incl"])),
            amount_tax_excl=amount_excl,
            pricing_basis=data["pricing_basis"],
            comparable_avg_price=comparable_dec,
            price_variance_pct=variance,
            transaction_date=data["transaction_date"],
            status="PENDING_APPROVAL" if requires else "DRAFT",
            approval_level=level,
            requires_graded_approval=requires,
            approval_passed=False,
            settled=False,
            remark=data.get("remark"),
        )
        self.db.add(txn)
        self.db.commit()
        self.db.refresh(txn)
        return txn

    def get_transaction(self, txn_id: int) -> RelatedPartyTransaction:
        txn = (
            self.db.query(RelatedPartyTransaction)
            .filter(
                RelatedPartyTransaction.id == txn_id,
                RelatedPartyTransaction.tenant_id == self.tenant_id,
            )
            .first()
        )
        if not txn:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="关联交易不存在"
            )
        return txn

    def list_transactions(
        self,
        keyword: Optional[str],
        status_filter: Optional[str],
        offset: int,
        limit: int,
    ) -> Tuple[List[RelatedPartyTransaction], int]:
        query = self.db.query(RelatedPartyTransaction).filter(
            RelatedPartyTransaction.tenant_id == self.tenant_id
        )
        if status_filter:
            query = query.filter(RelatedPartyTransaction.status == status_filter)
        query = apply_keyword_filter(
            query,
            RelatedPartyTransaction,
            keyword,
            ["contract_no", "transaction_type", "pricing_basis"],
        )
        total = query.count()
        items = apply_pagination(
            query.order_by(RelatedPartyTransaction.id.desc()), offset, limit
        ).all()
        return items, total

    def approve_transaction(
        self,
        txn_id: int,
        approval_passed: bool,
        recused_approvers: Optional[List[Dict[str, Any]]] = None,
        note: Optional[str] = None,
    ) -> RelatedPartyTransaction:
        txn = self.get_transaction(txn_id)
        if txn.status in ("SETTLED", "BLOCKED"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"当前状态 {txn.status} 不可审批",
            )
        if txn.requires_graded_approval and not recused_approvers:
            # 分级审批必须显式记录回避表决（可为空列表表示已核查无人需回避）
            if recused_approvers is None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="分级审批必须提交回避表决记录 recused_approvers（可为空数组）",
                )
        txn.recused_approvers = json.dumps(
            recused_approvers if recused_approvers is not None else [],
            ensure_ascii=False,
        )
        if approval_passed:
            if txn.requires_graded_approval and txn.approval_level == "NONE":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="需要分级审批的交易缺少审批层级标记",
                )
            txn.approval_passed = True
            txn.status = "APPROVED"
        else:
            txn.approval_passed = False
            txn.status = "REJECTED"
        if note:
            txn.remark = (txn.remark or "") + f"\n[审批]{note}"
        self.db.commit()
        self.db.refresh(txn)
        return txn

    def settle_transaction(self, txn_id: int) -> RelatedPartyTransaction:
        txn = self.get_transaction(txn_id)
        if txn.requires_graded_approval and not txn.approval_passed:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="未通过分级审批的关联交易不得结算（硬控制）",
            )
        if txn.status != "APPROVED" and txn.requires_graded_approval:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="关联交易未处于 APPROVED 状态，不得结算",
            )
        if txn.status not in ("APPROVED", "DRAFT"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"当前状态 {txn.status} 不可结算",
            )
        if txn.requires_graded_approval and txn.status != "APPROVED":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="强制分级审批交易必须先 APPROVED",
            )
        txn.settled = True
        txn.status = "SETTLED"
        self.db.commit()
        self.db.refresh(txn)
        return txn

    def mark_approved_without_gate(self, txn_id: int) -> None:
        """测试/内部用：直接尝试标 APPROVED，会触发门禁检查。"""
        txn = self.get_transaction(txn_id)
        if txn.requires_graded_approval and not txn.approval_passed:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="偏差率超阈值或达到重要金额门槛时，未审批通过不得标记为 APPROVED",
            )
        txn.status = "APPROVED"
        txn.approval_passed = True
        self.db.commit()

    def disclosure_summary(
        self,
        total_sales: Optional[Decimal] = None,
        total_purchase: Optional[Decimal] = None,
    ) -> List[Dict[str, Any]]:
        txns = (
            self.db.query(RelatedPartyTransaction)
            .filter(
                RelatedPartyTransaction.tenant_id == self.tenant_id,
                RelatedPartyTransaction.status.in_(["APPROVED", "SETTLED"]),
            )
            .all()
        )
        by_party: Dict[int, Dict[str, Any]] = {}
        by_type: Dict[str, Dict[str, Any]] = {}
        for txn in txns:
            party = self.get_related_party(txn.related_party_id)
            amount = Decimal(str(txn.amount_tax_excl))
            party_bucket = by_party.setdefault(
                txn.related_party_id,
                {
                    "key": f"party:{txn.related_party_id}",
                    "related_party_name": party.party_name,
                    "transaction_type": None,
                    "total_amount": Decimal("0"),
                    "count": 0,
                    "ratio_pct": None,
                },
            )
            party_bucket["total_amount"] += amount
            party_bucket["count"] += 1

            type_bucket = by_type.setdefault(
                txn.transaction_type,
                {
                    "key": f"type:{txn.transaction_type}",
                    "related_party_name": None,
                    "transaction_type": txn.transaction_type,
                    "total_amount": Decimal("0"),
                    "count": 0,
                    "ratio_pct": None,
                },
            )
            type_bucket["total_amount"] += amount
            type_bucket["count"] += 1

        results = list(by_party.values()) + list(by_type.values())
        for item in results:
            base = None
            t = item.get("transaction_type")
            if t == "关联销售" and total_sales:
                base = total_sales
            elif t == "关联采购" and total_purchase:
                base = total_purchase
            if base and base > 0:
                item["ratio_pct"] = (
                    item["total_amount"] / base * Decimal("100")
                ).quantize(Decimal("0.01"))
        return results

    # ---------- intercompany fund / red line ----------

    def _is_fund_occupation(
        self,
        business_nature: str,
        is_non_operating: bool,
        related_party_id: Optional[int],
    ) -> Tuple[bool, str]:
        """判定是否构成非经营性关联方资金占用红线。"""
        if is_non_operating:
            return True, "显式标记为非经营性资金占用"
        if business_nature in NON_OPERATING_NATURES:
            if related_party_id:
                party = self.get_related_party(related_party_id)
                if party.is_controlling_shareholder or party.relation_type in (
                    "控股股东",
                    "实控人",
                ):
                    return True, (
                        f"控股股东/实控人关联方发生{business_nature}，"
                        "构成非经营性资金占用"
                    )
            if business_nature == "资金拆借":
                return True, "关联方资金拆借无充分商业实质，触发红线"
            if business_nature == "代收代付":
                return True, "无商业实质代付触发资金占用红线"
        return False, ""

    def _create_occupation_alert(
        self,
        message: str,
        alert_type: str,
        ledger_id: Optional[int] = None,
        related_party_id: Optional[int] = None,
    ) -> FundOccupationAlert:
        alert = FundOccupationAlert(
            tenant_id=self.tenant_id,
            ledger_id=ledger_id,
            related_party_id=related_party_id,
            alert_level="CRITICAL",
            alert_type=alert_type,
            message=message,
            blocked=True,
            acknowledged=False,
            actor_id=self.actor_id,
        )
        self.db.add(alert)
        return alert

    def create_fund_ledger(self, data: Dict[str, Any]) -> IntercompanyFundLedger:
        amount = Decimal(str(data["amount"]))
        settled = Decimal(str(data.get("settled_amount") or 0))
        if settled > amount:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="已清偿额不能大于发生额",
            )
        balance = amount - settled
        is_occ, reason = self._is_fund_occupation(
            data["business_nature"],
            bool(data.get("is_non_operating")),
            data.get("related_party_id"),
        )
        if is_occ:
            self._create_occupation_alert(
                message=f"红线阻断：禁止创建非经营性关联方资金占用。原因：{reason}",
                alert_type="FUND_OCCUPATION_CREATE_BLOCK",
                related_party_id=data.get("related_party_id"),
            )
            self.db.commit()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "资金占用红线拦截：非经营性关联方资金占用"
                    f"（控股股东/实控人拆借或无商业实质代付）禁止创建。{reason}"
                ),
            )

        status_value = "OPEN"
        if balance == 0:
            status_value = "CLEARED"
        elif settled > 0:
            status_value = "PARTIAL"
        end_date = data.get("end_date")
        overdue = bool(end_date and balance > 0 and end_date < date.today())
        if overdue:
            status_value = "OVERDUE"

        ledger = IntercompanyFundLedger(
            tenant_id=self.tenant_id,
            from_entity=data["from_entity"],
            to_entity=data["to_entity"],
            business_nature=data["business_nature"],
            amount=amount,
            settled_amount=settled,
            balance=balance,
            start_date=data["start_date"],
            end_date=end_date,
            interest_rate_note=data.get("interest_rate_note"),
            contract_attachment=data.get("contract_attachment"),
            related_party_id=data.get("related_party_id"),
            is_non_operating=False,
            status=status_value,
            remark=data.get("remark"),
        )
        self.db.add(ledger)
        self.db.flush()
        if overdue:
            self._create_occupation_alert(
                message=(
                    f"超期未清偿往来标红：{ledger.from_entity}->{ledger.to_entity} "
                    f"余额 {ledger.balance}，约定清偿日 {ledger.end_date}"
                ),
                alert_type="OVERDUE_BALANCE",
                ledger_id=ledger.id,
                related_party_id=ledger.related_party_id,
            )
        self.db.commit()
        self.db.refresh(ledger)
        return ledger

    def get_fund_ledger(self, ledger_id: int) -> IntercompanyFundLedger:
        ledger = (
            self.db.query(IntercompanyFundLedger)
            .filter(
                IntercompanyFundLedger.id == ledger_id,
                IntercompanyFundLedger.tenant_id == self.tenant_id,
            )
            .first()
        )
        if not ledger:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="资金往来台账不存在"
            )
        return ledger

    def list_fund_ledgers(
        self,
        keyword: Optional[str],
        status_filter: Optional[str],
        offset: int,
        limit: int,
    ) -> Tuple[List[IntercompanyFundLedger], int]:
        self.refresh_overdue_flags()
        query = self.db.query(IntercompanyFundLedger).filter(
            IntercompanyFundLedger.tenant_id == self.tenant_id
        )
        if status_filter:
            query = query.filter(IntercompanyFundLedger.status == status_filter)
        query = apply_keyword_filter(
            query,
            IntercompanyFundLedger,
            keyword,
            ["from_entity", "to_entity", "business_nature"],
        )
        total = query.count()
        items = apply_pagination(
            query.order_by(IntercompanyFundLedger.id.desc()), offset, limit
        ).all()
        return items, total

    def refresh_overdue_flags(self) -> int:
        """超期未清偿往来自动标红预警。"""
        today = date.today()
        ledgers = (
            self.db.query(IntercompanyFundLedger)
            .filter(
                IntercompanyFundLedger.tenant_id == self.tenant_id,
                IntercompanyFundLedger.balance > 0,
                IntercompanyFundLedger.end_date.isnot(None),
                IntercompanyFundLedger.end_date < today,
                IntercompanyFundLedger.status != "BLOCKED",
            )
            .all()
        )
        count = 0
        for ledger in ledgers:
            if ledger.status != "OVERDUE":
                ledger.status = "OVERDUE"
                self._create_occupation_alert(
                    message=(
                        f"超期未清偿往来标红：{ledger.from_entity}->{ledger.to_entity} "
                        f"余额 {ledger.balance}，约定清偿日 {ledger.end_date}"
                    ),
                    alert_type="OVERDUE_BALANCE",
                    ledger_id=ledger.id,
                    related_party_id=ledger.related_party_id,
                )
                count += 1
        if count:
            self.db.commit()
        return count

    def settle_fund_ledger(
        self, ledger_id: int, settle_amount: Decimal, note: Optional[str] = None
    ) -> IntercompanyFundLedger:
        ledger = self.get_fund_ledger(ledger_id)
        if ledger.status == "BLOCKED":
            self._create_occupation_alert(
                message=f"红线阻断：禁止放行已阻断的资金占用台账#{ledger_id}",
                alert_type="FUND_OCCUPATION_RELEASE_BLOCK",
                ledger_id=ledger.id,
                related_party_id=ledger.related_party_id,
            )
            self.db.commit()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="资金占用红线拦截：已阻断台账禁止放行/清偿操作",
            )
        amount = Decimal(str(settle_amount))
        if amount <= 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="清偿金额必须大于0"
            )
        new_settled = Decimal(str(ledger.settled_amount)) + amount
        if new_settled > Decimal(str(ledger.amount)):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="累计清偿额不能超过发生额",
            )
        ledger.settled_amount = new_settled
        ledger.balance = Decimal(str(ledger.amount)) - new_settled
        if ledger.balance == 0:
            ledger.status = "CLEARED"
        else:
            ledger.status = "PARTIAL"
            if ledger.end_date and ledger.end_date < date.today():
                ledger.status = "OVERDUE"
        if note:
            ledger.remark = (ledger.remark or "") + f"\n[清偿]{note}"
        self.db.commit()
        self.db.refresh(ledger)
        return ledger

    def list_alerts(
        self, offset: int, limit: int
    ) -> Tuple[List[FundOccupationAlert], int]:
        query = self.db.query(FundOccupationAlert).filter(
            FundOccupationAlert.tenant_id == self.tenant_id
        )
        total = query.count()
        items = apply_pagination(
            query.order_by(FundOccupationAlert.id.desc()), offset, limit
        ).all()
        return items, total

    # ---------- exports ----------

    def export_related_parties(self, fmt: str = "json") -> Tuple[str, str]:
        parties = (
            self.db.query(RelatedParty)
            .filter(RelatedParty.tenant_id == self.tenant_id)
            .order_by(RelatedParty.id)
            .all()
        )
        rows = [
            {
                "id": p.id,
                "party_name": p.party_name,
                "unified_social_credit_code": p.unified_social_credit_code,
                "relation_type": p.relation_type,
                "recognition_date": str(p.recognition_date),
                "status": p.status,
                "penetration_note": p.penetration_note,
                "mapped_customer_id": p.mapped_customer_id,
                "mapped_supplier_id": p.mapped_supplier_id,
                "is_controlling_shareholder": p.is_controlling_shareholder,
            }
            for p in parties
        ]
        return self._format_export(rows, fmt, "related_parties")

    def export_fairness_table(self, fmt: str = "json") -> Tuple[str, str]:
        txns = (
            self.db.query(RelatedPartyTransaction)
            .filter(RelatedPartyTransaction.tenant_id == self.tenant_id)
            .order_by(RelatedPartyTransaction.id)
            .all()
        )
        rows = []
        for t in txns:
            party = (
                self.db.query(RelatedParty)
                .filter(RelatedParty.id == t.related_party_id)
                .first()
            )
            rows.append(
                {
                    "id": t.id,
                    "related_party_name": party.party_name if party else None,
                    "transaction_type": t.transaction_type,
                    "contract_no": t.contract_no,
                    "amount_tax_excl": str(t.amount_tax_excl),
                    "pricing_basis": t.pricing_basis,
                    "comparable_avg_price": str(t.comparable_avg_price)
                    if t.comparable_avg_price is not None
                    else None,
                    "price_variance_pct": str(t.price_variance_pct)
                    if t.price_variance_pct is not None
                    else None,
                    "approval_level": t.approval_level,
                    "requires_graded_approval": t.requires_graded_approval,
                    "status": t.status,
                    "recused_approvers": t.recused_approvers,
                }
            )
        return self._format_export(rows, fmt, "related_party_fairness")

    def export_fund_ledgers(self, fmt: str = "json") -> Tuple[str, str]:
        self.refresh_overdue_flags()
        ledgers = (
            self.db.query(IntercompanyFundLedger)
            .filter(IntercompanyFundLedger.tenant_id == self.tenant_id)
            .order_by(IntercompanyFundLedger.id)
            .all()
        )
        rows = [
            {
                "id": l.id,
                "from_entity": l.from_entity,
                "to_entity": l.to_entity,
                "business_nature": l.business_nature,
                "amount": str(l.amount),
                "settled_amount": str(l.settled_amount),
                "balance": str(l.balance),
                "start_date": str(l.start_date),
                "end_date": str(l.end_date) if l.end_date else None,
                "status": l.status,
                "interest_rate_note": l.interest_rate_note,
            }
            for l in ledgers
        ]
        return self._format_export(rows, fmt, "intercompany_fund_ledgers")

    def _format_export(
        self, rows: List[Dict[str, Any]], fmt: str, basename: str
    ) -> Tuple[str, str]:
        fmt = (fmt or "json").lower()
        if fmt == "csv":
            if not rows:
                return "", f"{basename}.csv"
            buf = io.StringIO()
            writer = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)
            return buf.getvalue(), f"{basename}.csv"
        return json.dumps(rows, ensure_ascii=False, indent=2), f"{basename}.json"
