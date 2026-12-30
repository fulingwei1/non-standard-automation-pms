# -*- coding: utf-8 -*-
"""ECN / 现场故障反向挂载模块 + 费用分摊 + 经验审核。"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.pitfall import Pitfall
from app.models.standard_module import (
    AiModuleVersion,
    AiStandardModule,
    ModuleCostAllocation,
    ModuleIssueLink,
)
from app.utils.number_generator import generate_sequential_no


class ModuleIssueLinkService:
    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id

    def link_source(
        self,
        *,
        source_type: str,
        source_id: int,
        module_id: Optional[int] = None,
        module_version_id: Optional[int] = None,
        module_usage_id: Optional[int] = None,
        cause_code: Optional[str] = None,
        severity: Optional[str] = None,
        symptom: Optional[str] = None,
        prevention: Optional[str] = None,
        conditions_json: Optional[Any] = None,
        mark_non_module: bool = False,
        actor_id: Optional[int] = None,
        award_quality: bool = True,
    ) -> ModuleIssueLink:
        st = (source_type or "").upper().strip()
        if st not in {"ECN", "FIELD_ISSUE"}:
            raise HTTPException(status_code=400, detail="source_type 必须是 ECN 或 FIELD_ISSUE")

        if mark_non_module:
            # 非模块/公共问题：外键列保持空，禁止写入不存在的 0 号行
            module_id = None
            module_version_id = None
        else:
            if not module_id or not module_version_id:
                raise HTTPException(
                    status_code=400,
                    detail="关联模块时需提供 module_id 与 module_version_id，或标记非模块问题",
                )
            self._assert_module_version(module_id, module_version_id)

        existing_q = self.db.query(ModuleIssueLink).filter(
            ModuleIssueLink.tenant_id == self.tenant_id,
            ModuleIssueLink.source_type == st,
            ModuleIssueLink.source_id == source_id,
        )
        if module_version_id is None:
            existing_q = existing_q.filter(ModuleIssueLink.module_version_id.is_(None))
        else:
            existing_q = existing_q.filter(
                ModuleIssueLink.module_version_id == module_version_id
            )
        existing = existing_q.first()
        if existing:
            # 现场转 ECN 时合并经验，避免重复计数
            if symptom:
                existing.symptom = symptom
            if prevention:
                existing.prevention = prevention
            if cause_code:
                existing.cause_code = cause_code
            if severity:
                existing.severity = severity
            if conditions_json is not None:
                existing.conditions_json = conditions_json
            self.db.commit()
            self.db.refresh(existing)
            return existing

        link = ModuleIssueLink(
            tenant_id=self.tenant_id,
            source_type=st,
            source_id=source_id,
            module_id=module_id,
            module_version_id=module_version_id,
            module_usage_id=module_usage_id,
            cause_code=cause_code,
            severity=severity,
            conditions_json=conditions_json,
            symptom=symptom,
            prevention=prevention,
            status="OPEN",
        )
        self.db.add(link)
        self.db.commit()
        self.db.refresh(link)

        # Phase 3 M5：高严重度故障/ECN 质量扣分（可追溯到 issue_link / ecn）
        if award_quality:
            try:
                from app.services.standard_module.incentive_service import (
                    ModuleIncentiveService,
                )

                ModuleIncentiveService(self.db, self.tenant_id).award_quality_deduct(
                    link=link
                )
            except Exception:  # noqa: BLE001
                pass
        return link

    def merge_field_to_ecn(
        self, *, field_issue_id: int, ecn_id: int
    ) -> Optional[ModuleIssueLink]:
        """现场问题转 ECN：合并已有模块关联经验，避免重复计数。"""
        field_links = (
            self.db.query(ModuleIssueLink)
            .filter(
                ModuleIssueLink.tenant_id == self.tenant_id,
                ModuleIssueLink.source_type == "FIELD_ISSUE",
                ModuleIssueLink.source_id == field_issue_id,
            )
            .all()
        )
        merged = None
        for fl in field_links:
            # 先标记合并，后续 ECN 关联沿用原现场扣分，避免同一缺陷重复扣分
            was_verified = fl.status == "VERIFIED"
            fl.status = "MERGED_TO_ECN"
            self.db.flush()
            is_non_module = fl.module_id is None or fl.module_version_id is None
            merged = self.link_source(
                source_type="ECN",
                source_id=ecn_id,
                module_id=fl.module_id,
                module_version_id=fl.module_version_id,
                module_usage_id=fl.module_usage_id,
                cause_code=fl.cause_code,
                severity=fl.severity,
                symptom=fl.symptom,
                prevention=fl.prevention,
                conditions_json=fl.conditions_json,
                mark_non_module=is_non_module,
                award_quality=False,
            )
            if was_verified:
                self._carry_verification(fl, merged, force=True)
            self._rehome_allocations(fl.id, merged.id)
        self.db.commit()
        return merged

    def allocate_cost(
        self,
        *,
        issue_link_id: int,
        cost_source_type: str,
        cost_source_id: int,
        canonical_cost_key: str,
        ratio: Decimal,
        amount: Decimal,
        post_acceptance: bool = False,
    ) -> ModuleCostAllocation:
        link = self._get_link(issue_link_id)
        if ratio <= 0 or ratio > 1:
            raise HTTPException(status_code=400, detail="分摊比例必须在 (0, 1] 内")

        key = canonical_cost_key.strip()
        # 同一费用按来源键去重
        dup = (
            self.db.query(ModuleCostAllocation)
            .filter(
                ModuleCostAllocation.tenant_id == self.tenant_id,
                ModuleCostAllocation.canonical_cost_key == key,
                ModuleCostAllocation.issue_link_id == link.id,
            )
            .first()
        )
        if dup:
            raise HTTPException(status_code=400, detail="同一费用来源键已分摊，禁止重复")

        # 同费用键跨 link 也需去重（引用原费用不新建凭证）
        other = (
            self.db.query(ModuleCostAllocation)
            .filter(
                ModuleCostAllocation.tenant_id == self.tenant_id,
                ModuleCostAllocation.canonical_cost_key == key,
                ModuleCostAllocation.issue_link_id != link.id,
            )
            .first()
        )
        if other:
            raise HTTPException(status_code=400, detail="该费用已分摊到其他问题链接")

        existing_ratio = (
            self.db.query(ModuleCostAllocation)
            .filter(
                ModuleCostAllocation.tenant_id == self.tenant_id,
                ModuleCostAllocation.issue_link_id == link.id,
            )
            .all()
        )
        total_ratio = sum((Decimal(str(r.ratio or 0)) for r in existing_ratio), Decimal("0"))
        if total_ratio + Decimal(str(ratio)) > Decimal("1"):
            raise HTTPException(status_code=400, detail="分摊比例合计不得超过 100%")

        # 终验后费用单列，不计入主营成本口径 —— 仅打标，不改原凭证
        row = ModuleCostAllocation(
            tenant_id=self.tenant_id,
            issue_link_id=link.id,
            cost_source_type=cost_source_type,
            cost_source_id=cost_source_id,
            canonical_cost_key=key,
            ratio=Decimal(str(ratio)),
            amount=Decimal(str(amount)).quantize(Decimal("0.01")),
        )
        # 把终验后口径写入 conditions 扩展字段（allocation 表无专用列时附在 key 前缀）
        if post_acceptance and not key.startswith("POST_ACCEPTANCE:"):
            row.canonical_cost_key = f"POST_ACCEPTANCE:{key}"
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def verify_lesson(
        self,
        *,
        module_id: int,
        link_id: int,
        actor_id: int,
        sync_pitfall: bool = True,
    ) -> Dict[str, Any]:
        mod = (
            self.db.query(AiStandardModule)
            .filter(
                AiStandardModule.id == module_id,
                AiStandardModule.tenant_id == self.tenant_id,
            )
            .first()
        )
        if not mod:
            raise HTTPException(status_code=404, detail="标准模块不存在")
        link = self._get_link(link_id)
        if link.module_id is None or int(link.module_id) != int(module_id):
            raise HTTPException(status_code=400, detail="经验链接不属于该模块")

        link.status = "VERIFIED"
        link.verified_by = actor_id
        link.verified_at = datetime.now()

        pitfall = None
        if sync_pitfall:
            pitfall = self._upsert_pitfall(mod, link, actor_id)
            link.pitfall_id = pitfall.id

        self.db.commit()
        self.db.refresh(link)
        return {
            "link_id": link.id,
            "status": link.status,
            "pitfall_id": link.pitfall_id,
            "verified_by": link.verified_by,
        }

    def _upsert_pitfall(
        self, mod: AiStandardModule, link: ModuleIssueLink, actor_id: int
    ) -> Pitfall:
        if link.pitfall_id:
            existing = (
                self.db.query(Pitfall).filter(Pitfall.id == link.pitfall_id).first()
            )
            if existing:
                existing.verified = True
                existing.verify_count = (existing.verify_count or 0) + 1
                existing.status = "VERIFIED"
                return existing

        pitfall_no = generate_sequential_no(
            self.db,
            Pitfall,
            "pitfall_no",
            "PF",
            date_format="%y%m%d",
            seq_length=3,
            separator="-",
            tenant_id=self.tenant_id,
        )
        title = (link.symptom or f"模块经验：{mod.module_name}")[:200]
        pitfall = Pitfall(
            tenant_id=self.tenant_id,
            pitfall_no=pitfall_no,
            title=title,
            description=link.symptom or title,
            solution=link.prevention,
            prevention=link.prevention,
            problem_type=link.cause_code,
            tags=["standard_module", mod.module_name],
            source_type=link.source_type,
            source_ecn_id=link.source_id if link.source_type == "ECN" else None,
            source_issue_id=link.source_id if link.source_type == "FIELD_ISSUE" else None,
            status="VERIFIED",
            verified=True,
            verify_count=1,
            created_by=actor_id,
        )
        self.db.add(pitfall)
        self.db.flush()
        return pitfall

    def _carry_verification(
        self,
        source: ModuleIssueLink,
        target: ModuleIssueLink,
        *,
        force: bool = False,
    ) -> None:
        if not force and source.status != "VERIFIED":
            return
        target.status = "VERIFIED"
        target.verified_by = source.verified_by
        target.verified_at = source.verified_at
        if source.pitfall_id:
            target.pitfall_id = source.pitfall_id
        if source.fixed_in_version_id and not target.fixed_in_version_id:
            target.fixed_in_version_id = source.fixed_in_version_id

    def _rehome_allocations(self, from_link_id: int, to_link_id: int) -> None:
        if from_link_id == to_link_id:
            return
        existing_keys = {
            row.canonical_cost_key
            for row in self.db.query(ModuleCostAllocation)
            .filter(
                ModuleCostAllocation.tenant_id == self.tenant_id,
                ModuleCostAllocation.issue_link_id == to_link_id,
            )
            .all()
        }
        rows = (
            self.db.query(ModuleCostAllocation)
            .filter(
                ModuleCostAllocation.tenant_id == self.tenant_id,
                ModuleCostAllocation.issue_link_id == from_link_id,
            )
            .all()
        )
        for row in rows:
            if row.canonical_cost_key in existing_keys:
                continue
            row.issue_link_id = to_link_id
            existing_keys.add(row.canonical_cost_key)

    def _get_link(self, link_id: int) -> ModuleIssueLink:
        link = (
            self.db.query(ModuleIssueLink)
            .filter(
                ModuleIssueLink.id == link_id,
                ModuleIssueLink.tenant_id == self.tenant_id,
            )
            .first()
        )
        if not link:
            raise HTTPException(status_code=404, detail="模块问题链接不存在")
        return link

    def _assert_module_version(self, module_id: int, version_id: int) -> None:
        mod = (
            self.db.query(AiStandardModule)
            .filter(
                AiStandardModule.id == module_id,
                AiStandardModule.tenant_id == self.tenant_id,
            )
            .first()
        )
        if not mod:
            raise HTTPException(status_code=404, detail="标准模块不存在")
        ver = (
            self.db.query(AiModuleVersion)
            .filter(
                AiModuleVersion.id == version_id,
                AiModuleVersion.tenant_id == self.tenant_id,
                AiModuleVersion.module_id == module_id,
            )
            .first()
        )
        if not ver:
            raise HTTPException(status_code=404, detail="模块版本不存在或不属于该模块")

    def list_links_for_module(self, module_id: int) -> List[ModuleIssueLink]:
        return (
            self.db.query(ModuleIssueLink)
            .filter(
                ModuleIssueLink.tenant_id == self.tenant_id,
                ModuleIssueLink.module_id == module_id,
            )
            .order_by(ModuleIssueLink.id.desc())
            .all()
        )
