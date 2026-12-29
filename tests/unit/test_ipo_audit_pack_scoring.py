# -*- coding: utf-8 -*-
"""IPO 审计就绪度评分单元测试。"""

from app.services.ipo_audit_pack.constants import (
    EVIDENCE_NODES,
    RISK_CRITICAL,
    RISK_LOW,
    STATUS_ABNORMAL,
    STATUS_COMPLETE,
    STATUS_MISSING,
)
from app.services.ipo_audit_pack.scoring import compute_readiness, node_score, risk_level_for_score


class TestNodeScore:
    def test_complete_full_weight(self):
        assert node_score(STATUS_COMPLETE, 12.5) == 12.5

    def test_abnormal_half_weight(self):
        assert node_score(STATUS_ABNORMAL, 12.5) == 6.25

    def test_missing_zero(self):
        assert node_score(STATUS_MISSING, 12.5) == 0.0


class TestRiskLevel:
    def test_thresholds(self):
        assert risk_level_for_score(100) == RISK_LOW
        assert risk_level_for_score(80) == RISK_LOW
        assert risk_level_for_score(79.9) == "medium"
        assert risk_level_for_score(60) == "medium"
        assert risk_level_for_score(40) == "high"
        assert risk_level_for_score(0) == RISK_CRITICAL


class TestComputeReadiness:
    def test_all_complete_is_100(self):
        nodes = [
            {"key": n["key"], "status": STATUS_COMPLETE, "evidence_count": 1, "gaps": []}
            for n in EVIDENCE_NODES
        ]
        result = compute_readiness(nodes)
        assert result["readiness_score"] == 100.0
        assert result["risk_level"] == RISK_LOW
        assert result["node_counts"]["complete"] == 8
        assert result["gap_count"] == 0

    def test_all_missing_is_zero(self):
        nodes = [
            {
                "key": n["key"],
                "status": STATUS_MISSING,
                "evidence_count": 0,
                "gaps": ["missing"],
            }
            for n in EVIDENCE_NODES
        ]
        result = compute_readiness(nodes)
        assert result["readiness_score"] == 0.0
        assert result["risk_level"] == RISK_CRITICAL
        assert result["node_counts"]["missing"] == 8
        assert result["gap_count"] == 8

    def test_partial_and_fills_missing_keys(self):
        result = compute_readiness(
            [
                {
                    "key": "initiation_approval",
                    "status": STATUS_COMPLETE,
                    "evidence_count": 1,
                    "gaps": [],
                }
            ]
        )
        assert len(result["nodes"]) == 8
        assert result["readiness_score"] == 12.5
        assert result["node_counts"]["missing"] == 7
