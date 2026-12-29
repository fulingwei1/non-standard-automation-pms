# -*- coding: utf-8 -*-
"""绩效闭环增强：开关、强制分布、目标对齐、辅导、面谈/PIP 单元测试。"""

from datetime import date, datetime
from decimal import Decimal

import pytest

from app.schemas.performance_loop import (
    CalibrationAdjustmentCreate,
    CalibrationSessionCreate,
    ConfirmCalibrationRequest,
    CoachingSessionCreate,
    ForcedDistributionRuleCreate,
    GoalAlignmentCreate,
    GoalConfidenceCreate,
    InterviewConfirmRequest,
    InterviewCreate,
    PIPCloseRequest,
    PIPCreate,
    PerformanceLoopSettingsUpdate,
)
from app.services.performance_loop import (
    FEATURE_COACHING,
    FEATURE_FORCED_DISTRIBUTION,
    FEATURE_GOAL_ALIGNMENT,
    FEATURE_INTERVIEW_PIP,
    CoachingService,
    FeatureDisabledError,
    ForcedDistributionService,
    GoalAlignmentService,
    InterviewPIPService,
    PerformanceLoopSettingsService,
)


@pytest.fixture
def tenant_id():
    return 1


@pytest.fixture
def enable_all(db_session, tenant_id):
    svc = PerformanceLoopSettingsService(db_session)
    return svc.update(
        tenant_id,
        PerformanceLoopSettingsUpdate(
            enabled=True,
            goal_alignment_enabled=True,
            coaching_enabled=True,
            forced_distribution_enabled=True,
            interview_pip_enabled=True,
        ),
        operator_id=1,
    )


class TestLoopSettings:
    def test_default_all_disabled(self, db_session, tenant_id):
        svc = PerformanceLoopSettingsService(db_session)
        settings = svc.get_or_default(tenant_id)
        assert settings.enabled is False
        assert settings.goal_alignment_enabled is False
        assert settings.coaching_enabled is False
        assert settings.forced_distribution_enabled is False
        assert settings.interview_pip_enabled is False

    def test_master_off_disables_sub_features(self, db_session, tenant_id):
        svc = PerformanceLoopSettingsService(db_session)
        svc.update(
            tenant_id,
            PerformanceLoopSettingsUpdate(
                enabled=False,
                goal_alignment_enabled=True,
                coaching_enabled=True,
                forced_distribution_enabled=True,
                interview_pip_enabled=True,
            ),
            operator_id=1,
        )
        assert svc.is_feature_enabled(tenant_id, FEATURE_GOAL_ALIGNMENT) is False
        assert svc.is_feature_enabled(tenant_id, FEATURE_COACHING) is False
        assert svc.is_feature_enabled(tenant_id, FEATURE_FORCED_DISTRIBUTION) is False
        assert svc.is_feature_enabled(tenant_id, FEATURE_INTERVIEW_PIP) is False

    def test_sub_feature_toggle(self, db_session, tenant_id, enable_all):
        svc = PerformanceLoopSettingsService(db_session)
        assert svc.is_feature_enabled(tenant_id, FEATURE_COACHING) is True
        svc.update(
            tenant_id,
            PerformanceLoopSettingsUpdate(coaching_enabled=False),
            operator_id=1,
        )
        assert svc.is_feature_enabled(tenant_id, FEATURE_COACHING) is False
        assert svc.is_feature_enabled(tenant_id, FEATURE_GOAL_ALIGNMENT) is True

    def test_require_feature_raises_when_disabled(self, db_session, tenant_id):
        svc = PerformanceLoopSettingsService(db_session)
        with pytest.raises(FeatureDisabledError) as exc:
            svc.require_feature(tenant_id, FEATURE_FORCED_DISTRIBUTION)
        assert exc.value.feature == FEATURE_FORCED_DISTRIBUTION


class TestForcedDistribution:
    def test_skipped_when_disabled(self, db_session, tenant_id):
        svc = ForcedDistributionService(db_session)
        result = svc.validate_distribution(tenant_id, "2026")
        assert result["passed"] is True
        assert result.get("skipped") is True

    def test_small_team_exempt(self, db_session, tenant_id, enable_all):
        dist = ForcedDistributionService(db_session)
        dist.create_rule(
            tenant_id,
            ForcedDistributionRuleCreate(
                period="2026",
                small_team_threshold=5,
                s_max=Decimal("5"),
                a_max=Decimal("20"),
                b_max=Decimal("60"),
                c_max=Decimal("15"),
                d_max=Decimal("10"),
            ),
            user_id=1,
        )
        # 4 人，全部 S —— 若强制会超标，但应豁免
        result = dist.validate_distribution(
            tenant_id, "2026", levels=["S", "S", "S", "S"]
        )
        assert result["passed"] is True
        assert result.get("exempt") is True

    def test_over_quota_blocked(self, db_session, tenant_id, enable_all):
        dist = ForcedDistributionService(db_session)
        dist.create_rule(
            tenant_id,
            ForcedDistributionRuleCreate(
                period="2026Q1",
                small_team_threshold=3,
                s_min=Decimal("0"),
                s_max=Decimal("10"),
                a_min=Decimal("0"),
                a_max=Decimal("20"),
                b_min=Decimal("40"),
                b_max=Decimal("70"),
                c_min=Decimal("0"),
                c_max=Decimal("20"),
                d_min=Decimal("0"),
                d_max=Decimal("10"),
            ),
            user_id=1,
        )
        # 10 人中 5 个 S = 50% > 10%
        levels = ["S"] * 5 + ["B"] * 5
        result = dist.validate_distribution(tenant_id, "2026Q1", levels=levels)
        assert result["passed"] is False
        assert result["board"]["warnings"]

    def test_executive_override(self, db_session, tenant_id, enable_all):
        dist = ForcedDistributionService(db_session)
        dist.create_rule(
            tenant_id,
            ForcedDistributionRuleCreate(
                period="2026Q2",
                small_team_threshold=3,
                s_max=Decimal("5"),
            ),
            user_id=1,
        )
        levels = ["S"] * 8 + ["B"] * 2
        blocked = dist.validate_distribution(tenant_id, "2026Q2", levels=levels)
        assert blocked["passed"] is False

        no_reason = dist.validate_distribution(
            tenant_id, "2026Q2", levels=levels, executive_override=True
        )
        assert no_reason["passed"] is False

        ok = dist.validate_distribution(
            tenant_id,
            "2026Q2",
            levels=levels,
            executive_override=True,
            override_reason="董事会特批保留高绩效人才",
        )
        assert ok["passed"] is True
        assert ok.get("override") is True

    def test_confirm_session_blocks_on_over_quota(self, db_session, tenant_id, enable_all):
        dist = ForcedDistributionService(db_session)
        rule = dist.create_rule(
            tenant_id,
            ForcedDistributionRuleCreate(
                period="2026Q3",
                small_team_threshold=2,
                s_max=Decimal("10"),
                a_max=Decimal("20"),
                b_max=Decimal("70"),
                c_max=Decimal("20"),
                d_max=Decimal("10"),
            ),
            user_id=1,
        )
        session = dist.create_session(
            tenant_id,
            CalibrationSessionCreate(
                title="Q3 校准",
                period="2026Q3",
                rule_id=rule.id,
            ),
            user_id=1,
        )
        dist.add_adjustments(
            tenant_id,
            session.id,
            [
                CalibrationAdjustmentCreate(employee_id=i, to_level="S")
                for i in range(1, 6)
            ],
            user_id=1,
        )
        with pytest.raises(ValueError, match="强制分布"):
            dist.confirm_session(
                tenant_id,
                session.id,
                ConfirmCalibrationRequest(executive_override=False),
                user_id=1,
            )


class TestGoalAlignment:
    def test_write_blocked_when_disabled(self, db_session, tenant_id):
        svc = GoalAlignmentService(db_session)
        with pytest.raises(FeatureDisabledError):
            svc.create_link(
                tenant_id,
                GoalAlignmentCreate(
                    source_type="PERSONAL_KPI",
                    source_id=1,
                    target_type="DEPT_OBJECTIVE",
                    target_id=2,
                ),
                user_id=1,
            )

    def test_alignment_and_confidence(self, db_session, tenant_id, enable_all):
        svc = GoalAlignmentService(db_session)
        link = svc.create_link(
            tenant_id,
            GoalAlignmentCreate(
                source_type="PERSONAL_KPI",
                source_id=10,
                target_type="DEPT_OBJECTIVE",
                target_id=20,
                alignment_type="PARENT",
                note="承接部门 OKR",
            ),
            user_id=1,
        )
        assert link.id
        items, total = svc.list_links(tenant_id, goal_type="PERSONAL_KPI", goal_id=10)
        assert total >= 1

        rec = svc.record_confidence(
            tenant_id,
            GoalConfidenceCreate(
                goal_type="PERSONAL_KPI",
                goal_id=10,
                confidence_score=Decimal("8.5"),
            ),
            user_id=1,
        )
        assert rec.confidence_status == "GREEN"
        current = svc.get_current_confidence("PERSONAL_KPI", 10)
        assert current.id == rec.id

        yellow = svc.record_confidence(
            tenant_id,
            GoalConfidenceCreate(
                goal_type="PERSONAL_KPI",
                goal_id=10,
                confidence_score=Decimal("5"),
            ),
            user_id=1,
        )
        assert yellow.confidence_status == "YELLOW"
        assert svc.get_current_confidence("PERSONAL_KPI", 10).id == yellow.id


class TestCoaching:
    def test_create_and_complete(self, db_session, tenant_id, enable_all):
        svc = CoachingService(db_session)
        session = svc.create_session(
            tenant_id,
            CoachingSessionCreate(
                employee_id=2,
                session_type="ONE_ON_ONE",
                period="2026-03",
                session_date=date(2026, 3, 15),
                progress_summary="进度正常",
                confidence_score=Decimal("7"),
                action_items=[{"title": "完成方案评审", "due_date": date(2026, 3, 20)}],
            ),
            user_id=1,
        )
        assert session.status == "DRAFT"
        assert len(session.action_items) == 1
        done = svc.complete_session(tenant_id, session.id)
        assert done.status == "COMPLETED"
        item = svc.complete_action_item(tenant_id, session.action_items[0].id)
        assert item.status == "DONE"


class TestInterviewPIP:
    def test_interview_confirm_flow(self, db_session, tenant_id, enable_all):
        svc = InterviewPIPService(db_session)
        interview = svc.create_interview(
            tenant_id,
            InterviewCreate(
                employee_id=5,
                period="2026Q1",
                performance_level="C",
                strengths="执行力",
                weaknesses="沟通",
            ),
            user_id=1,
        )
        assert interview.c_level_outline
        assert interview.status == "DRAFT"
        submitted = svc.submit_interview(tenant_id, interview.id)
        assert submitted.status == "SUBMITTED"
        confirmed = svc.employee_confirm(
            tenant_id,
            interview.id,
            employee_id=5,
            payload=InterviewConfirmRequest(signature="emp-5"),
        )
        assert confirmed.status == "EMPLOYEE_CONFIRMED"
        assert confirmed.employee_confirmed_at is not None

    def test_pip_30_60_90_and_close(self, db_session, tenant_id, enable_all):
        svc = InterviewPIPService(db_session)
        pip = svc.create_pip(
            tenant_id,
            PIPCreate(
                employee_id=6,
                performance_level="C",
                duration_days=90,
                improvement_goals="提升交付准时率",
                success_criteria="OTD >= 95%",
            ),
            user_id=1,
        )
        assert pip.duration_days == 90
        assert len(pip.milestones) == 3
        assert [m.checkpoint_day for m in pip.milestones] == [30, 60, 90]

        closed = svc.close_pip(
            tenant_id,
            pip.id,
            PIPCloseRequest(outcome="PASSED", outcome_notes="达成目标"),
            user_id=1,
        )
        assert closed.status == "PASSED"
        assert closed.outcome == "PASSED"

    def test_pip_only_for_c_d(self, db_session, tenant_id, enable_all):
        svc = InterviewPIPService(db_session)
        with pytest.raises(ValueError, match="C/D"):
            svc.create_pip(
                tenant_id,
                PIPCreate(
                    employee_id=7,
                    performance_level="A",
                    duration_days=30,
                    improvement_goals="x",
                    success_criteria="y",
                ),
                user_id=1,
            )


class TestRouteRegistration:
    def test_no_duplicate_loop_paths(self):
        from app.api.v1.endpoints.performance import router

        paths = []
        for route in router.routes:
            methods = getattr(route, "methods", None) or set()
            path = getattr(route, "path", None)
            if path and "loop" in path:
                for method in methods:
                    paths.append((method, path))
        assert len(paths) == len(set(paths)), f"duplicate routes: {paths}"
        # 关键路径存在
        path_set = {p for _, p in paths}
        assert any("/performance/loop/settings" in p for p in path_set)
        assert any("goal-alignment" in p for p in path_set)
        assert any("coaching" in p for p in path_set)
        assert any("forced-distribution" in p for p in path_set)
        assert any("interview-pip" in p for p in path_set)
