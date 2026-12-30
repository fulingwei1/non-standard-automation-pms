# -*- coding: utf-8 -*-
"""审批条件与报表表达式在 Jinja2 沙箱中求值。"""

import pytest

from app.services.approval_engine.condition_parser import ConditionEvaluator, ConditionParseError
from app.services.report_framework.expressions.parser import ExpressionError, ExpressionParser

UNSAFE_EXPRESSION = "{{ ''.__class__.__mro__ }}"


def test_condition_evaluator_blocks_unsafe_attribute():
    with pytest.raises(ConditionParseError):
        ConditionEvaluator().evaluate(UNSAFE_EXPRESSION, {})


def test_expression_parser_blocks_unsafe_attribute():
    with pytest.raises(ExpressionError):
        ExpressionParser().evaluate(UNSAFE_EXPRESSION, {})
