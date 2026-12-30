# -*- coding: utf-8 -*-
"""工程师复用贡献积分规则、台账、排行榜与 CSV。"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, Optional, Tuple

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.common.query_filters import apply_pagination
from app.models.standard_module import (
    DEFAULT_HIGH_REUSE_THRESHOLD,
    DEFAULT_PUBLISH_POINTS,
    DEFAULT_QUALITY_DEDUCT_CRITICAL,
    DEFAULT_QUALITY_DEDUCT_HIGH,
    DEFAULT_REUSE_POINTS,
    AiModuleVersion,
    AiStandardModule,
    ModuleContributionLedger,
    ModuleIncentiveRule,
    ModuleIssueLink,
    ModuleUsage,
)
from app.services.standard_module.incentive_csv import render_ledger_csv
from app.services.standard_module.incentive_quality import prior_field_deduct
from app.services.standard_module.risk_service import HIGH_SEVERITIES

CRITICAL_SEVERITIES = {"critical", "CRITICAL", "S1"}
NON_REUSE_DECISIONS = {"NON_REUSE", "CUSTOM", "拒绝复用"}


class ModuleIncentiveService:
    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id

    def _find_rules(self) -> Optional[ModuleIncentiveRule]:
        return (
            self.db.query(ModuleIncentiveRule)
            .filter(ModuleIncentiveRule.tenant_id == self.tenant_id)
            .first()
        )

    def get_or_create_rules(self) -> ModuleIncentiveRule:
        """按租户懒创建默认积分规则；并发竞态下吞掉 UNIQUE 冲突并重读。"""
        row = self._find_rules()
        if row:
            return row
        row = ModuleIncentiveRule(
            tenant_id=self.tenant_id,
            publish_points=Decimal(str(DEFAULT_PUBLISH_POINTS)),
            cross_project_reuse_points=Decimal(str(DEFAULT_REUSE_POINTS)),
            quality_deduct_high=Decimal(str(DEFAULT_QUALITY_DEDUCT_HIGH)),
            quality_deduct_critical=Decimal(str(DEFAULT_QUALITY_DEDUCT_CRITICAL)),
            high_reuse_threshold=Decimal(str(DEFAULT_HIGH_REUSE_THRESHOLD)),
            is_active=True,
        )
        self.db.add(row)
        try:
            self.db.commit()
        except IntegrityError:
            # 并发请求同时 insert 时命中 tenant_id UNIQUE；回滚后取胜者行
            self.db.rollback()
            existing = self._find_rules()
            if existing:
                return existing
            raise
        self.db.refresh(row)
        return row

    def update_rules(self, payload: Dict[str, Any]) -> ModuleIncentiveRule:
        row = self.get_or_create_rules()
        for key in (
            "publish_points",
            "cross_project_reuse_points",
            "quality_deduct_high",
            "quality_deduct_critical",
            "high_reuse_threshold",
            "is_active",
        ):
            if key in payload and payload[key] is not None:
                setattr(row, key, payload[key])
        thr = Decimal(str(row.high_reuse_threshold or 0))
        if thr <= 0 or thr > 1:
            raise HTTPException(status_code=400, detail="高复用阈值须在 (0, 1] 内")
        self.db.commit()
        self.db.refresh(row)
        return row

    def rules_dict(self, row: Optional[ModuleIncentiveRule] = None) -> Dict[str, Any]:
        r = row or self.get_or_create_rules()
        return {
            "tenant_id": r.tenant_id,
            "publish_points": float(r.publish_points or 0),
            "cross_project_reuse_points": float(r.cross_project_reuse_points or 0),
            "quality_deduct_high": float(r.quality_deduct_high or 0),
            "quality_deduct_critical": float(r.quality_deduct_critical or 0),
            "high_reuse_threshold": float(r.high_reuse_threshold or 0),
            "is_active": bool(r.is_active),
        }

    def award_publish(
        self,
        *,
        version: AiModuleVersion,
        engineer_id: Optional[int],
        event_at: Optional[datetime] = None,
    ) -> Optional[ModuleContributionLedger]:
        if not engineer_id:
            return None
        rules = self.get_or_create_rules()
        if not rules.is_active:
            return None
        points = Decimal(str(rules.publish_points or 0))
        if points == 0:
            return None
        dedupe = f"PUBLISH:VERSION:{version.id}"
        return self._insert_ledger(
            engineer_id=int(engineer_id),
            score_type="PUBLISH",
            points=points,
            module_id=version.module_id,
            module_version_id=version.id,
            source_project_id=version.source_project_id,
            source_ref_type="VERSION",
            source_ref_id=version.id,
            dedupe_key=dedupe,
            event_at=event_at,
            remark=f"模块版本 {version.version} 发布上线",
        )

    def award_cross_project_reuse(
        self,
        *,
        usage: ModuleUsage,
        event_at: Optional[datetime] = None,
    ) -> Optional[ModuleContributionLedger]:
        if not usage.module_id or not usage.project_id:
            return None
        if (usage.decision or "").upper() in NON_REUSE_DECISIONS:
            return None
        rules = self.get_or_create_rules()
        if not rules.is_active:
            return None

        mod = (
            self.db.query(AiStandardModule)
            .filter(
                AiStandardModule.id == usage.module_id,
                AiStandardModule.tenant_id == self.tenant_id,
            )
            .first()
        )
        if not mod:
            return None

        # 仅跨项目：用法项目 ≠ 模块来源项目（版本 source_project）且 ≠ 自身作者项目
        source_project_ids = set()
        if usage.module_version_id:
            ver = (
                self.db.query(AiModuleVersion)
                .filter(
                    AiModuleVersion.id == usage.module_version_id,
                    AiModuleVersion.tenant_id == self.tenant_id,
                )
                .first()
            )
            if ver and ver.source_project_id:
                source_project_ids.add(int(ver.source_project_id))
        if int(usage.project_id) in source_project_ids:
            return None

        engineer_id = mod.owner_id or mod.created_by
        if not engineer_id:
            return None

        points = Decimal(str(rules.cross_project_reuse_points or 0))
        if points == 0:
            return None
        # 防刷：同一项目同模块只计一次
        dedupe = f"REUSE:MODULE:{usage.module_id}:PROJECT:{usage.project_id}"
        return self._insert_ledger(
            engineer_id=int(engineer_id),
            score_type="CROSS_PROJECT_REUSE",
            points=points,
            module_id=usage.module_id,
            module_version_id=usage.module_version_id,
            source_project_id=usage.project_id,
            source_ref_type="USAGE",
            source_ref_id=usage.id,
            dedupe_key=dedupe,
            event_at=event_at,
            remark=f"reuse module={usage.module_id} project={usage.project_id}",
        )

    def award_quality_deduct(
        self,
        *,
        link: ModuleIssueLink,
        event_at: Optional[datetime] = None,
    ) -> Optional[ModuleContributionLedger]:
        if (link.status or "").upper() == "MERGED_TO_ECN":
            return None
        severity = (link.severity or "").strip()
        if severity not in HIGH_SEVERITIES and severity not in CRITICAL_SEVERITIES:
            return None
        if not link.module_id:
            return None

        rules = self.get_or_create_rules()
        if not rules.is_active:
            return None

        mod = (
            self.db.query(AiStandardModule)
            .filter(
                AiStandardModule.id == link.module_id,
                AiStandardModule.tenant_id == self.tenant_id,
            )
            .first()
        )
        if not mod:
            return None
        engineer_id = mod.owner_id or mod.created_by
        if not engineer_id:
            return None

        is_critical = severity in CRITICAL_SEVERITIES
        points = Decimal(
            str(
                rules.quality_deduct_critical
                if is_critical
                else rules.quality_deduct_high
            )
        )
        if points == 0:
            return None

        ref_type = "ISSUE_LINK"
        ref_id = link.id
        if link.source_type == "ECN":
            ref_type = "ECN"
            ref_id = link.source_id
            prior = prior_field_deduct(self.db, self.tenant_id, link)
            if prior:
                return prior
        dedupe = f"QUALITY:{link.source_type}:{link.source_id}:VER:{link.module_version_id or 0}"
        return self._insert_ledger(
            engineer_id=int(engineer_id),
            score_type="QUALITY_DEDUCT",
            points=points,
            module_id=link.module_id,
            module_version_id=link.module_version_id,
            source_project_id=None,
            source_ref_type=ref_type,
            source_ref_id=ref_id,
            dedupe_key=dedupe,
            event_at=event_at,
            remark=(
                f"质量扣分 severity={severity} issue_link={link.id} "
                f"source={link.source_type}:{link.source_id}"
            ),
        )

    def _insert_ledger(
        self,
        *,
        engineer_id: int,
        score_type: str,
        points: Decimal,
        module_id: Optional[int],
        module_version_id: Optional[int],
        source_project_id: Optional[int],
        source_ref_type: Optional[str],
        source_ref_id: Optional[int],
        dedupe_key: str,
        event_at: Optional[datetime],
        remark: Optional[str],
    ) -> Optional[ModuleContributionLedger]:
        existing = (
            self.db.query(ModuleContributionLedger)
            .filter(
                ModuleContributionLedger.tenant_id == self.tenant_id,
                ModuleContributionLedger.dedupe_key == dedupe_key,
            )
            .first()
        )
        if existing:
            return existing

        when = event_at or datetime.now()
        if isinstance(when, date) and not isinstance(when, datetime):
            when = datetime.combine(when, datetime.min.time())
        year, month = when.year, when.month
        quarter = (month - 1) // 3 + 1
        row = ModuleContributionLedger(
            tenant_id=self.tenant_id,
            engineer_id=engineer_id,
            score_type=score_type,
            points=Decimal(str(points)).quantize(Decimal("0.01")),
            module_id=module_id,
            module_version_id=module_version_id,
            source_project_id=source_project_id,
            source_ref_type=source_ref_type,
            source_ref_id=source_ref_id,
            dedupe_key=dedupe_key[:160],
            period_year=year,
            period_month=month,
            period_quarter=quarter,
            remark=remark,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def leaderboard(
        self,
        *,
        period: str = "month",
        year: Optional[int] = None,
        month: Optional[int] = None,
        quarter: Optional[int] = None,
        limit: int = 50,
    ) -> Dict[str, Any]:
        year, month, quarter = self._resolve_period(period, year, month, quarter)
        q = self.db.query(
            ModuleContributionLedger.engineer_id,
            func.sum(ModuleContributionLedger.points).label("total_points"),
            func.count(ModuleContributionLedger.id).label("entry_count"),
        ).filter(ModuleContributionLedger.tenant_id == self.tenant_id)

        q = self._apply_period_filter(q, period, year, month, quarter)
        rows = (
            q.group_by(ModuleContributionLedger.engineer_id)
            .order_by(func.sum(ModuleContributionLedger.points).desc())
            .limit(max(1, min(limit, 200)))
            .all()
        )
        items = []
        for idx, r in enumerate(rows, start=1):
            name = self._engineer_name(r.engineer_id)
            items.append(
                {
                    "rank": idx,
                    "engineer_id": r.engineer_id,
                    "engineer_name": name,
                    "total_points": float(r.total_points or 0),
                    "entry_count": int(r.entry_count or 0),
                }
            )
        return {
            "period": period,
            "year": year,
            "month": month,
            "quarter": quarter,
            "items": items,
        }

    def ledger_entries(
        self,
        *,
        period: str = "month",
        year: Optional[int] = None,
        month: Optional[int] = None,
        quarter: Optional[int] = None,
        engineer_id: Optional[int] = None,
        pagination=None,
    ) -> Dict[str, Any]:
        year, month, quarter = self._resolve_period(period, year, month, quarter)
        q = self.db.query(ModuleContributionLedger).filter(
            ModuleContributionLedger.tenant_id == self.tenant_id
        )
        q = self._apply_period_filter(q, period, year, month, quarter)
        if engineer_id:
            q = q.filter(ModuleContributionLedger.engineer_id == engineer_id)
        total = q.count()
        q = q.order_by(ModuleContributionLedger.id.desc())
        if pagination is not None:
            q = apply_pagination(q, pagination.offset, pagination.limit)
        rows = q.all()
        payload = {
            "period": period,
            "year": year,
            "month": month,
            "quarter": quarter,
            "total": total,
            "items": [self._ledger_dict(r) for r in rows],
        }
        if pagination is not None:
            payload.update(pagination.to_response(payload["items"], total))
        return payload

    def export_csv(
        self,
        *,
        period: str = "month",
        year: Optional[int] = None,
        month: Optional[int] = None,
        quarter: Optional[int] = None,
    ) -> Tuple[str, str]:
        data = self.ledger_entries(period=period, year=year, month=month, quarter=quarter)
        return render_ledger_csv(period, data)

    def _ledger_dict(self, row: ModuleContributionLedger) -> Dict[str, Any]:
        return {
            "id": row.id,
            "engineer_id": row.engineer_id,
            "engineer_name": self._engineer_name(row.engineer_id),
            "score_type": row.score_type,
            "points": float(row.points or 0),
            "module_id": row.module_id,
            "module_version_id": row.module_version_id,
            "source_project_id": row.source_project_id,
            "source_ref_type": row.source_ref_type,
            "source_ref_id": row.source_ref_id,
            "dedupe_key": row.dedupe_key,
            "period_year": row.period_year,
            "period_month": row.period_month,
            "period_quarter": row.period_quarter,
            "remark": row.remark,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }

    def _engineer_name(self, engineer_id: int) -> str:
        try:
            from app.models.user import User

            u = self.db.query(User).filter(User.id == engineer_id).first()
            if u:
                return (
                    getattr(u, "real_name", None)
                    or getattr(u, "username", None)
                    or str(engineer_id)
                )
        except Exception:  # noqa: BLE001
            pass
        return str(engineer_id)

    @staticmethod
    def _resolve_period(period, year, month, quarter):
        today = date.today()
        y = int(year or today.year)
        p = (period or "month").lower()
        if p == "year":
            return y, None, None
        if p == "quarter":
            q = int(quarter or ((today.month - 1) // 3 + 1))
            if q < 1 or q > 4:
                raise HTTPException(status_code=400, detail="quarter 须为 1-4")
            return y, None, q
        m = int(month or today.month)
        if m < 1 or m > 12:
            raise HTTPException(status_code=400, detail="month 须为 1-12")
        return y, m, (m - 1) // 3 + 1

    @staticmethod
    def _apply_period_filter(query, period, year, month, quarter):
        p = (period or "month").lower()
        query = query.filter(ModuleContributionLedger.period_year == year)
        if p == "year":
            return query
        if p == "quarter":
            return query.filter(ModuleContributionLedger.period_quarter == quarter)
        return query.filter(ModuleContributionLedger.period_month == month)

