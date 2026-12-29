# -*- coding: utf-8 -*-
"""现场调试问题上报、转 ECN、知识沉淀。"""

from datetime import datetime
from typing import List, Optional, Tuple

from sqlalchemy.orm import Session

from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.models.ecn import Ecn
from app.models.field_commissioning import (
    FieldCommissioningKnowledge,
    FieldIssue,
    FieldTask,
)
from app.modules.ecn.api.utils import generate_ecn_no
from app.schemas.field_commissioning import IssueClose, IssueCreate, IssueEcnRequest
from app.services.field_commissioning.constants import ISSUE_CATEGORIES, ISSUE_SEVERITIES
from app.utils.number_generator import generate_sequential_no


class FieldIssueService:
    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id

    def _get_task(self, task_id: int) -> FieldTask:
        task = (
            self.db.query(FieldTask)
            .filter(FieldTask.id == task_id, FieldTask.tenant_id == self.tenant_id)
            .first()
        )
        if not task:
            raise ValueError("现场调试任务不存在")
        return task

    def get_issue(self, issue_id: int) -> FieldIssue:
        issue = (
            self.db.query(FieldIssue)
            .filter(FieldIssue.id == issue_id, FieldIssue.tenant_id == self.tenant_id)
            .first()
        )
        if not issue:
            raise ValueError("现场调试问题不存在")
        return issue

    def report_issue(
        self, task_id: int, data: IssueCreate, reported_by: str
    ) -> FieldIssue:
        task = self._get_task(task_id)
        if data.category not in ISSUE_CATEGORIES:
            raise ValueError("category 无效")
        if data.severity not in ISSUE_SEVERITIES:
            raise ValueError("severity 无效")

        now = datetime.now()
        issue = FieldIssue(
            tenant_id=self.tenant_id,
            task_id=task.id,
            title=data.title,
            description=data.description.strip(),
            category=data.category,
            responsible_dept=data.responsible_dept,
            photo_url=data.photo_url,
            attachment_urls=data.attachment_urls,
            severity=data.severity,
            status="open",
            reported_by=reported_by,
            reported_at=now,
            machine_model=data.machine_model,
            module_tag=data.module_tag,
        )
        self.db.add(issue)
        if task.status == "pending":
            from app.core.state_machine.exceptions import (
                InvalidStateTransitionError,
                StateMachineValidationError,
            )
            from app.core.state_machine.field_task import transition_field_task_status

            try:
                transition_field_task_status(self.db, task, "in_progress")
            except (InvalidStateTransitionError, StateMachineValidationError) as exc:
                raise ValueError(str(exc)) from exc
        task.progress_note = data.description.strip()
        self.db.commit()
        self.db.refresh(issue)
        self._maybe_link_module(
            source_type="FIELD_ISSUE",
            source_id=issue.id,
            data=data,
            symptom=issue.description,
        )
        return issue

    def escalate_to_ecn(
        self, issue_id: int, data: IssueEcnRequest, applicant
    ) -> tuple[FieldIssue, Ecn]:
        issue = self.get_issue(issue_id)
        task = self._get_task(issue.task_id)
        if not task.project_id:
            raise ValueError("任务未关联项目，无法发起 ECN")

        if data.link_existing_ecn_id:
            ecn = (
                self.db.query(Ecn)
                .filter(Ecn.id == data.link_existing_ecn_id)
                .first()
            )
            if not ecn:
                raise ValueError("ECN 不存在")
            if ecn.project_id and ecn.project_id != task.project_id:
                raise ValueError("ECN 不属于同一项目")
            issue.ecn_id = ecn.id
            issue.ecn_no = ecn.ecn_no
            self.db.commit()
            self.db.refresh(issue)
            return issue, ecn

        ecn_no = generate_ecn_no(self.db)
        title = data.ecn_title or (issue.title or f"现场调试问题转ECN：{task.task_no}")
        ecn = Ecn(
            ecn_no=ecn_no,
            ecn_title=title,
            ecn_type=data.ecn_type,
            source_type="FIELD_ISSUE",
            source_no=task.task_no,
            source_id=issue.id,
            project_id=task.project_id,
            machine_id=task.machine_id,
            change_reason=data.change_reason or issue.description,
            change_description=data.change_description or issue.description,
            change_scope=data.change_scope,
            priority=data.priority or "NORMAL",
            urgency=data.urgency or "NORMAL",
            status="DRAFT",
            current_step="DRAFT",
            applicant_id=getattr(applicant, "id", None),
            applicant_name=getattr(applicant, "real_name", None)
            or getattr(applicant, "username", None),
            applicant_dept=getattr(applicant, "department", None),
            created_by=getattr(applicant, "id", None),
        )
        self.db.add(ecn)
        self.db.flush()
        issue.ecn_id = ecn.id
        issue.ecn_no = ecn.ecn_no
        if issue.status == "open":
            issue.status = "in_progress"
        self.db.commit()
        self.db.refresh(issue)
        self.db.refresh(ecn)
        # 转 ECN：合并现场问题已有模块经验，避免重复计数
        from app.services.standard_module.issue_link_service import ModuleIssueLinkService

        link_svc = ModuleIssueLinkService(self.db, self.tenant_id)
        link_svc.merge_field_to_ecn(field_issue_id=issue.id, ecn_id=ecn.id)
        if getattr(data, "module_id", None) or getattr(data, "mark_non_module", False):
            link_svc.link_source(
                source_type="ECN",
                source_id=ecn.id,
                module_id=getattr(data, "module_id", None),
                module_version_id=getattr(data, "module_version_id", None),
                mark_non_module=bool(getattr(data, "mark_non_module", False)),
                symptom=issue.description,
                severity=issue.severity,
            )
        return issue, ecn

    def close_issue(
        self, issue_id: int, data: IssueClose, actor_id: Optional[int] = None
    ) -> tuple[FieldIssue, Optional[FieldCommissioningKnowledge]]:
        issue = self.get_issue(issue_id)
        now = datetime.now()
        issue.status = "closed"
        issue.resolved_at = now
        if data.resolution_note is not None:
            issue.resolution_note = data.resolution_note
        if data.root_cause is not None:
            issue.root_cause = data.root_cause
        if data.solution is not None:
            issue.solution = data.solution

        knowledge = None
        if data.deposit_knowledge:
            knowledge = self._deposit_knowledge(issue, actor_id)
            issue.knowledge_entry_id = knowledge.id

        self.db.commit()
        self.db.refresh(issue)
        if knowledge:
            self.db.refresh(knowledge)
        self._maybe_link_module(
            source_type="FIELD_ISSUE",
            source_id=issue.id,
            data=data,
            symptom=issue.description or issue.solution,
        )
        return issue, knowledge

    def _maybe_link_module(
        self, *, source_type: str, source_id: int, data, symptom: Optional[str]
    ) -> None:
        module_id = getattr(data, "module_id", None)
        mark_non_module = bool(getattr(data, "mark_non_module", False))
        if not module_id and not mark_non_module:
            return
        from app.services.standard_module.issue_link_service import ModuleIssueLinkService

        ModuleIssueLinkService(self.db, self.tenant_id).link_source(
            source_type=source_type,
            source_id=source_id,
            module_id=module_id,
            module_version_id=getattr(data, "module_version_id", None),
            mark_non_module=mark_non_module,
            symptom=symptom,
            severity=getattr(data, "severity", None),
        )

    def search_knowledge(
        self,
        *,
        keyword: Optional[str] = None,
        machine_model: Optional[str] = None,
        category: Optional[str] = None,
        offset: int = 0,
        limit: int = 20,
    ) -> Tuple[List[FieldCommissioningKnowledge], int]:
        query = self.db.query(FieldCommissioningKnowledge).filter(
            FieldCommissioningKnowledge.tenant_id == self.tenant_id
        )
        if machine_model:
            query = apply_keyword_filter(
                query,
                FieldCommissioningKnowledge,
                machine_model,
                ["machine_model"],
            )
        if category:
            query = query.filter(FieldCommissioningKnowledge.category == category)
        query = apply_keyword_filter(
            query,
            FieldCommissioningKnowledge,
            keyword,
            ["title", "symptom", "root_cause", "solution", "module_tag", "tags"],
        )
        query = query.order_by(FieldCommissioningKnowledge.id.desc())
        total = query.count()
        rows = apply_pagination(query, offset, limit).all()
        return rows, total

    def _deposit_knowledge(
        self, issue: FieldIssue, actor_id: Optional[int]
    ) -> FieldCommissioningKnowledge:
        task = self._get_task(issue.task_id)
        entry_no = generate_sequential_no(
            self.db,
            FieldCommissioningKnowledge,
            "entry_no",
            "FCK",
            date_format="%y%m%d",
            seq_length=3,
            separator="-",
            tenant_id=self.tenant_id,
        )
        tags = ",".join(
            t for t in [issue.category, issue.machine_model, issue.module_tag] if t
        )
        knowledge = FieldCommissioningKnowledge(
            tenant_id=self.tenant_id,
            entry_no=entry_no,
            title=issue.title or (issue.description[:80] if issue.description else "调试问题"),
            symptom=issue.description,
            root_cause=issue.root_cause,
            solution=issue.solution or issue.resolution_note,
            category=issue.category,
            machine_model=issue.machine_model,
            module_tag=issue.module_tag,
            source_issue_id=issue.id,
            source_task_id=task.id,
            source_project_id=task.project_id,
            tags=tags or None,
            created_by=actor_id,
        )
        self.db.add(knowledge)
        self.db.flush()
        return knowledge
