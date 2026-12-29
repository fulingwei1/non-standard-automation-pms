# -*- coding: utf-8 -*-
"""强制分布规则与校准看板服务。"""

import json
from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.models.performance import (
    CalibrationAdjustment,
    CalibrationSession,
    ForcedDistributionRule,
    PerformanceResult,
)
from app.schemas.performance_loop import (
    CalibrationAdjustmentCreate,
    CalibrationSessionCreate,
    ConfirmCalibrationRequest,
    ForcedDistributionRuleCreate,
    ForcedDistributionRuleUpdate,
)
from app.services.performance_loop.settings_service import (
    FEATURE_FORCED_DISTRIBUTION,
    PerformanceLoopSettingsService,
)

# PerformanceResult.level 映射到 S/A/B/C/D
_LEVEL_MAP = {
    "S": "S",
    "EXCELLENT": "A",
    "A": "A",
    "GOOD": "B",
    "B": "B",
    "QUALIFIED": "C",
    "C": "C",
    "NEEDS_IMPROVEMENT": "D",
    "POOR": "D",
    "D": "D",
    "AVERAGE": "C",
}

LEVELS = ("S", "A", "B", "C", "D")


def normalize_level(raw: Optional[str]) -> str:
    if not raw:
        return "B"
    return _LEVEL_MAP.get(str(raw).upper(), "B")


class ForcedDistributionService:
    def __init__(self, db: Session):
        self.db = db
        self.settings_svc = PerformanceLoopSettingsService(db)

    # ---------- 规则 ----------

    def create_rule(
        self,
        tenant_id: Optional[int],
        data: ForcedDistributionRuleCreate,
        user_id: int,
    ) -> ForcedDistributionRule:
        self.settings_svc.require_feature(tenant_id, FEATURE_FORCED_DISTRIBUTION)
        rule = ForcedDistributionRule(
            tenant_id=tenant_id,
            scope_type=data.scope_type,
            scope_id=data.scope_id,
            period=data.period,
            period_type=data.period_type,
            s_min=data.s_min,
            s_max=data.s_max,
            a_min=data.a_min,
            a_max=data.a_max,
            b_min=data.b_min,
            b_max=data.b_max,
            c_min=data.c_min,
            c_max=data.c_max,
            d_min=data.d_min,
            d_max=data.d_max,
            small_team_threshold=data.small_team_threshold,
            is_active=True,
            created_by=user_id,
            remark=data.remark,
        )
        self.db.add(rule)
        self.db.commit()
        self.db.refresh(rule)
        return rule

    def update_rule(
        self,
        tenant_id: Optional[int],
        rule_id: int,
        data: ForcedDistributionRuleUpdate,
    ) -> ForcedDistributionRule:
        self.settings_svc.require_feature(tenant_id, FEATURE_FORCED_DISTRIBUTION)
        rule = self._get_rule(rule_id, tenant_id)
        for key, value in data.model_dump(exclude_unset=True).items():
            setattr(rule, key, value)
        self.db.commit()
        self.db.refresh(rule)
        return rule

    def list_rules(
        self,
        tenant_id: Optional[int],
        period: Optional[str] = None,
        offset: int = 0,
        limit: int = 20,
    ) -> Tuple[List[ForcedDistributionRule], int]:
        query = self.db.query(ForcedDistributionRule)
        if tenant_id is not None:
            query = query.filter(ForcedDistributionRule.tenant_id == tenant_id)
        if period:
            query = query.filter(ForcedDistributionRule.period == period)
        total = query.count()
        items = query.order_by(ForcedDistributionRule.id.desc()).offset(offset).limit(limit).all()
        return items, total

    def find_rule(
        self,
        tenant_id: Optional[int],
        period: str,
        scope_type: str = "COMPANY",
        scope_id: Optional[int] = None,
    ) -> Optional[ForcedDistributionRule]:
        query = self.db.query(ForcedDistributionRule).filter(
            ForcedDistributionRule.period == period,
            ForcedDistributionRule.scope_type == scope_type,
            ForcedDistributionRule.is_active.is_(True),
        )
        if tenant_id is not None:
            query = query.filter(ForcedDistributionRule.tenant_id == tenant_id)
        if scope_id is not None:
            query = query.filter(ForcedDistributionRule.scope_id == scope_id)
        else:
            query = query.filter(ForcedDistributionRule.scope_id.is_(None))
        return query.first()

    # ---------- 分布看板 ----------

    def build_board(
        self,
        tenant_id: Optional[int],
        period: str,
        scope_type: str = "COMPANY",
        scope_id: Optional[int] = None,
        levels: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """实时计算各等级分布 vs 目标比例。

        levels 可直接传入（来自校准调档后），否则从 PerformanceResult 聚合。
        开关关闭时仍可读看板（只读），不抛错。
        """
        rule = self.find_rule(tenant_id, period, scope_type, scope_id)
        if levels is None:
            levels = self._collect_levels_from_results(period)

        total = len(levels)
        distribution = {lv: 0 for lv in LEVELS}
        for lv in levels:
            key = normalize_level(lv)
            distribution[key] = distribution.get(key, 0) + 1

        percentages = {
            lv: round((distribution[lv] / total * 100) if total else 0.0, 2) for lv in LEVELS
        }
        targets = self._rule_targets(rule)
        threshold = rule.small_team_threshold if rule else 5
        small_team_exempt = total < threshold
        warnings = []
        if not small_team_exempt and rule:
            warnings = self._compute_warnings(percentages, targets)

        return {
            "period": period,
            "scope_type": scope_type,
            "scope_id": scope_id,
            "total_count": total,
            "small_team_exempt": small_team_exempt,
            "distribution": distribution,
            "percentages": percentages,
            "targets": targets,
            "warnings": warnings,
            "rule_id": rule.id if rule else None,
        }

    def validate_distribution(
        self,
        tenant_id: Optional[int],
        period: str,
        scope_type: str = "COMPANY",
        scope_id: Optional[int] = None,
        levels: Optional[List[str]] = None,
        executive_override: bool = False,
        override_reason: Optional[str] = None,
    ) -> Dict[str, Any]:
        """强制分布校验。

        - 开关关闭：不拦截，返回 skipped=True
        - 小团队豁免：passed=True, exempt=True
        - 高管特批：需提供原因
        - 超标：passed=False + warnings
        """
        if not self.settings_svc.is_feature_enabled(tenant_id, FEATURE_FORCED_DISTRIBUTION):
            return {
                "passed": True,
                "skipped": True,
                "detail": "强制分布未启用，跳过校验",
            }

        board = self.build_board(tenant_id, period, scope_type, scope_id, levels=levels)
        if board["small_team_exempt"]:
            return {
                "passed": True,
                "exempt": True,
                "detail": f"人数 {board['total_count']} 小于阈值，豁免强制分布",
                "board": board,
            }

        if executive_override:
            if not override_reason or not str(override_reason).strip():
                return {
                    "passed": False,
                    "detail": "高管特批放行必须填写原因",
                    "board": board,
                }
            return {
                "passed": True,
                "override": True,
                "detail": "高管特批放行",
                "board": board,
            }

        if board["warnings"]:
            return {
                "passed": False,
                "detail": "强制分布超标，请调档或申请特批",
                "board": board,
            }
        return {"passed": True, "detail": "分布符合规则", "board": board}

    # ---------- 校准会 ----------

    def create_session(
        self,
        tenant_id: Optional[int],
        data: CalibrationSessionCreate,
        user_id: int,
    ) -> CalibrationSession:
        self.settings_svc.require_feature(tenant_id, FEATURE_FORCED_DISTRIBUTION)
        board = self.build_board(
            tenant_id, data.period, data.scope_type, data.scope_id
        )
        session = CalibrationSession(
            tenant_id=tenant_id,
            title=data.title,
            period=data.period,
            scope_type=data.scope_type,
            scope_id=data.scope_id,
            rule_id=data.rule_id or board.get("rule_id"),
            status="DRAFT",
            meeting_at=data.meeting_at,
            facilitator_id=user_id,
            participants=data.participants,
            notes=data.notes,
            distribution_snapshot=json.dumps(board["distribution"], ensure_ascii=False),
            warning_snapshot=json.dumps(board["warnings"], ensure_ascii=False),
            created_by=user_id,
        )
        self.db.add(session)
        self.db.commit()
        self.db.refresh(session)
        return session

    def add_adjustments(
        self,
        tenant_id: Optional[int],
        session_id: int,
        items: List[CalibrationAdjustmentCreate],
        user_id: int,
    ) -> CalibrationSession:
        self.settings_svc.require_feature(tenant_id, FEATURE_FORCED_DISTRIBUTION)
        session = self._get_session(session_id, tenant_id)
        if session.status in ("PUBLISHED", "CANCELLED"):
            raise ValueError("已发布或已取消的校准会不可再调档")
        for item in items:
            self.db.add(
                CalibrationAdjustment(
                    tenant_id=tenant_id,
                    session_id=session.id,
                    employee_id=item.employee_id,
                    result_id=item.result_id,
                    from_level=item.from_level,
                    to_level=normalize_level(item.to_level),
                    from_score=item.from_score,
                    to_score=item.to_score,
                    reason=item.reason,
                    adjusted_by=user_id,
                )
            )
        session.status = "IN_PROGRESS"
        # 刷新分布快照
        levels = [normalize_level(a.to_level) for a in session.adjustments] + [
            normalize_level(i.to_level) for i in items
        ]
        # 若仅有调档记录，用调档后等级；否则与结果合并较复杂，这里以调档清单为准
        board = self.build_board(
            tenant_id,
            session.period,
            session.scope_type,
            session.scope_id,
            levels=levels if levels else None,
        )
        session.distribution_snapshot = json.dumps(board["distribution"], ensure_ascii=False)
        session.warning_snapshot = json.dumps(board["warnings"], ensure_ascii=False)
        self.db.commit()
        self.db.refresh(session)
        return session

    def confirm_session(
        self,
        tenant_id: Optional[int],
        session_id: int,
        payload: ConfirmCalibrationRequest,
        user_id: int,
    ) -> CalibrationSession:
        """最终确认：开关开启时做强制分布校验。"""
        self.settings_svc.require_feature(tenant_id, FEATURE_FORCED_DISTRIBUTION)
        session = self._get_session(session_id, tenant_id)
        levels = [a.to_level for a in session.adjustments] or None
        result = self.validate_distribution(
            tenant_id,
            session.period,
            session.scope_type,
            session.scope_id,
            levels=levels,
            executive_override=payload.executive_override,
            override_reason=payload.override_reason,
        )
        if not result.get("passed"):
            raise ValueError(result.get("detail") or "强制分布校验未通过")

        if payload.executive_override:
            session.executive_override = True
            session.override_reason = payload.override_reason
            session.override_by = user_id
            session.override_at = datetime.utcnow()

        session.status = "CONFIRMED"
        session.confirmed_by = user_id
        session.confirmed_at = datetime.utcnow()
        if result.get("board"):
            session.distribution_snapshot = json.dumps(
                result["board"]["distribution"], ensure_ascii=False
            )
            session.warning_snapshot = json.dumps(
                result["board"]["warnings"], ensure_ascii=False
            )
        self.db.commit()
        self.db.refresh(session)
        return session

    def publish_session(
        self, tenant_id: Optional[int], session_id: int, user_id: int
    ) -> CalibrationSession:
        self.settings_svc.require_feature(tenant_id, FEATURE_FORCED_DISTRIBUTION)
        session = self._get_session(session_id, tenant_id)
        if session.status != "CONFIRMED":
            raise ValueError("仅已确认的校准会可发布")
        session.status = "PUBLISHED"
        session.published_by = user_id
        session.published_at = datetime.utcnow()
        self.db.commit()
        self.db.refresh(session)
        return session

    def get_session(
        self, tenant_id: Optional[int], session_id: int
    ) -> CalibrationSession:
        return self._get_session(session_id, tenant_id)

    def list_sessions(
        self,
        tenant_id: Optional[int],
        period: Optional[str] = None,
        offset: int = 0,
        limit: int = 20,
    ) -> Tuple[List[CalibrationSession], int]:
        query = self.db.query(CalibrationSession)
        if tenant_id is not None:
            query = query.filter(CalibrationSession.tenant_id == tenant_id)
        if period:
            query = query.filter(CalibrationSession.period == period)
        total = query.count()
        items = (
            query.order_by(CalibrationSession.id.desc()).offset(offset).limit(limit).all()
        )
        return items, total

    # ---------- helpers ----------

    def _get_rule(self, rule_id: int, tenant_id: Optional[int]) -> ForcedDistributionRule:
        rule = (
            self.db.query(ForcedDistributionRule)
            .filter(ForcedDistributionRule.id == rule_id)
            .first()
        )
        if not rule:
            raise ValueError("强制分布规则不存在")
        if tenant_id is not None and rule.tenant_id != tenant_id:
            raise ValueError("无权操作其他租户数据")
        return rule

    def _get_session(self, session_id: int, tenant_id: Optional[int]) -> CalibrationSession:
        session = (
            self.db.query(CalibrationSession)
            .filter(CalibrationSession.id == session_id)
            .first()
        )
        if not session:
            raise ValueError("校准会不存在")
        if tenant_id is not None and session.tenant_id != tenant_id:
            raise ValueError("无权操作其他租户数据")
        return session

    def _collect_levels_from_results(self, period: str) -> List[str]:
        """尽量从 PerformanceResult 聚合；无数据时返回空列表。"""
        # period 可能是 YYYY 或 YYYY-Qn；PerformancePeriod.period_code 需匹配
        from app.models.performance import PerformancePeriod

        period_row = (
            self.db.query(PerformancePeriod)
            .filter(PerformancePeriod.period_code == period)
            .first()
        )
        if not period_row:
            return []
        results = (
            self.db.query(PerformanceResult)
            .filter(PerformanceResult.period_id == period_row.id)
            .all()
        )
        return [normalize_level(r.level) for r in results if r.level]

    def _rule_targets(self, rule: Optional[ForcedDistributionRule]) -> Dict[str, Dict[str, float]]:
        if not rule:
            return {lv: {"min": 0.0, "max": 100.0} for lv in LEVELS}
        return {
            "S": {"min": float(rule.s_min or 0), "max": float(rule.s_max or 100)},
            "A": {"min": float(rule.a_min or 0), "max": float(rule.a_max or 100)},
            "B": {"min": float(rule.b_min or 0), "max": float(rule.b_max or 100)},
            "C": {"min": float(rule.c_min or 0), "max": float(rule.c_max or 100)},
            "D": {"min": float(rule.d_min or 0), "max": float(rule.d_max or 100)},
        }

    def _compute_warnings(
        self, percentages: Dict[str, float], targets: Dict[str, Dict[str, float]]
    ) -> List[Dict[str, Any]]:
        warnings = []
        for lv in LEVELS:
            pct = percentages.get(lv, 0.0)
            t = targets.get(lv, {"min": 0, "max": 100})
            if pct > t["max"]:
                severity = "RED" if pct - t["max"] >= 5 else "YELLOW"
                warnings.append(
                    {
                        "level": lv,
                        "actual": pct,
                        "max": t["max"],
                        "min": t["min"],
                        "severity": severity,
                        "message": f"{lv} 级占比 {pct}% 超过上限 {t['max']}%",
                    }
                )
            elif pct < t["min"]:
                severity = "YELLOW"
                warnings.append(
                    {
                        "level": lv,
                        "actual": pct,
                        "max": t["max"],
                        "min": t["min"],
                        "severity": severity,
                        "message": f"{lv} 级占比 {pct}% 低于下限 {t['min']}%",
                    }
                )
        return warnings
