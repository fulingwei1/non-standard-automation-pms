# -*- coding: utf-8 -*-
"""
关系评分服务测试
"""

from unittest.mock import MagicMock


def _contact(**kwargs):
    contact = MagicMock()
    contact.decision_role = kwargs.get("decision_role", "EB")
    contact.relationship_strength = kwargs.get("relationship_strength", 70)
    contact.attitude = kwargs.get("attitude", "supportive")
    contact.name = kwargs.get("name", "联系人")
    contact.position = kwargs.get("position", "经理")
    return contact


class TestRelationshipScoringService:
    """关系评分服务测试"""

    def test_calculate_decision_chain_score(self):
        from app.services.relationship_scoring_service import RelationshipScoringService

        service = RelationshipScoringService(MagicMock())
        result = service.calculate_decision_chain_score(contacts=[_contact()])
        assert isinstance(result, dict)
        assert "score" in result

    def test_calculate_interaction_frequency_score(self):
        from app.services.relationship_scoring_service import RelationshipScoringService

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.all.return_value = []
        service = RelationshipScoringService(mock_db)
        result = service.calculate_interaction_frequency_score(customer_id=1)
        assert isinstance(result, dict)

    def test_calculate_relationship_depth_score(self):
        from app.services.relationship_scoring_service import RelationshipScoringService

        service = RelationshipScoringService(MagicMock())
        result = service.calculate_relationship_depth_score(contacts=[_contact()])
        assert isinstance(result, dict)
        assert result["score"] > 0

    def test_calculate_information_access_score(self):
        from app.services.relationship_scoring_service import RelationshipScoringService

        service = RelationshipScoringService(MagicMock())
        result = service.calculate_information_access_score(opportunity=None)
        assert isinstance(result, dict)

    def test_calculate_support_level_score(self):
        from app.services.relationship_scoring_service import RelationshipScoringService

        service = RelationshipScoringService(MagicMock())
        result = service.calculate_support_level_score(contacts=[_contact()])
        assert isinstance(result, dict)

    def test_calculate_executive_engagement_score(self):
        from app.services.relationship_scoring_service import RelationshipScoringService

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.all.return_value = []
        service = RelationshipScoringService(mock_db)
        result = service.calculate_executive_engagement_score(customer_id=1)
        assert isinstance(result, dict)

    def test_calculate_customer_score(self):
        from app.services.relationship_scoring_service import RelationshipScoringService

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.all.return_value = [_contact()]
        service = RelationshipScoringService(mock_db)
        result = service.calculate_customer_score(customer_id=1, save_to_db=False)
        assert isinstance(result, dict)

    def test_get_maturity_level(self):
        from app.services.relationship_scoring_service import RelationshipScoringService

        service = RelationshipScoringService(MagicMock())
        result = service.get_maturity_level(total_score=80)
        assert isinstance(result, dict)

    def test_get_customer_score_history(self):
        from app.services.relationship_scoring_service import RelationshipScoringService

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value = []
        service = RelationshipScoringService(mock_db)
        result = service.get_customer_score_history(customer_id=1)
        assert isinstance(result, list)

    def test_get_latest_score(self):
        from app.services.relationship_scoring_service import RelationshipScoringService

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.order_by.return_value.first.return_value = None
        service = RelationshipScoringService(mock_db)
        result = service.get_latest_score(customer_id=1)
        assert result is None
