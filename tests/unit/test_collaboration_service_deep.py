# -*- coding: utf-8 -*-
"""深入业务逻辑测试 - 协作服务"""
from unittest.mock import MagicMock, patch

from app.schemas.engineer_performance.collaboration import CollaborationRatingCreate
from app.services.collaboration_service import CollaborationService


class TestCollaborationServiceBusinessLogic:
    """协作服务业务逻辑测试"""

    def test_create_rating(self):
        mock_db = MagicMock()
        rater = MagicMock(job_type="mechanical")
        ratee = MagicMock(job_type="electrical")
        mock_db.query.return_value.filter.return_value.first.side_effect = [
            rater,
            ratee,
            None,
        ]
        service = CollaborationService(mock_db)
        payload = CollaborationRatingCreate(
            period_id=1,
            ratee_id=2,
            communication_score=5,
            response_score=4,
            delivery_score=5,
            interface_score=4,
        )
        with patch("app.services.collaboration_service.save_obj", side_effect=lambda db, obj: obj):
            result = service.create_rating(payload, rater_id=1)
        assert result.ratee_id == 2

    def test_get_collaboration_matrix(self):
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.all.return_value = []
        service = CollaborationService(mock_db)
        result = service.get_collaboration_matrix(period_id=1)
        assert isinstance(result, dict)

    def test_get_collaboration_stats(self):
        mock_db = MagicMock()
        query = mock_db.query.return_value
        query.filter.return_value = query
        query.all.return_value = []
        service = CollaborationService(mock_db)
        result = service.get_collaboration_stats(user_id=1)
        assert isinstance(result, dict)

    def test_get_pending_ratings(self):
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = None
        service = CollaborationService(mock_db)
        result = service.get_pending_ratings(user_id=1, period_id=1)
        assert isinstance(result, list)
