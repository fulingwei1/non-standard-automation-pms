# -*- coding: utf-8 -*-
"""共性缺陷跨项目一键横展服务。"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional, Set

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.ecn.core import Ecn
from app.models.ecn.impact import EcnAffectedMaterial
from app.models.material import BomHeader, BomItem
from app.models.project import Project
from app.services.project_final_acceptance_guard import is_project_finally_accepted
from app.utils.number_generator import generate_sequential_no

# 在制阶段（未终验）
IN_PROGRESS_STAGES = frozenset({"S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8"})
DELIVERED_STAGES = frozenset({"S9", "CLOSED"})


class HorizontalExpandService:
    """按模块/物料编码检索在制与已交付项目，并批量发起关联 ECN。"""

    def __init__(self, db: Session):
        self.db = db

    def _get_ecn(self, ecn_id: int) -> Ecn:
        ecn = self.db.query(Ecn).filter(Ecn.id == ecn_id).first()
        if not ecn:
            raise ValueError(f"ECN {ecn_id} 不存在")
        return ecn

    def _resolve_codes(self, ecn: Ecn) -> List[str]:
        codes: List[str] = []
        if ecn.platform_module_code:
            codes.append(ecn.platform_module_code.strip())
        mats = (
            self.db.query(EcnAffectedMaterial)
            .filter(EcnAffectedMaterial.ecn_id == ecn.id)
            .all()
        )
        for m in mats:
            if m.material_code and m.material_code not in codes:
                codes.append(m.material_code)
        return codes

    def _project_bucket(self, project: Project) -> str:
        if is_project_finally_accepted(self.db, project) or (
            getattr(project, "stage", None) in DELIVERED_STAGES
        ):
            return "DELIVERED"
        return "IN_PROGRESS"

    def find_related_projects(
        self,
        ecn_id: int,
        *,
        material_code: Optional[str] = None,
        module_code: Optional[str] = None,
        tenant_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        ecn = self._get_ecn(ecn_id)
        if not (ecn.is_common_defect or material_code or module_code or ecn.platform_module_code):
            # 允许显式传入编码检索；否则要求标记共性缺陷
            if not self._resolve_codes(ecn):
                raise ValueError("请先标记共性缺陷/平台级改进，或指定模块/物料编码")

        codes = []
        if material_code:
            codes.append(material_code.strip())
        if module_code:
            codes.append(module_code.strip())
        for c in self._resolve_codes(ecn):
            if c not in codes:
                codes.append(c)

        if not codes:
            return {
                "source_ecn_id": ecn_id,
                "codes": [],
                "in_progress": [],
                "delivered": [],
            }

        bom_q = (
            self.db.query(BomHeader, BomItem, Project)
            .join(BomItem, BomItem.bom_id == BomHeader.id)
            .join(Project, Project.id == BomHeader.project_id)
            .filter(
                or_(
                    BomItem.material_code.in_(codes),
                    BomItem.drawing_no.in_(codes),
                )
            )
        )
        if tenant_id is not None:
            bom_q = bom_q.filter(
                or_(Project.tenant_id == tenant_id, Project.tenant_id.is_(None))
            )

        seen: Set[int] = set()
        in_progress: List[Dict[str, Any]] = []
        delivered: List[Dict[str, Any]] = []

        for header, item, project in bom_q.all():
            if project.id == ecn.project_id:
                continue
            if project.id in seen:
                continue
            seen.add(project.id)
            row = {
                "project_id": project.id,
                "project_code": project.project_code,
                "project_name": project.project_name,
                "stage": project.stage,
                "status": project.status,
                "bucket": self._project_bucket(project),
                "matched_material_code": item.material_code,
                "matched_drawing_no": item.drawing_no,
                "bom_no": header.bom_no,
                "bom_version": header.version,
            }
            if row["bucket"] == "DELIVERED":
                delivered.append(row)
            else:
                in_progress.append(row)

        return {
            "source_ecn_id": ecn_id,
            "source_ecn_no": ecn.ecn_no,
            "is_common_defect": bool(ecn.is_common_defect),
            "platform_module_code": ecn.platform_module_code,
            "codes": codes,
            "in_progress": in_progress,
            "delivered": delivered,
            "total": len(in_progress) + len(delivered),
        }

    def mark_common_defect(
        self,
        ecn_id: int,
        *,
        is_common_defect: bool = True,
        platform_module_code: Optional[str] = None,
    ) -> Dict[str, Any]:
        ecn = self._get_ecn(ecn_id)
        ecn.is_common_defect = is_common_defect
        if platform_module_code is not None:
            ecn.platform_module_code = platform_module_code
        self.db.commit()
        self.db.refresh(ecn)
        return {
            "ecn_id": ecn.id,
            "is_common_defect": bool(ecn.is_common_defect),
            "platform_module_code": ecn.platform_module_code,
        }

    def batch_create_related_ecns(
        self,
        ecn_id: int,
        *,
        project_ids: List[int],
        user_id: int,
        tenant_id: Optional[int] = None,
        include_delivered: bool = True,
    ) -> Dict[str, Any]:
        """勾选目标项目后批量发起关联 ECN，记录 source_ecn_id / expand_batch_id。"""
        source = self._get_ecn(ecn_id)
        if not project_ids:
            raise ValueError("请至少勾选一个目标项目")

        batch_id = f"EXP-{datetime.now().strftime('%y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
        source_mats = (
            self.db.query(EcnAffectedMaterial)
            .filter(EcnAffectedMaterial.ecn_id == ecn_id)
            .all()
        )

        created: List[Dict[str, Any]] = []
        skipped: List[Dict[str, Any]] = []

        for pid in project_ids:
            project = self.db.query(Project).filter(Project.id == pid).first()
            if not project:
                skipped.append({"project_id": pid, "reason": "项目不存在"})
                continue
            if tenant_id is not None and project.tenant_id not in (None, tenant_id):
                skipped.append({"project_id": pid, "reason": "租户不匹配"})
                continue
            bucket = self._project_bucket(project)
            if bucket == "DELIVERED" and not include_delivered:
                skipped.append({"project_id": pid, "reason": "已交付项目已排除"})
                continue

            ecn_no = generate_sequential_no(self.db, Ecn, "ecn_no", "ECN")
            child = Ecn(
                tenant_id=tenant_id if tenant_id is not None else source.tenant_id,
                ecn_no=ecn_no,
                ecn_title=f"[横展]{source.ecn_title}",
                ecn_type=source.ecn_type,
                source_type="HORIZONTAL_EXPAND",
                source_no=source.ecn_no,
                source_id=source.id,
                source_ecn_id=source.id,
                expand_batch_id=batch_id,
                is_common_defect=True,
                platform_module_code=source.platform_module_code,
                project_id=project.id,
                change_reason=source.change_reason,
                change_description=(
                    f"由 ECN {source.ecn_no} 共性缺陷横展生成。"
                    f"{source.change_description or ''}"
                ),
                change_scope=source.change_scope or "PARTIAL",
                priority=source.priority or "NORMAL",
                urgency=source.urgency or "NORMAL",
                status="DRAFT",
                applicant_id=user_id,
                created_by=user_id,
                applied_at=datetime.now(),
            )
            self.db.add(child)
            self.db.flush()

            for mat in source_mats:
                self.db.add(
                    EcnAffectedMaterial(
                        tenant_id=child.tenant_id,
                        ecn_id=child.id,
                        material_id=mat.material_id,
                        material_code=mat.material_code,
                        material_name=mat.material_name,
                        specification=mat.specification,
                        change_type=mat.change_type,
                        old_quantity=mat.old_quantity,
                        old_specification=mat.old_specification,
                        new_quantity=mat.new_quantity,
                        new_specification=mat.new_specification,
                        cost_impact=mat.cost_impact,
                        is_obsolete_risk=mat.is_obsolete_risk,
                        status="PENDING",
                    )
                )

            created.append(
                {
                    "ecn_id": child.id,
                    "ecn_no": child.ecn_no,
                    "project_id": project.id,
                    "project_code": project.project_code,
                    "bucket": bucket,
                }
            )

        # 源 ECN 也标记共性缺陷与批次
        source.is_common_defect = True
        if not source.expand_batch_id:
            source.expand_batch_id = batch_id
        self.db.commit()

        return {
            "source_ecn_id": source.id,
            "expand_batch_id": batch_id,
            "created_count": len(created),
            "skipped_count": len(skipped),
            "created": created,
            "skipped": skipped,
        }
