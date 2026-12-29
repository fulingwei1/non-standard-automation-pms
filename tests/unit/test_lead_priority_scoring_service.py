# -*- coding: utf-8 -*-
"""线索优先级评分服务测试，对齐现行 calculate_lead_priority 接口。"""

from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.models.sales import Lead
from app.services.lead_priority_scoring import LeadPriorityScoringService


@pytest.fixture
def lead_priority_scoring_service(db_session: Session):
    return LeadPriorityScoringService(db_session)


def _create_lead(db_session: Session, **overrides) -> Lead:
    payload = {
        "lead_code": f"LD{uuid4().hex[:8]}",
        "customer_name": "测试线索客户",
        "status": "NEW",
        "source": "ONLINE",
        "contact_name": "测试联系人",
        "contact_phone": "13800000000",
        "completeness": 40,
    }
    payload.update(overrides)
    lead = Lead(**payload)
    db_session.add(lead)
    db_session.commit()
    db_session.refresh(lead)
    return lead


@pytest.fixture
def create_lead(db_session: Session):
    return _create_lead(db_session)


class TestLeadPriorityScoringServiceInit:
    def test_init(self, lead_priority_scoring_service, db_session):
        assert lead_priority_scoring_service.db == db_session


class TestCalculateLeadPriority:
    def test_calculate_new_lead(self, lead_priority_scoring_service, create_lead):
        result = lead_priority_scoring_service.calculate_lead_priority(create_lead.id)

        assert result["lead_id"] == create_lead.id
        assert isinstance(result["total_score"], int)
        assert result["total_score"] >= 0
        assert result["priority_level"] in ["P1", "P2", "P3", "P4"]
        assert result["importance_level"] in ["HIGH", "MEDIUM", "LOW"]

    def test_missing_lead_raises(self, lead_priority_scoring_service):
        with pytest.raises(ValueError, match="不存在"):
            lead_priority_scoring_service.calculate_lead_priority(999999)

    def test_high_completeness_scores_at_least_low_completeness(
        self, lead_priority_scoring_service, db_session
    ):
        low = _create_lead(db_session, completeness=10, customer_name="低完整度客户")
        high = _create_lead(db_session, completeness=90, customer_name="高完整度客户")

        low_score = lead_priority_scoring_service.calculate_lead_priority(low.id)["total_score"]
        high_score = lead_priority_scoring_service.calculate_lead_priority(high.id)["total_score"]

        assert high_score >= low_score


class TestPriorityLevelHelpers:
    def test_importance_level_high(self, lead_priority_scoring_service):
        assert lead_priority_scoring_service._determine_importance_level(80) == "HIGH"

    def test_importance_level_medium(self, lead_priority_scoring_service):
        assert lead_priority_scoring_service._determine_importance_level(60) == "MEDIUM"

    def test_importance_level_low(self, lead_priority_scoring_service):
        assert lead_priority_scoring_service._determine_importance_level(0) == "LOW"

    def test_priority_level_p4_when_score_and_urgency_low(self, lead_priority_scoring_service):
        assert lead_priority_scoring_service._determine_priority_level(10, 1) == "P4"


class TestPriorityRanking:
    def test_ranking_includes_created_lead(
        self, lead_priority_scoring_service, create_lead
    ):
        rankings = lead_priority_scoring_service.get_priority_ranking(entity_type="lead")

        assert any(item["id"] == create_lead.id for item in rankings)
        assert all("total_score" in item for item in rankings)
        assert all("priority_level" in item for item in rankings)

    def test_ranking_empty_when_no_open_leads(self, lead_priority_scoring_service, db_session):
        db_session.query(Lead).delete()
        db_session.commit()

        rankings = lead_priority_scoring_service.get_priority_ranking(entity_type="lead")
        assert rankings == []
