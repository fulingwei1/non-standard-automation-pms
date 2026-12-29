# -*- coding: utf-8 -*-
"""飞书集成常量。"""

SCENARIO_APPROVAL_TODO = "approval_todo"
SCENARIO_PROJECT_OVERDUE = "project_overdue"
SCENARIO_ACCEPTANCE_PAYMENT = "acceptance_payment"
SCENARIO_IPO_CONTROL = "ipo_control"
SCENARIO_TEST = "test"

SCENARIO_FIELD_MAP = {
    SCENARIO_APPROVAL_TODO: "approval_todo_enabled",
    SCENARIO_PROJECT_OVERDUE: "project_overdue_enabled",
    SCENARIO_ACCEPTANCE_PAYMENT: "acceptance_payment_enabled",
    SCENARIO_IPO_CONTROL: "ipo_control_enabled",
}

SCENARIO_LABELS = {
    SCENARIO_APPROVAL_TODO: "审批待办",
    SCENARIO_PROJECT_OVERDUE: "项目超期预警",
    SCENARIO_ACCEPTANCE_PAYMENT: "终验/尾款催办",
    SCENARIO_IPO_CONTROL: "IPO内控拦截提醒",
    SCENARIO_TEST: "测试发送",
}

CONNECTION_WEBHOOK = "webhook"
CONNECTION_APP = "app"

# 发送重试
DEFAULT_TIMEOUT_SECONDS = 8
MAX_RETRIES = 3
BACKOFF_BASE_SECONDS = 0.5
