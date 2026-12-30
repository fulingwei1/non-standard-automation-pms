# -*- coding: utf-8 -*-
"""rule_manager单元测试"""
from app.services.alert.rule_engine.rule_manager import RuleManager

class TestRuleManagerInit:
    def test_init(self):
        service = RuleManager()
        assert service is not None
