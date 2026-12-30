# -*- coding: utf-8 -*-
"""level_determiner单元测试"""
from app.services.alert.rule_engine.level_determiner import LevelDeterminer

class TestLevelDeterminerInit:
    def test_init(self):
        service = LevelDeterminer()
        assert service is not None
