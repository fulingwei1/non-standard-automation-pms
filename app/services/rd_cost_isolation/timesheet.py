# -*- coding: utf-8 -*-
"""研发工时敏感词扫描与清洗（ZG-146）"""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional, Sequence, Tuple

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.rd_cost_isolation import (
    RdTimesheetComplianceCheck,
    RdTimesheetKeywordRule,
)
from app.schemas.rd_cost_isolation import (
    KeywordRuleCreate,
    TimesheetCleanRequest,
    TimesheetScanItem,
)
from app.services.rd_cost_isolation.constants import (
    BUILTIN_KEYWORDS,
    RECLASS_ACCOUNT_MAP,
    json_dump,
    tenant_filter,
    to_decimal,
)


class TimesheetMixin:
    db: Session
    tenant_id: int
    user_id: Optional[int]

    def ensure_builtin_keywords(self) -> int:
        created = 0
        for keyword, target in BUILTIN_KEYWORDS:
            exists = (
                tenant_filter(
                    self.db.query(RdTimesheetKeywordRule),
                    RdTimesheetKeywordRule,
                    self.tenant_id,
                )
                .filter(RdTimesheetKeywordRule.keyword == keyword)
                .first()
            )
            if exists:
                continue
            self.db.add(
                RdTimesheetKeywordRule(
                    tenant_id=self.tenant_id,
                    keyword=keyword,
                    category="NON_RD",
                    target_reclass=target,
                    is_active=True,
                    is_builtin=True,
                )
            )
            created += 1
        if created:
            self.db.commit()
        return created

    def create_keyword_rule(self, data: KeywordRuleCreate) -> RdTimesheetKeywordRule:
        self.ensure_builtin_keywords()
        exists = (
            tenant_filter(
                self.db.query(RdTimesheetKeywordRule),
                RdTimesheetKeywordRule,
                self.tenant_id,
            )
            .filter(RdTimesheetKeywordRule.keyword == data.keyword)
            .first()
        )
        if exists:
            raise HTTPException(status_code=400, detail="敏感词已存在")
        row = RdTimesheetKeywordRule(
            tenant_id=self.tenant_id,
            is_builtin=False,
            **data.model_dump(),
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def list_keyword_rules(self) -> List[RdTimesheetKeywordRule]:
        self.ensure_builtin_keywords()
        return (
            tenant_filter(
                self.db.query(RdTimesheetKeywordRule),
                RdTimesheetKeywordRule,
                self.tenant_id,
            )
            .order_by(RdTimesheetKeywordRule.id.asc())
            .all()
        )

    def scan_timesheets(
        self, items: Sequence[TimesheetScanItem]
    ) -> List[RdTimesheetComplianceCheck]:
        rules = [r for r in self.list_keyword_rules() if r.is_active]
        results: List[RdTimesheetComplianceCheck] = []
        for item in items:
            hits, target = self._match_keywords(item.description or "", rules)
            if not hits:
                continue
            v1 = {
                "timesheet_ref": item.timesheet_ref,
                "description": item.description,
                "hours": str(item.hours),
                "account": item.original_account,
                "status": "HIT",
            }
            row = RdTimesheetComplianceCheck(
                tenant_id=self.tenant_id,
                timesheet_ref=item.timesheet_ref,
                employee_name=item.employee_name,
                work_date=item.work_date,
                hours=to_decimal(item.hours),
                description=item.description,
                hit_keywords=json_dump(hits),
                original_account=item.original_account,
                suggested_reclass=target,
                status="HIT",
                v1_snapshot=json_dump(v1),
            )
            self.db.add(row)
            results.append(row)
        self.db.commit()
        for row in results:
            self.db.refresh(row)
        return results

    def _match_keywords(
        self, text: str, rules: Sequence[RdTimesheetKeywordRule]
    ) -> Tuple[List[str], Optional[str]]:
        hits: List[str] = []
        target: Optional[str] = None
        for rule in rules:
            if rule.keyword and rule.keyword in text:
                hits.append(rule.keyword)
                if target is None:
                    target = rule.target_reclass
        return hits, target

    def clean_timesheets(
        self, request: TimesheetCleanRequest
    ) -> List[RdTimesheetComplianceCheck]:
        if request.action not in ("EXCLUDE", "RECLASSIFY"):
            raise HTTPException(status_code=400, detail="无效清洗动作")
        rows = (
            tenant_filter(
                self.db.query(RdTimesheetComplianceCheck),
                RdTimesheetComplianceCheck,
                self.tenant_id,
            )
            .filter(RdTimesheetComplianceCheck.id.in_(request.check_ids))
            .all()
        )
        if not rows:
            raise HTTPException(status_code=404, detail="未找到待清洗记录")
        now = datetime.now()
        for row in rows:
            target = request.target_reclass or row.suggested_reclass or "CONTRACT_FULFILLMENT"
            new_status = "CLEANED" if request.action == "EXCLUDE" else "RECLASSIFIED"
            new_account = (
                None if request.action == "EXCLUDE" else RECLASS_ACCOUNT_MAP.get(target, "1471")
            )
            v2 = {
                "timesheet_ref": row.timesheet_ref,
                "description": row.description,
                "hours": str(row.hours),
                "action": request.action,
                "target_reclass": target,
                "account": new_account,
                "status": new_status,
            }
            row.status = new_status
            row.suggested_reclass = target
            row.v2_snapshot = json_dump(v2)
            row.cleaned_at = now
            row.cleaned_by = self.user_id
        self.db.commit()
        for row in rows:
            self.db.refresh(row)
        return rows

    def list_timesheet_checks(
        self, status_filter: Optional[str] = None
    ) -> List[RdTimesheetComplianceCheck]:
        query = tenant_filter(
            self.db.query(RdTimesheetComplianceCheck),
            RdTimesheetComplianceCheck,
            self.tenant_id,
        )
        if status_filter:
            query = query.filter(RdTimesheetComplianceCheck.status == status_filter)
        return query.order_by(RdTimesheetComplianceCheck.id.desc()).all()
