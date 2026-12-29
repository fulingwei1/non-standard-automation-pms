# -*- coding: utf-8 -*-
"""现场调试闭环常量。"""

PHASES = ("FAT", "SAT", "FIELD")
TASK_STATUSES = ("pending", "in_progress", "completed", "cancelled")
CHECK_RESULT_STATUSES = ("PENDING", "PASS", "FAIL", "RECTIFYING")
ISSUE_CATEGORIES = (
    "MECHANICAL",
    "ELECTRICAL",
    "SOFTWARE",
    "PROCESS",
    "CUSTOMER_SITE",
)
ISSUE_SEVERITIES = ("low", "medium", "high", "critical")
ISSUE_STATUSES = ("open", "in_progress", "closed")

DEFAULT_CHECKLIST = {
    "FAT": [
        ("SAFE-01", "安全互锁与急停", "SAFETY"),
        ("PWR-01", "电源与接地检查", "ELECTRICAL"),
        ("MECH-01", "机械装配与行程", "MECHANICAL"),
        ("SOFT-01", "程序联调与报警", "SOFTWARE"),
        ("FUNC-01", "功能点检与记录", "FUNCTION"),
    ],
    "SAT": [
        ("SAFE-01", "现场安全与防护", "SAFETY"),
        ("INST-01", "安装定位与水平", "INSTALL"),
        ("UTIL-01", "气电水接口确认", "UTILITY"),
        ("RUN-01", "空载/负载试运行", "RUN"),
        ("TRAIN-01", "客户操作培训确认", "TRAINING"),
    ],
    "FIELD": [
        ("CHK-01", "现场状态确认", "GENERAL"),
        ("CHK-02", "调试问题闭环", "GENERAL"),
        ("CHK-03", "客户确认签字", "GENERAL"),
    ],
}

BUDGET_WARN_RATIO = 0.9
DEFAULT_HOURLY_RATE = 150
