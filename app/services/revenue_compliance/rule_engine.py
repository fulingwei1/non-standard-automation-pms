# -*- coding: utf-8 -*-
"""多条件收入确认规则引擎（CAS 14）与前置硬校验。"""

from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.models.acceptance import AcceptanceOrder
from app.models.assembly_shipping import ShipmentOrder
from app.models.revenue_compliance import (
    PreContractStockingRecord,
    RevenueRecognitionRecord,
    RevenueRecognitionRule,
)
from app.models.sales.contracts import Contract
from app.models.user import User
from app.utils.number_generator import generate_sequential_no
from app.services.revenue_compliance.constants import (
    CUSTOMER_SIGNED_STATUS,
    FINAL_ACCEPTANCE_PASSED,
    FLAG_CUTOFF_RISK,
    MODE_CUSTOMER_SIGN_OFF,
    MODE_FINAL_ACCEPTANCE,
    MODE_MILESTONE,
    MODE_OVER_TIME,
    RECOGNITION_MODES,
    RECORD_BLOCKED,
    RECORD_CONFIRMED,
    RECORD_DRAFT,
    RECORD_NO_PREFIX,
    RULE_NO_PREFIX,
    SIGNED_CONTRACT_STATUSES,
)
from app.services.revenue_compliance.helpers import (
    dates_inverted,
    in_any_cutoff_window,
    money,
    parse_milestone_splits,
    require_tenant_id,
    validate_milestone_splits,
)


class RevenueRuleEngine:
    """收入确认规则配置与确认台账。"""

    def __init__(self, db: Session):
        self.db = db

    # ---------- 规则 CRUD ----------

    def list_rules(
        self,
        user: User,
        pagination,
        keyword: Optional[str] = None,
        recognition_mode: Optional[str] = None,
        contract_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        tid = require_tenant_id(user)
        q = self.db.query(RevenueRecognitionRule).filter(
            RevenueRecognitionRule.tenant_id == tid
        )
        if recognition_mode:
            q = q.filter(RevenueRecognitionRule.recognition_mode == recognition_mode)
        if contract_id is not None:
            q = q.filter(RevenueRecognitionRule.contract_id == contract_id)
        if keyword:
            q = apply_keyword_filter(
                q,
                RevenueRecognitionRule,
                keyword,
                ["rule_no", "business_type", "remark"],
            )
        total = q.count()
        items = apply_pagination(q.order_by(RevenueRecognitionRule.id.desc()), pagination.offset, pagination.limit).all()
        return {
            "items": items,
            "total": total,
            "page": pagination.page,
            "page_size": pagination.page_size,
            "pages": (total + pagination.page_size - 1) // pagination.page_size if pagination.page_size else 0,
        }

    def upsert_rule(self, user: User, payload: Dict[str, Any]) -> RevenueRecognitionRule:
        tid = require_tenant_id(user)
        mode = payload.get("recognition_mode") or MODE_FINAL_ACCEPTANCE
        if mode not in RECOGNITION_MODES:
            raise HTTPException(400, f"不支持的确认模式: {mode}")

        splits_raw = payload.get("milestone_splits_json")
        if mode == MODE_MILESTONE:
            splits = splits_raw
            if isinstance(splits, list):
                splits_json = json.dumps(splits, ensure_ascii=False)
            else:
                splits_json = splits_raw or "[]"
            ok, msg = validate_milestone_splits(parse_milestone_splits(splits_json))
            if not ok:
                raise HTTPException(400, msg)
        else:
            splits_json = (
                json.dumps(splits_raw, ensure_ascii=False)
                if isinstance(splits_raw, list)
                else splits_raw
            )

        rule_id = payload.get("id")
        if rule_id:
            row = (
                self.db.query(RevenueRecognitionRule)
                .filter(
                    RevenueRecognitionRule.tenant_id == tid,
                    RevenueRecognitionRule.id == rule_id,
                )
                .first()
            )
            if not row:
                raise HTTPException(404, "规则不存在")
        else:
            rule_no = generate_sequential_no(
                self.db,
                RevenueRecognitionRule,
                "rule_no",
                RULE_NO_PREFIX,
                tenant_id=tid,
            )
            row = RevenueRecognitionRule(
                tenant_id=tid,
                rule_no=rule_no,
                created_by=user.id,
            )
            self.db.add(row)

        row.contract_id = payload.get("contract_id")
        row.project_id = payload.get("project_id")
        row.business_type = payload.get("business_type") or "NON_STANDARD_EQUIPMENT"
        row.recognition_mode = mode
        row.milestone_splits_json = splits_json
        row.over_time_basis = payload.get("over_time_basis") or "PROJECT_PROGRESS"
        if payload.get("amount_variance_threshold") is not None:
            row.amount_variance_threshold = money(payload["amount_variance_threshold"])
        if "is_active" in payload:
            row.is_active = bool(payload["is_active"])
        row.remark = payload.get("remark")
        row.updated_by = user.id
        self.db.commit()
        self.db.refresh(row)
        return row

    def resolve_rule(
        self, tenant_id: int, contract_id: int, project_id: Optional[int] = None
    ) -> Optional[RevenueRecognitionRule]:
        q = self.db.query(RevenueRecognitionRule).filter(
            RevenueRecognitionRule.tenant_id == tenant_id,
            RevenueRecognitionRule.is_active.is_(True),
        )
        # 优先合同级，再项目级，再租户默认
        row = (
            q.filter(RevenueRecognitionRule.contract_id == contract_id)
            .order_by(RevenueRecognitionRule.id.desc())
            .first()
        )
        if row:
            return row
        if project_id:
            row = (
                q.filter(
                    RevenueRecognitionRule.project_id == project_id,
                    RevenueRecognitionRule.contract_id.is_(None),
                )
                .order_by(RevenueRecognitionRule.id.desc())
                .first()
            )
            if row:
                return row
        return (
            q.filter(
                RevenueRecognitionRule.contract_id.is_(None),
                RevenueRecognitionRule.project_id.is_(None),
            )
            .order_by(RevenueRecognitionRule.id.desc())
            .first()
        )

    # ---------- 前置硬校验 ----------

    def check_preconditions(
        self,
        tenant_id: int,
        contract_id: int,
        mode: str,
        *,
        project_id: Optional[int] = None,
        milestone_name: Optional[str] = None,
        progress_pct: Optional[Decimal] = None,
        rule: Optional[RevenueRecognitionRule] = None,
    ) -> Tuple[bool, List[str], Dict[str, Any]]:
        """返回 (passed, errors, detail)。"""
        errors: List[str] = []
        detail: Dict[str, Any] = {"mode": mode}

        # 硬禁令：先备货未补签合同禁止确认
        blocked = (
            self.db.query(PreContractStockingRecord)
            .filter(
                PreContractStockingRecord.tenant_id == tenant_id,
                PreContractStockingRecord.revenue_blocked.is_(True),
                PreContractStockingRecord.status.in_(
                    ["PENDING", "APPROVED", "OVERDUE"]
                ),
            )
        )
        if project_id:
            blocked = blocked.filter(
                (PreContractStockingRecord.project_id == project_id)
                | (PreContractStockingRecord.contract_id == contract_id)
            )
        else:
            blocked = blocked.filter(
                PreContractStockingRecord.contract_id == contract_id
            )
        block_row = blocked.first()
        if block_row:
            errors.append(
                f"存在未补签正式合同的先备货/先发货特批单 {block_row.stocking_no}，禁止收入确认"
            )
            detail["pre_contract_block"] = block_row.stocking_no

        contract = (
            self.db.query(Contract)
            .filter(Contract.tenant_id == tenant_id, Contract.id == contract_id)
            .first()
        )
        if not contract:
            errors.append("合同不存在或不属于当前租户")
            return False, errors, detail

        detail["contract_status"] = contract.status
        detail["contract_code"] = contract.contract_code
        signed = (contract.status or "").upper() in SIGNED_CONTRACT_STATUSES
        detail["contract_signed"] = signed

        pid = project_id or contract.project_id

        if mode == MODE_FINAL_ACCEPTANCE:
            if not signed:
                errors.append("FINAL_ACCEPTANCE 要求已签正式合同")
            final = self._find_final_acceptance(tenant_id, pid, contract_id)
            detail["final_acceptance"] = self._acceptance_snapshot(final)
            if not final:
                errors.append("缺少终验单")
            else:
                result_ok = (final.overall_result or "").upper() in FINAL_ACCEPTANCE_PASSED
                status_ok = (final.status or "").upper() in FINAL_ACCEPTANCE_PASSED
                signed_ok = bool(
                    final.customer_signed_at or final.is_officially_completed
                )
                if not (result_ok or status_ok):
                    errors.append("终验单尚未通过")
                if not signed_ok:
                    errors.append("终验单缺少客户签章/正式完成标记")

        elif mode == MODE_CUSTOMER_SIGN_OFF:
            if not signed:
                errors.append("CUSTOMER_SIGN_OFF 要求已签正式合同")
            shipment = self._find_signed_shipment(tenant_id, pid)
            detail["shipment"] = self._shipment_snapshot(shipment)
            if not shipment:
                errors.append("缺少客户签收发运单")

        elif mode == MODE_MILESTONE:
            if not signed:
                errors.append("MILESTONE 要求已签正式合同")
            splits = parse_milestone_splits(
                rule.milestone_splits_json if rule else None
            )
            ok, msg = validate_milestone_splits(splits)
            detail["milestone_splits"] = splits
            if not ok:
                errors.append(msg)
            if not milestone_name:
                errors.append("里程碑分段确认须指定 milestone_name")
            elif splits and not any(
                str(s.get("name")) == milestone_name for s in splits
            ):
                errors.append(f"里程碑 {milestone_name} 未在规则拆分中配置")

        elif mode == MODE_OVER_TIME:
            if not signed:
                errors.append("OVER_TIME 要求已签正式合同")
            if progress_pct is None:
                errors.append("履约进度确认须提供 progress_pct")
            else:
                pct = Decimal(str(progress_pct))
                if pct <= 0 or pct > 100:
                    errors.append("progress_pct 须在 (0, 100] 区间")
                detail["progress_pct"] = str(pct)
        else:
            errors.append(f"未知确认模式: {mode}")

        return len(errors) == 0, errors, detail

    def _find_final_acceptance(
        self, tenant_id: int, project_id: Optional[int], contract_id: int
    ) -> Optional[AcceptanceOrder]:
        q = self.db.query(AcceptanceOrder).filter(
            AcceptanceOrder.tenant_id == tenant_id,
            AcceptanceOrder.acceptance_type == "FINAL",
        )
        if project_id:
            q = q.filter(AcceptanceOrder.project_id == project_id)
        # 部分环境可能有 contract_id 字段
        if hasattr(AcceptanceOrder, "contract_id"):
            alt = q.filter(AcceptanceOrder.contract_id == contract_id).first()
            if alt:
                return alt
        return q.order_by(AcceptanceOrder.id.desc()).first() if project_id else None

    def _find_signed_shipment(
        self, tenant_id: int, project_id: Optional[int]
    ) -> Optional[ShipmentOrder]:
        if not project_id:
            return None
        return (
            self.db.query(ShipmentOrder)
            .filter(
                ShipmentOrder.tenant_id == tenant_id,
                ShipmentOrder.project_id == project_id,
                (
                    (ShipmentOrder.status == CUSTOMER_SIGNED_STATUS)
                    | (ShipmentOrder.signed_at.isnot(None))
                ),
            )
            .order_by(ShipmentOrder.id.desc())
            .first()
        )

    @staticmethod
    def _acceptance_snapshot(row: Optional[AcceptanceOrder]) -> Optional[Dict]:
        if not row:
            return None
        return {
            "id": row.id,
            "order_no": getattr(row, "order_no", None),
            "status": row.status,
            "overall_result": row.overall_result,
            "customer_signed_at": (
                row.customer_signed_at.isoformat()
                if row.customer_signed_at
                else None
            ),
            "is_officially_completed": bool(row.is_officially_completed),
        }

    @staticmethod
    def _shipment_snapshot(row: Optional[ShipmentOrder]) -> Optional[Dict]:
        if not row:
            return None
        return {
            "id": row.id,
            "shipment_no": row.shipment_no,
            "status": row.status,
            "ship_date": row.ship_date.isoformat() if row.ship_date else None,
            "signed_at": row.signed_at.isoformat() if row.signed_at else None,
        }

    # ---------- 截止性扫描 ----------

    def scan_cutoff_risks(
        self,
        tenant_id: int,
        *,
        as_of: Optional[date] = None,
        project_id: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """跨期截止性扫描：发货/签收/验收倒挂或临界期红灯。"""
        ref = as_of or date.today()
        flags: List[Dict[str, Any]] = []

        ship_q = self.db.query(ShipmentOrder).filter(
            ShipmentOrder.tenant_id == tenant_id
        )
        if project_id:
            ship_q = ship_q.filter(ShipmentOrder.project_id == project_id)
        for ship in ship_q.all():
            ship_d = ship.ship_date
            sign_d = ship.signed_at.date() if ship.signed_at else None
            if dates_inverted(ship_d, sign_d):
                flags.append(
                    {
                        "flag": FLAG_CUTOFF_RISK,
                        "subtype": "DATE_INVERSION",
                        "entity_type": "SHIPMENT",
                        "entity_id": ship.id,
                        "ref_no": ship.shipment_no,
                        "message": "签收日早于发货日（倒挂）",
                        "ship_date": ship_d.isoformat() if ship_d else None,
                        "signed_date": sign_d.isoformat() if sign_d else None,
                    }
                )
            for d in (ship_d, sign_d):
                if in_any_cutoff_window(d, ref):
                    flags.append(
                        {
                            "flag": FLAG_CUTOFF_RISK,
                            "subtype": "PERIOD_BOUNDARY",
                            "entity_type": "SHIPMENT",
                            "entity_id": ship.id,
                            "ref_no": ship.shipment_no,
                            "message": "发货/签收落在资产负债日临界窗口",
                            "risk_date": d.isoformat() if d else None,
                        }
                    )
                    break

        acc_q = self.db.query(AcceptanceOrder).filter(
            AcceptanceOrder.tenant_id == tenant_id
        )
        if project_id:
            acc_q = acc_q.filter(AcceptanceOrder.project_id == project_id)
        for acc in acc_q.all():
            accepted = None
            if acc.customer_signed_at:
                accepted = (
                    acc.customer_signed_at.date()
                    if hasattr(acc.customer_signed_at, "date")
                    else acc.customer_signed_at
                )
            if in_any_cutoff_window(accepted, ref):
                flags.append(
                    {
                        "flag": FLAG_CUTOFF_RISK,
                        "subtype": "PERIOD_BOUNDARY",
                        "entity_type": "ACCEPTANCE",
                        "entity_id": acc.id,
                        "ref_no": getattr(acc, "order_no", None),
                        "message": "验收签署落在资产负债日临界窗口",
                        "risk_date": accepted.isoformat() if accepted else None,
                    }
                )

        rec_q = self.db.query(RevenueRecognitionRecord).filter(
            RevenueRecognitionRecord.tenant_id == tenant_id,
            RevenueRecognitionRecord.status == RECORD_CONFIRMED,
        )
        if project_id:
            rec_q = rec_q.filter(RevenueRecognitionRecord.project_id == project_id)
        for rec in rec_q.all():
            if in_any_cutoff_window(rec.recognized_date, ref):
                flags.append(
                    {
                        "flag": FLAG_CUTOFF_RISK,
                        "subtype": "CROSS_PERIOD_RECOGNITION",
                        "entity_type": "REVENUE_RECORD",
                        "entity_id": rec.id,
                        "ref_no": rec.record_no,
                        "message": "收入确认日落在临界窗口，需复核截止性",
                        "risk_date": rec.recognized_date.isoformat(),
                    }
                )
        return flags

    # ---------- 发起确认 ----------

    def create_recognition(
        self,
        user: User,
        *,
        contract_id: int,
        recognized_amount: Decimal,
        recognized_date: Optional[date] = None,
        project_id: Optional[int] = None,
        recognition_mode: Optional[str] = None,
        milestone_name: Optional[str] = None,
        progress_pct: Optional[Decimal] = None,
        recognition_basis: Optional[str] = None,
        auto_confirm: bool = False,
    ) -> RevenueRecognitionRecord:
        tid = require_tenant_id(user)
        contract = (
            self.db.query(Contract)
            .filter(Contract.tenant_id == tid, Contract.id == contract_id)
            .first()
        )
        if not contract:
            raise HTTPException(404, "合同不存在")

        pid = project_id or contract.project_id
        rule = self.resolve_rule(tid, contract_id, pid)
        mode = recognition_mode or (
            rule.recognition_mode if rule else MODE_FINAL_ACCEPTANCE
        )
        if mode not in RECOGNITION_MODES:
            raise HTTPException(400, f"不支持的确认模式: {mode}")

        passed, errors, detail = self.check_preconditions(
            tid,
            contract_id,
            mode,
            project_id=pid,
            milestone_name=milestone_name,
            progress_pct=progress_pct,
            rule=rule,
        )

        amount = money(recognized_amount)
        tax_rate = Decimal(str(contract.tax_rate or 0))
        # 约定传入不含税；税额按合同税率推算
        tax_amt = money(amount * tax_rate / Decimal("100"))
        gross = money(amount + tax_amt)
        recog_date = recognized_date or date.today()

        cutoff_flag = None
        if in_any_cutoff_window(recog_date):
            cutoff_flag = FLAG_CUTOFF_RISK

        record_no = generate_sequential_no(
            self.db,
            RevenueRecognitionRecord,
            "record_no",
            RECORD_NO_PREFIX,
            tenant_id=tid,
        )
        row = RevenueRecognitionRecord(
            tenant_id=tid,
            record_no=record_no,
            rule_id=rule.id if rule else None,
            contract_id=contract_id,
            project_id=pid,
            recognition_mode=mode,
            recognized_amount=amount,
            recognized_amount_tax=tax_amt,
            recognized_amount_gross=gross,
            recognized_date=recog_date,
            recognition_basis=recognition_basis,
            milestone_name=milestone_name,
            progress_pct=progress_pct,
            precondition_passed=passed,
            precondition_detail=json.dumps(
                {"errors": errors, "detail": detail},
                ensure_ascii=False,
                default=str,
            ),
            cutoff_risk_flag=cutoff_flag,
            created_by=user.id,
        )
        if not passed:
            row.status = RECORD_BLOCKED
            row.block_reason = "; ".join(errors)
        elif auto_confirm:
            row.status = RECORD_CONFIRMED
            row.confirmed_by = user.id
            row.confirmed_at = datetime.utcnow()
        else:
            row.status = RECORD_DRAFT

        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def confirm_record(self, user: User, record_id: int) -> RevenueRecognitionRecord:
        tid = require_tenant_id(user)
        row = (
            self.db.query(RevenueRecognitionRecord)
            .filter(
                RevenueRecognitionRecord.tenant_id == tid,
                RevenueRecognitionRecord.id == record_id,
            )
            .first()
        )
        if not row:
            raise HTTPException(404, "确认单不存在")
        if row.status == RECORD_BLOCKED:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=row.block_reason or "前置条件未通过，禁止确认",
            )
        if row.status == RECORD_CONFIRMED:
            return row

        # 再次校验
        rule = None
        if row.rule_id:
            rule = (
                self.db.query(RevenueRecognitionRule)
                .filter(
                    RevenueRecognitionRule.tenant_id == tid,
                    RevenueRecognitionRule.id == row.rule_id,
                )
                .first()
            )
        passed, errors, detail = self.check_preconditions(
            tid,
            row.contract_id,
            row.recognition_mode,
            project_id=row.project_id,
            milestone_name=row.milestone_name,
            progress_pct=row.progress_pct,
            rule=rule,
        )
        row.precondition_passed = passed
        row.precondition_detail = json.dumps(
            {"errors": errors, "detail": detail},
            ensure_ascii=False,
            default=str,
        )
        if not passed:
            row.status = RECORD_BLOCKED
            row.block_reason = "; ".join(errors)
            self.db.commit()
            self.db.refresh(row)
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=row.block_reason,
            )
        row.status = RECORD_CONFIRMED
        row.confirmed_by = user.id
        row.confirmed_at = datetime.utcnow()
        self.db.commit()
        self.db.refresh(row)
        return row

    def list_records(
        self,
        user: User,
        pagination,
        *,
        keyword: Optional[str] = None,
        status_filter: Optional[str] = None,
        contract_id: Optional[int] = None,
        cutoff_only: bool = False,
    ) -> Dict[str, Any]:
        tid = require_tenant_id(user)
        q = self.db.query(RevenueRecognitionRecord).filter(
            RevenueRecognitionRecord.tenant_id == tid
        )
        if status_filter:
            q = q.filter(RevenueRecognitionRecord.status == status_filter)
        if contract_id is not None:
            q = q.filter(RevenueRecognitionRecord.contract_id == contract_id)
        if cutoff_only:
            q = q.filter(RevenueRecognitionRecord.cutoff_risk_flag.isnot(None))
        if keyword:
            q = apply_keyword_filter(
                q,
                RevenueRecognitionRecord,
                keyword,
                ["record_no", "recognition_basis", "milestone_name", "block_reason"],
            )
        total = q.count()
        items = apply_pagination(
            q.order_by(RevenueRecognitionRecord.id.desc()),
            pagination.offset,
            pagination.limit,
        ).all()
        return {
            "items": items,
            "total": total,
            "page": pagination.page,
            "page_size": pagination.page_size,
            "pages": (total + pagination.page_size - 1) // pagination.page_size
            if pagination.page_size
            else 0,
        }
