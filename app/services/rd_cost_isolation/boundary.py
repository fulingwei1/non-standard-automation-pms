# -*- coding: utf-8 -*-
"""边界规则、项目分类、硬拦截、共性技术剥离"""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.rd_cost_isolation import (
    RdBoundaryInterceptLog,
    RdContractBoundaryRule,
    RdProjectClassification,
    RdTechSpinoffApproval,
)
from app.schemas.rd_cost_isolation import (
    BoundaryRuleCreate,
    CostPostingAttempt,
    InterceptResult,
    ProjectClassificationCreate,
    ProjectClassificationUpdate,
    SpinoffApprovalCreate,
)
from app.services.rd_cost_isolation.constants import (
    CONTRACT_ACCOUNTS,
    is_rd_account,
    json_dump,
    tenant_filter,
    to_decimal,
)


class BoundaryMixin:
    db: Session
    tenant_id: int
    user_id: Optional[int]

    def create_boundary_rule(self, data: BoundaryRuleCreate) -> RdContractBoundaryRule:
        exists = (
            tenant_filter(self.db.query(RdContractBoundaryRule), RdContractBoundaryRule, self.tenant_id)
            .filter(RdContractBoundaryRule.rule_code == data.rule_code)
            .first()
        )
        if exists:
            raise HTTPException(status_code=400, detail="规则编码已存在")
        rule = RdContractBoundaryRule(
            tenant_id=self.tenant_id,
            created_by=self.user_id,
            **data.model_dump(),
        )
        self.db.add(rule)
        self.db.commit()
        self.db.refresh(rule)
        return rule

    def list_boundary_rules(self) -> List[RdContractBoundaryRule]:
        return (
            tenant_filter(self.db.query(RdContractBoundaryRule), RdContractBoundaryRule, self.tenant_id)
            .order_by(RdContractBoundaryRule.id.desc())
            .all()
        )

    def create_classification(
        self, data: ProjectClassificationCreate
    ) -> RdProjectClassification:
        exists = (
            tenant_filter(
                self.db.query(RdProjectClassification),
                RdProjectClassification,
                self.tenant_id,
            )
            .filter(RdProjectClassification.project_code == data.project_code)
            .first()
        )
        if exists:
            raise HTTPException(status_code=400, detail="项目分类编码已存在")
        if data.classification not in ("PLATFORM_RD", "CUSTOMER_CUSTOMIZED"):
            raise HTTPException(status_code=400, detail="无效的项目分类")
        row = RdProjectClassification(
            tenant_id=self.tenant_id,
            created_by=self.user_id,
            status="ACTIVE",
            **data.model_dump(),
        )
        if row.classification == "CUSTOMER_CUSTOMIZED" and row.order_signed_at:
            row.status = "CUTOFF_APPLIED"
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def update_classification(
        self, classification_id: int, data: ProjectClassificationUpdate
    ) -> RdProjectClassification:
        row = self._get_classification(classification_id)
        for key, value in data.model_dump(exclude_unset=True).items():
            setattr(row, key, value)
        if row.classification == "CUSTOMER_CUSTOMIZED" and row.order_signed_at:
            row.status = "CUTOFF_APPLIED"
        self.db.commit()
        self.db.refresh(row)
        return row

    def list_classifications(
        self, keyword: Optional[str] = None
    ) -> List[RdProjectClassification]:
        query = tenant_filter(
            self.db.query(RdProjectClassification),
            RdProjectClassification,
            self.tenant_id,
        )
        if keyword:
            like = f"%{keyword}%"
            query = query.filter(
                (RdProjectClassification.project_code.like(like))
                | (RdProjectClassification.project_name.like(like))
            )
        return query.order_by(RdProjectClassification.id.desc()).all()

    def _get_classification(self, classification_id: int) -> RdProjectClassification:
        row = (
            tenant_filter(
                self.db.query(RdProjectClassification),
                RdProjectClassification,
                self.tenant_id,
            )
            .filter(RdProjectClassification.id == classification_id)
            .first()
        )
        if not row:
            raise HTTPException(status_code=404, detail="项目分类不存在")
        return row

    def get_classification_by_code(
        self, project_code: str
    ) -> Optional[RdProjectClassification]:
        return (
            tenant_filter(
                self.db.query(RdProjectClassification),
                RdProjectClassification,
                self.tenant_id,
            )
            .filter(RdProjectClassification.project_code == project_code)
            .first()
        )

    def check_and_intercept(self, attempt: CostPostingAttempt) -> InterceptResult:
        classification = self.get_classification_by_code(attempt.project_code)
        if not classification:
            return InterceptResult(allowed=True, intercepted=False, message="未配置项目分类，放行")
        if classification.classification != "CUSTOMER_CUSTOMIZED":
            return InterceptResult(
                allowed=True,
                intercepted=False,
                message="平台型/自主研发项目，允许归集研发费用",
            )
        cutoff = classification.order_signed_at
        if not cutoff:
            return InterceptResult(
                allowed=True,
                intercepted=False,
                message="定制化项目尚未记录订单时点，暂不拦截",
            )
        attempt_at = attempt.attempt_at or datetime.now()
        if attempt_at < cutoff:
            return InterceptResult(
                allowed=True,
                intercepted=False,
                message="订单时点前投入，允许归集研发费用",
            )
        if not is_rd_account(attempt.attempted_account):
            return InterceptResult(
                allowed=True,
                intercepted=False,
                message="非研发费用科目，不触发硬拦截",
            )
        if attempt.spinoff_approval_id:
            return self._try_spinoff_bypass(classification, attempt, attempt_at)
        return self._write_intercept(classification, attempt, attempt_at)

    def _try_spinoff_bypass(
        self,
        classification: RdProjectClassification,
        attempt: CostPostingAttempt,
        attempt_at: datetime,
    ) -> InterceptResult:
        approval = (
            tenant_filter(
                self.db.query(RdTechSpinoffApproval),
                RdTechSpinoffApproval,
                self.tenant_id,
            )
            .filter(
                RdTechSpinoffApproval.id == attempt.spinoff_approval_id,
                RdTechSpinoffApproval.classification_id == classification.id,
                RdTechSpinoffApproval.status == "APPROVED",
            )
            .first()
        )
        if not approval:
            return self._write_intercept(
                classification,
                attempt,
                attempt_at,
                extra_msg="共性技术剥离审批无效或未批准，仍拦截",
            )
        return InterceptResult(
            allowed=True,
            intercepted=False,
            message="已批准共性技术剥离审批，允许归集研发费用",
        )

    def _write_intercept(
        self,
        classification: RdProjectClassification,
        attempt: CostPostingAttempt,
        attempt_at: datetime,
        extra_msg: str = "",
    ) -> InterceptResult:
        forced = CONTRACT_ACCOUNTS
        if classification.boundary_rule_id:
            rule = (
                tenant_filter(
                    self.db.query(RdContractBoundaryRule),
                    RdContractBoundaryRule,
                    self.tenant_id,
                )
                .filter(RdContractBoundaryRule.id == classification.boundary_rule_id)
                .first()
            )
            if rule:
                forced = rule.contract_cost_accounts
        log = RdBoundaryInterceptLog(
            tenant_id=self.tenant_id,
            classification_id=classification.id,
            attempt_type=attempt.attempt_type,
            attempt_at=attempt_at,
            amount=to_decimal(attempt.amount),
            attempted_account=attempt.attempted_account,
            forced_account=forced,
            source_ref=attempt.source_ref,
            description=attempt.description,
            actor_user_id=self.user_id,
            is_immutable=True,
            payload_json=json_dump(attempt.model_dump()),
        )
        self.db.add(log)
        self.db.commit()
        self.db.refresh(log)
        msg = f"定制化项目订单时点后禁止归集研发费用，已强制路由至合同履约成本（{forced}）"
        if extra_msg:
            msg = f"{msg}；{extra_msg}"
        return InterceptResult(
            allowed=False,
            intercepted=True,
            message=msg,
            forced_account=forced,
            log_id=log.id,
            requires_spinoff_approval=True,
        )

    def list_intercept_logs(self) -> List[RdBoundaryInterceptLog]:
        return (
            tenant_filter(
                self.db.query(RdBoundaryInterceptLog),
                RdBoundaryInterceptLog,
                self.tenant_id,
            )
            .order_by(RdBoundaryInterceptLog.id.desc())
            .all()
        )

    def update_intercept_log_forbidden(self, log_id: int) -> None:
        log = (
            tenant_filter(
                self.db.query(RdBoundaryInterceptLog),
                RdBoundaryInterceptLog,
                self.tenant_id,
            )
            .filter(RdBoundaryInterceptLog.id == log_id)
            .first()
        )
        if not log:
            raise HTTPException(status_code=404, detail="拦截日志不存在")
        if log.is_immutable:
            raise HTTPException(status_code=403, detail="拦截日志不可篡改")

    def create_spinoff(self, data: SpinoffApprovalCreate) -> RdTechSpinoffApproval:
        self._get_classification(data.classification_id)
        if not (data.technical_review_basis or "").strip():
            raise HTTPException(status_code=400, detail="必须提供技术评审依据")
        row = RdTechSpinoffApproval(
            tenant_id=self.tenant_id,
            classification_id=data.classification_id,
            title=data.title,
            technical_review_basis=data.technical_review_basis,
            finance_review_notes=data.finance_review_notes,
            amount=to_decimal(data.amount),
            status="PENDING",
            submitted_by=self.user_id,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def approve_spinoff(
        self, approval_id: int, finance_notes: Optional[str] = None
    ) -> RdTechSpinoffApproval:
        row = self._get_spinoff(approval_id)
        if row.status not in ("PENDING", "DRAFT"):
            raise HTTPException(status_code=400, detail="当前状态不可审批")
        if not (finance_notes or row.finance_review_notes or "").strip():
            raise HTTPException(status_code=400, detail="财务复核意见不能为空")
        row.status = "APPROVED"
        row.finance_review_notes = finance_notes or row.finance_review_notes
        row.approved_by = self.user_id
        row.approved_at = datetime.now()
        self.db.commit()
        self.db.refresh(row)
        return row

    def reject_spinoff(
        self, approval_id: int, finance_notes: Optional[str] = None
    ) -> RdTechSpinoffApproval:
        row = self._get_spinoff(approval_id)
        if row.status not in ("PENDING", "DRAFT"):
            raise HTTPException(status_code=400, detail="当前状态不可驳回")
        row.status = "REJECTED"
        row.finance_review_notes = finance_notes or row.finance_review_notes
        row.approved_by = self.user_id
        row.approved_at = datetime.now()
        self.db.commit()
        self.db.refresh(row)
        return row

    def list_spinoffs(self) -> List[RdTechSpinoffApproval]:
        return (
            tenant_filter(
                self.db.query(RdTechSpinoffApproval),
                RdTechSpinoffApproval,
                self.tenant_id,
            )
            .order_by(RdTechSpinoffApproval.id.desc())
            .all()
        )

    def _get_spinoff(self, approval_id: int) -> RdTechSpinoffApproval:
        row = (
            tenant_filter(
                self.db.query(RdTechSpinoffApproval),
                RdTechSpinoffApproval,
                self.tenant_id,
            )
            .filter(RdTechSpinoffApproval.id == approval_id)
            .first()
        )
        if not row:
            raise HTTPException(status_code=404, detail="剥离审批单不存在")
        return row
