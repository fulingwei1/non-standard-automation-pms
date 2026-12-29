# -*- coding: utf-8 -*-
"""ContractSealGuardService：会签门禁、用印闭环与 SHA-256 存证。"""

from __future__ import annotations

import csv
import json
from datetime import datetime, timedelta
from decimal import Decimal
from io import StringIO
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session, joinedload

from app.models.contract_seal_guard import (
    CsgAuditEvent,
    CsgContractCase,
    CsgCountersignNode,
    CsgEvidenceFile,
    CsgSealApplication,
    CsgSealAsset,
    CsgSealUsageLog,
)
from app.models.user import User
from app.services.contract_seal_guard.rules import (
    DEFAULT_DUAL_SIGN_DAYS,
    FILE_TYPES,
    SEAL_TYPES,
    build_node_plan,
    decode_content,
    next_serial,
    sha256_bytes,
)


class ContractSealGuardService:
    """可复用的合同用印守卫服务。"""

    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id

    # ---------- 审计 ----------
    def _audit(
        self,
        event_type: str,
        summary: str,
        *,
        case_id: Optional[int] = None,
        actor_user_id: Optional[int] = None,
        severity: str = "INFO",
        detail: Optional[dict] = None,
    ) -> None:
        self.db.add(
            CsgAuditEvent(
                tenant_id=self.tenant_id,
                case_id=case_id,
                event_type=event_type,
                actor_user_id=actor_user_id,
                severity=severity,
                summary=summary[:500],
                detail_json=json.dumps(detail, ensure_ascii=False, default=str)
                if detail
                else None,
            )
        )

    def _case_query(self):
        return self.db.query(CsgContractCase).filter(
            CsgContractCase.tenant_id == self.tenant_id
        )

    def _get_case(self, case_id: int) -> CsgContractCase:
        case = (
            self._case_query()
            .options(joinedload(CsgContractCase.nodes))
            .filter(CsgContractCase.id == case_id)
            .first()
        )
        if not case:
            raise ValueError("合同会签案件不存在")
        return case

    # ---------- 印章台账 ----------
    def create_seal_asset(self, data: dict, actor: User) -> CsgSealAsset:
        seal_type = data["seal_type"]
        if seal_type not in SEAL_TYPES:
            raise ValueError(f"无效印章类型: {seal_type}")
        asset = CsgSealAsset(
            tenant_id=self.tenant_id,
            seal_code=data["seal_code"],
            seal_name=data["seal_name"],
            seal_type=seal_type,
            custodian_user_id=data.get("custodian_user_id"),
            status="IN_VAULT",
            location=data.get("location"),
            remark=data.get("remark"),
            is_active=True,
        )
        self.db.add(asset)
        self.db.flush()
        self._audit(
            "SEAL_ASSET_CREATED",
            f"创建印章 {asset.seal_code}",
            actor_user_id=actor.id,
            detail={"seal_id": asset.id},
        )
        self.db.commit()
        self.db.refresh(asset)
        return asset

    def list_seal_assets(self, active_only: bool = True) -> List[CsgSealAsset]:
        q = self.db.query(CsgSealAsset).filter(CsgSealAsset.tenant_id == self.tenant_id)
        if active_only:
            q = q.filter(CsgSealAsset.is_active.is_(True))
        return q.order_by(CsgSealAsset.id).all()

    def update_seal_asset(self, seal_id: int, data: dict, actor: User) -> CsgSealAsset:
        asset = (
            self.db.query(CsgSealAsset)
            .filter(
                CsgSealAsset.tenant_id == self.tenant_id,
                CsgSealAsset.id == seal_id,
            )
            .first()
        )
        if not asset:
            raise ValueError("印章不存在")
        for key in ("seal_name", "custodian_user_id", "status", "location", "remark", "is_active"):
            if key in data and data[key] is not None:
                setattr(asset, key, data[key])
        self._audit(
            "SEAL_ASSET_UPDATED",
            f"更新印章 {asset.seal_code}",
            actor_user_id=actor.id,
            detail=data,
        )
        self.db.commit()
        self.db.refresh(asset)
        return asset

    # ---------- 会签案件 ----------
    def create_case(self, data: dict, actor: User) -> CsgContractCase:
        amount = Decimal(str(data.get("amount") or 0))
        margin = data.get("gross_margin_pct")
        margin_dec = Decimal(str(margin)) if margin is not None else None
        is_ns = bool(data.get("is_non_standard", False))
        count = self._case_query().count() + 1
        case = CsgContractCase(
            tenant_id=self.tenant_id,
            case_no=next_serial("CSG", self.tenant_id, count),
            contract_ref=data["contract_ref"],
            contract_title=data["contract_title"],
            amount=amount,
            gross_margin_pct=margin_dec,
            is_non_standard=is_ns,
            version_no=int(data.get("version_no") or 1),
            status="COUNTERSIGNING",
            countersign_required=True,
            signed_date=data.get("signed_date"),
            created_by=actor.id,
            remark=data.get("remark"),
        )
        self.db.add(case)
        self.db.flush()
        assignee_map = data.get("assignee_map") or {}
        for item in build_node_plan(amount, margin_dec, is_ns):
            self.db.add(
                CsgCountersignNode(
                    tenant_id=self.tenant_id,
                    case_id=case.id,
                    node_type=item["node_type"],
                    sequence=item["sequence"],
                    required=item["required"],
                    auto_upgraded=item["auto_upgraded"],
                    version_no=case.version_no,
                    assignee_user_id=assignee_map.get(item["node_type"]),
                    status="PENDING",
                )
            )
        self._audit(
            "CASE_CREATED",
            f"创建会签案件 {case.case_no}",
            case_id=case.id,
            actor_user_id=actor.id,
            detail={"amount": str(amount), "is_non_standard": is_ns},
        )
        self.db.commit()
        return self._get_case(case.id)

    def list_cases(
        self,
        *,
        status: Optional[str] = None,
        pending_countersign: bool = False,
        overdue_only: bool = False,
        backdate_only: bool = False,
    ) -> List[CsgContractCase]:
        self.refresh_overdue_flags()
        q = self._case_query().options(joinedload(CsgContractCase.nodes))
        if status:
            q = q.filter(CsgContractCase.status == status)
        if pending_countersign:
            q = q.filter(CsgContractCase.status == "COUNTERSIGNING")
        if overdue_only:
            q = q.filter(CsgContractCase.dual_sign_overdue.is_(True))
        if backdate_only:
            q = q.filter(CsgContractCase.backdate_risk.is_(True))
        return q.order_by(CsgContractCase.id.desc()).all()

    def decide_node(
        self,
        node_id: int,
        decision: str,
        comment: Optional[str],
        actor: User,
    ) -> CsgContractCase:
        if decision not in ("PASS", "REJECT", "REVISE"):
            raise ValueError("decision 必须为 PASS/REJECT/REVISE")
        node = (
            self.db.query(CsgCountersignNode)
            .filter(
                CsgCountersignNode.tenant_id == self.tenant_id,
                CsgCountersignNode.id == node_id,
            )
            .first()
        )
        if not node:
            raise ValueError("会签节点不存在")
        if node.status != "PENDING":
            raise ValueError("节点已处理")
        if node.assignee_user_id and node.assignee_user_id != actor.id:
            if not getattr(actor, "is_superuser", False):
                raise ValueError("仅指定审批人可签批该节点")
        now = datetime.now()
        node.decision = decision
        node.comment = comment
        node.decided_at = now
        node.status = "APPROVED" if decision == "PASS" else "REJECTED"
        case = self._get_case(node.case_id)
        if decision != "PASS":
            case.status = "BLOCKED"
            self._audit(
                "COUNTERSIGN_REJECTED",
                f"节点 {node.node_type} 未通过",
                case_id=case.id,
                actor_user_id=actor.id,
                severity="WARN",
                detail={"decision": decision, "comment": comment},
            )
        else:
            self._try_pass_countersign(case, now, actor)
        self.db.commit()
        return self._get_case(case.id)

    def _try_pass_countersign(
        self, case: CsgContractCase, now: datetime, actor: User
    ) -> None:
        nodes = (
            self.db.query(CsgCountersignNode)
            .filter(
                CsgCountersignNode.tenant_id == self.tenant_id,
                CsgCountersignNode.case_id == case.id,
                CsgCountersignNode.required.is_(True),
            )
            .all()
        )
        if any(n.status != "APPROVED" for n in nodes):
            return
        case.status = "COUNTERSIGN_PASSED"
        case.countersign_passed_at = now
        case.approved_at = now
        self._detect_backdate(case)
        self._audit(
            "COUNTERSIGN_PASSED",
            f"案件 {case.case_no} 会签全部通过",
            case_id=case.id,
            actor_user_id=actor.id,
        )

    def _detect_backdate(self, case: CsgContractCase) -> None:
        if not case.signed_date or not case.approved_at:
            return
        approved_day = case.approved_at.date()
        if case.signed_date < approved_day:
            case.backdate_risk = True
            self._audit(
                "BACKDATE_RISK",
                "合同签署日期早于审批通过日期",
                case_id=case.id,
                severity="CRITICAL",
                detail={
                    "signed_date": str(case.signed_date),
                    "approved_at": case.approved_at.isoformat(),
                },
            )

    def missing_required_nodes(self, case: CsgContractCase) -> List[str]:
        return [
            n.node_type
            for n in case.nodes
            if n.required and n.status != "APPROVED"
        ]

    # ---------- 用印申请 / 登记 ----------
    def create_seal_application(self, data: dict, actor: User) -> CsgSealApplication:
        case = self._get_case(data["case_id"])
        check = self.check(
            {
                "case_id": case.id,
                "action": "START_SEAL_APPLICATION",
            }
        )
        if not check["allowed"]:
            raise ValueError(check["reason"])
        asset = (
            self.db.query(CsgSealAsset)
            .filter(
                CsgSealAsset.tenant_id == self.tenant_id,
                CsgSealAsset.id == data["seal_asset_id"],
                CsgSealAsset.is_active.is_(True),
            )
            .first()
        )
        if not asset:
            raise ValueError("印章不存在或已停用")
        count = (
            self.db.query(CsgSealApplication)
            .filter(CsgSealApplication.tenant_id == self.tenant_id)
            .count()
            + 1
        )
        app = CsgSealApplication(
            tenant_id=self.tenant_id,
            application_no=next_serial("SEA", self.tenant_id, count),
            case_id=case.id,
            seal_asset_id=asset.id,
            seal_type=asset.seal_type,
            copies=int(data.get("copies") or 1),
            purpose=data["purpose"],
            take_out=bool(data.get("take_out", False)),
            take_out_destination=data.get("take_out_destination"),
            status="PENDING",
            applicant_user_id=actor.id,
        )
        self.db.add(app)
        case.status = "SEAL_APPLIED"
        self._audit(
            "SEAL_APPLICATION_CREATED",
            f"用印申请 {app.application_no}",
            case_id=case.id,
            actor_user_id=actor.id,
        )
        self.db.commit()
        self.db.refresh(app)
        return app

    def approve_seal_application(
        self, application_id: int, approved: bool, reject_reason: Optional[str], actor: User
    ) -> CsgSealApplication:
        app = self._get_application(application_id)
        if app.status != "PENDING":
            raise ValueError("申请单状态不可审批")
        now = datetime.now()
        app.approved_by = actor.id
        app.approved_at = now
        if approved:
            app.status = "APPROVED"
            self._audit(
                "SEAL_APPLICATION_APPROVED",
                f"用印申请通过 {app.application_no}",
                case_id=app.case_id,
                actor_user_id=actor.id,
            )
        else:
            app.status = "REJECTED"
            app.reject_reason = reject_reason or "驳回"
            case = self._get_case(app.case_id)
            case.status = "COUNTERSIGN_PASSED"
            self._audit(
                "SEAL_APPLICATION_REJECTED",
                f"用印申请驳回 {app.application_no}",
                case_id=app.case_id,
                actor_user_id=actor.id,
                severity="WARN",
            )
        self.db.commit()
        self.db.refresh(app)
        return app

    def register_seal_usage(
        self, application_id: int, data: dict, actor: User
    ) -> CsgSealUsageLog:
        app = self._get_application(application_id)
        check = self.check(
            {"case_id": app.case_id, "action": "REGISTER_SEAL", "application_id": app.id}
        )
        if not check["allowed"]:
            raise ValueError(check["reason"])
        if app.status != "APPROVED":
            raise ValueError("仅审批通过的用印申请可登记")
        asset = (
            self.db.query(CsgSealAsset)
            .filter(
                CsgSealAsset.tenant_id == self.tenant_id,
                CsgSealAsset.id == app.seal_asset_id,
            )
            .first()
        )
        if asset and asset.custodian_user_id and asset.custodian_user_id != actor.id:
            if not getattr(actor, "is_superuser", False):
                raise ValueError("仅印章保管人可做用印登记")
        used_at = data.get("used_at") or datetime.now()
        log = CsgSealUsageLog(
            tenant_id=self.tenant_id,
            application_id=app.id,
            seal_asset_id=app.seal_asset_id,
            used_at=used_at,
            used_by_user_id=data["used_by_user_id"],
            custodian_user_id=actor.id,
            anti_fake_serial=data["anti_fake_serial"],
            copies_used=int(data.get("copies_used") or app.copies),
            remark=data.get("remark"),
        )
        self.db.add(log)
        app.status = "REGISTERED"
        if asset:
            asset.status = "IN_VAULT" if not app.take_out else "CHECKED_OUT"
        case = self._get_case(app.case_id)
        case.status = "EVIDENCE_PENDING"
        case.dual_sign_due_at = used_at + timedelta(days=DEFAULT_DUAL_SIGN_DAYS)
        case.dual_sign_overdue = False
        self._audit(
            "SEAL_USAGE_REGISTERED",
            f"用印登记 {log.anti_fake_serial}",
            case_id=case.id,
            actor_user_id=actor.id,
            detail={"used_at": used_at.isoformat()},
        )
        self.db.commit()
        self.db.refresh(log)
        return log

    def _get_application(self, application_id: int) -> CsgSealApplication:
        app = (
            self.db.query(CsgSealApplication)
            .filter(
                CsgSealApplication.tenant_id == self.tenant_id,
                CsgSealApplication.id == application_id,
            )
            .first()
        )
        if not app:
            raise ValueError("用印申请不存在")
        return app

    def list_seal_applications(
        self, status: Optional[str] = None
    ) -> List[CsgSealApplication]:
        q = self.db.query(CsgSealApplication).filter(
            CsgSealApplication.tenant_id == self.tenant_id
        )
        if status:
            q = q.filter(CsgSealApplication.status == status)
        return q.order_by(CsgSealApplication.id.desc()).all()

    # ---------- 存证 / 哈希 ----------
    def seal_evidence(self, data: dict, actor: User) -> CsgEvidenceFile:
        case = self._get_case(data["case_id"])
        file_type = data["file_type"]
        if file_type not in FILE_TYPES:
            raise ValueError(f"无效文件类型: {file_type}")
        raw = decode_content(data.get("content_base64"), data.get("content_text"))
        digest = sha256_bytes(raw)
        version = (
            self.db.query(CsgEvidenceFile)
            .filter(
                CsgEvidenceFile.tenant_id == self.tenant_id,
                CsgEvidenceFile.case_id == case.id,
                CsgEvidenceFile.file_type == file_type,
            )
            .count()
            + 1
        )
        now = datetime.now()
        evidence = CsgEvidenceFile(
            tenant_id=self.tenant_id,
            case_id=case.id,
            file_type=file_type,
            file_name=data["file_name"],
            sha256_hex=digest,
            content_size=len(raw),
            sealed_at=now,
            version_no=version,
            uploaded_by=actor.id,
            tampered=False,
        )
        self.db.add(evidence)
        if data.get("archive_no"):
            case.archive_no = data["archive_no"]
        if data.get("archive_location"):
            case.archive_location = data["archive_location"]
        if data.get("signed_date"):
            case.signed_date = data["signed_date"]
            self._detect_backdate(case)
        if file_type == "DUAL_SIGN_SCAN":
            case.dual_sign_overdue = False
            if case.status == "EVIDENCE_PENDING":
                case.status = "EVIDENCE_COMPLETE"
        self._audit(
            "EVIDENCE_SEALED",
            f"固化 {file_type} SHA-256",
            case_id=case.id,
            actor_user_id=actor.id,
            detail={"sha256": digest, "version": version},
        )
        self.db.commit()
        self.db.refresh(evidence)
        return evidence

    def verify_hash(self, data: dict) -> Dict[str, Any]:
        raw = None
        if data.get("content_base64") or data.get("content_text") is not None:
            raw = decode_content(data.get("content_base64"), data.get("content_text"))
        computed = sha256_bytes(raw) if raw is not None else None
        evidence = self._resolve_evidence(data)
        expected = data.get("expected_sha256") or (evidence.sha256_hex if evidence else None)
        if computed is None and expected:
            computed = expected
        if not expected or not computed:
            raise ValueError("缺少可校验的哈希或文件内容")
        matched = computed.lower() == expected.lower()
        tampered = False
        backdate_risk = False
        if evidence:
            if not matched and raw is not None:
                evidence.tampered = True
                tampered = True
                self._audit(
                    "HASH_MISMATCH",
                    "文件哈希不匹配，疑似被替换",
                    case_id=evidence.case_id,
                    severity="CRITICAL",
                    detail={"evidence_id": evidence.id, "computed": computed},
                )
                self.db.commit()
            case = self._get_case(evidence.case_id)
            backdate_risk = bool(case.backdate_risk)
        return {
            "matched": matched,
            "sha256_hex": computed,
            "expected_sha256": expected,
            "evidence_id": evidence.id if evidence else None,
            "tampered": tampered or (evidence.tampered if evidence else False),
            "backdate_risk": backdate_risk,
            "message": "哈希一致" if matched else "哈希不一致，文件可能被替换或倒签",
        }

    def _resolve_evidence(self, data: dict) -> Optional[CsgEvidenceFile]:
        if data.get("evidence_id"):
            return (
                self.db.query(CsgEvidenceFile)
                .filter(
                    CsgEvidenceFile.tenant_id == self.tenant_id,
                    CsgEvidenceFile.id == data["evidence_id"],
                )
                .first()
            )
        if data.get("case_id") and data.get("file_type"):
            return (
                self.db.query(CsgEvidenceFile)
                .filter(
                    CsgEvidenceFile.tenant_id == self.tenant_id,
                    CsgEvidenceFile.case_id == data["case_id"],
                    CsgEvidenceFile.file_type == data["file_type"],
                )
                .order_by(CsgEvidenceFile.version_no.desc())
                .first()
            )
        return None

    def update_archive(self, case_id: int, data: dict, actor: User) -> CsgContractCase:
        case = self._get_case(case_id)
        if data.get("archive_no") is not None:
            case.archive_no = data["archive_no"]
        if data.get("archive_location") is not None:
            case.archive_location = data["archive_location"]
        if data.get("signed_date") is not None:
            case.signed_date = data["signed_date"]
            self._detect_backdate(case)
        self._audit(
            "ARCHIVE_UPDATED",
            "更新原件归档信息",
            case_id=case.id,
            actor_user_id=actor.id,
            detail=data,
        )
        self.db.commit()
        return self._get_case(case.id)

    # ---------- 门禁检查（对外联动） ----------
    def check(self, payload: dict) -> Dict[str, Any]:
        action = payload.get("action")
        case = None
        if payload.get("case_id"):
            case = self._get_case(int(payload["case_id"]))
        elif payload.get("contract_ref"):
            case = (
                self._case_query()
                .options(joinedload(CsgContractCase.nodes))
                .filter(CsgContractCase.contract_ref == payload["contract_ref"])
                .order_by(CsgContractCase.id.desc())
                .first()
            )
        if action == "START_SEAL_APPLICATION":
            return self._check_start_seal(case)
        if action == "REGISTER_SEAL":
            return self._check_register_seal(case, payload)
        if action == "MARK_EFFECTIVE":
            return self._check_mark_effective(case)
        if action == "VERIFY_HASH":
            result = self.verify_hash(payload)
            return {
                "allowed": result["matched"] and not result["tampered"],
                "reason": result["message"],
                "case_id": case.id if case else None,
                "status": case.status if case else None,
                "missing_nodes": [],
                "backdate_risk": result["backdate_risk"],
                "dual_sign_overdue": bool(case.dual_sign_overdue) if case else False,
                "details": result,
            }
        raise ValueError(f"未知 action: {action}")

    def _check_start_seal(self, case: Optional[CsgContractCase]) -> Dict[str, Any]:
        if not case:
            return self._deny("案件不存在，禁止无审批用印")
        missing = self.missing_required_nodes(case)
        if missing:
            return self._deny(
                "未全部通过会签，禁止发起用印申请",
                case,
                missing_nodes=missing,
            )
        if case.status not in ("COUNTERSIGN_PASSED", "SEAL_APPLIED"):
            return self._deny(f"案件状态 {case.status} 不可发起用印", case)
        return self._allow("会签已通过，允许发起用印申请", case)

    def _check_register_seal(
        self, case: Optional[CsgContractCase], payload: dict
    ) -> Dict[str, Any]:
        if not case:
            return self._deny("案件不存在")
        app_id = payload.get("application_id")
        if app_id:
            app = self._get_application(int(app_id))
            if app.status != "APPROVED":
                return self._deny("用印申请未审批通过，禁止登记", case)
        return self._allow("允许保管人登记用印", case)

    def _check_mark_effective(self, case: Optional[CsgContractCase]) -> Dict[str, Any]:
        if not case:
            return self._deny("案件不存在")
        missing = self.missing_required_nodes(case)
        if missing:
            return self._deny("会签未完成，合同不可生效", case, missing_nodes=missing)
        has_dual = any(
            e.file_type == "DUAL_SIGN_SCAN" for e in (case.evidences or [])
        )
        if not has_dual:
            # lazy load evidences if needed
            evidences = (
                self.db.query(CsgEvidenceFile)
                .filter(
                    CsgEvidenceFile.tenant_id == self.tenant_id,
                    CsgEvidenceFile.case_id == case.id,
                    CsgEvidenceFile.file_type == "DUAL_SIGN_SCAN",
                )
                .count()
            )
            if evidences == 0:
                return self._deny("缺少双签扫描件存证，禁止标记生效", case)
        if case.backdate_risk:
            return self._deny(
                "存在倒签风险，需审计复核后方可生效",
                case,
                backdate_risk=True,
            )
        return self._allow("满足生效条件", case)

    def _allow(self, reason: str, case: CsgContractCase) -> Dict[str, Any]:
        return {
            "allowed": True,
            "reason": reason,
            "case_id": case.id,
            "status": case.status,
            "missing_nodes": [],
            "backdate_risk": bool(case.backdate_risk),
            "dual_sign_overdue": bool(case.dual_sign_overdue),
            "details": {},
        }

    def _deny(
        self,
        reason: str,
        case: Optional[CsgContractCase] = None,
        *,
        missing_nodes: Optional[List[str]] = None,
        backdate_risk: bool = False,
    ) -> Dict[str, Any]:
        return {
            "allowed": False,
            "reason": reason,
            "case_id": case.id if case else None,
            "status": case.status if case else None,
            "missing_nodes": missing_nodes or [],
            "backdate_risk": backdate_risk or (bool(case.backdate_risk) if case else False),
            "dual_sign_overdue": bool(case.dual_sign_overdue) if case else False,
            "details": {},
        }

    # ---------- 逾期刷新 / 工作台 / 导出 ----------
    def refresh_overdue_flags(self) -> int:
        now = datetime.now()
        rows = (
            self._case_query()
            .filter(
                CsgContractCase.dual_sign_due_at.isnot(None),
                CsgContractCase.dual_sign_overdue.is_(False),
                CsgContractCase.status.in_(("EVIDENCE_PENDING", "SEALED")),
            )
            .all()
        )
        changed = 0
        for case in rows:
            if case.dual_sign_due_at and case.dual_sign_due_at < now:
                has_scan = (
                    self.db.query(CsgEvidenceFile)
                    .filter(
                        CsgEvidenceFile.tenant_id == self.tenant_id,
                        CsgEvidenceFile.case_id == case.id,
                        CsgEvidenceFile.file_type == "DUAL_SIGN_SCAN",
                    )
                    .count()
                )
                if has_scan == 0:
                    case.dual_sign_overdue = True
                    changed += 1
                    self._audit(
                        "DUAL_SIGN_OVERDUE",
                        "双签扫描件逾期未回传",
                        case_id=case.id,
                        severity="CRITICAL",
                    )
        if changed:
            self.db.commit()
        return changed

    def workbench(self) -> Dict[str, Any]:
        self.refresh_overdue_flags()
        return {
            "pending_countersign": self.list_cases(pending_countersign=True),
            "seal_applications": self.list_seal_applications(),
            "overdue_dual_sign": self.list_cases(overdue_only=True),
            "backdate_risks": self.list_cases(backdate_only=True),
            "seal_assets": self.list_seal_assets(),
        }

    def export_audit_csv(self, case_id: Optional[int] = None) -> str:
        q = self.db.query(CsgAuditEvent).filter(
            CsgAuditEvent.tenant_id == self.tenant_id
        )
        if case_id:
            q = q.filter(CsgAuditEvent.case_id == case_id)
        rows = q.order_by(CsgAuditEvent.id.desc()).limit(2000).all()
        buf = StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            ["id", "case_id", "event_type", "severity", "summary", "actor_user_id", "created_at"]
        )
        for r in rows:
            writer.writerow(
                [
                    r.id,
                    r.case_id,
                    r.event_type,
                    r.severity,
                    r.summary,
                    r.actor_user_id,
                    r.created_at.isoformat() if r.created_at else "",
                ]
            )
        return buf.getvalue()

    def list_audit_events(self, case_id: Optional[int] = None) -> List[CsgAuditEvent]:
        q = self.db.query(CsgAuditEvent).filter(
            CsgAuditEvent.tenant_id == self.tenant_id
        )
        if case_id:
            q = q.filter(CsgAuditEvent.case_id == case_id)
        return q.order_by(CsgAuditEvent.id.desc()).limit(500).all()
