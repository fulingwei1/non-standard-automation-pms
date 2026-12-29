# -*- coding: utf-8 -*-
"""最佳实践服务单元测试"""
from unittest.mock import Mock

from app.schemas.best_practice import ABCClassificationConfig
from app.services.best_practice_service import BestPracticeService


class TestBestPracticeServiceInit:
    def test_init_with_db(self):
        mock_db = Mock()
        service = BestPracticeService(mock_db)
        assert service.db == mock_db


class TestBestPracticeServiceMethods:
    def test_abc_classification_empty_materials(self):
        mock_db = Mock()
        query = Mock()
        query.filter.return_value = query
        query.group_by.return_value = query
        query.all.return_value = []
        mock_db.query.return_value = query

        service = BestPracticeService(mock_db)
        result = service.abc_classification(ABCClassificationConfig())

        assert result.total == 0
        assert result.items == []
        assert result.summary == {"A": 0, "B": 0, "C": 0}
