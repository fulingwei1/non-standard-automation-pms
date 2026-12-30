# -*- coding: utf-8 -*-
"""selector单元测试"""
from unittest.mock import Mock
from app.services.collaboration_rating.selector import CollaboratorSelector

class TestCollaboratorSelectorInit:
    def test_init(self):
        service = CollaboratorSelector(Mock(), Mock())
        assert service is not None
        assert getattr(service, 'db', None) is not None or getattr(service, 'session', None) is not None
