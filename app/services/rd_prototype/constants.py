# -*- coding: utf-8 -*-
"""研发样机与报废台账常量。"""

PROTOTYPE_SOURCES = frozenset({"SELF_MADE", "PURCHASED", "MODIFIED"})

PROTOTYPE_STATUSES = frozenset(
    {
        "DEVELOPING",
        "TESTING",
        "CAPITALIZED",
        "SOLD",
        "DISASSEMBLED",
        "SCRAPPED",
    }
)

# 允许的状态流转（含同状态刷新用于纠正登记）
PROTOTYPE_TRANSITIONS = {
    "DEVELOPING": frozenset(
        {"TESTING", "CAPITALIZED", "SOLD", "DISASSEMBLED", "SCRAPPED"}
    ),
    "TESTING": frozenset(
        {"DEVELOPING", "CAPITALIZED", "SOLD", "DISASSEMBLED", "SCRAPPED"}
    ),
    "CAPITALIZED": frozenset({"SOLD", "DISASSEMBLED", "SCRAPPED"}),
    "SOLD": frozenset(),
    "DISASSEMBLED": frozenset({"SCRAPPED"}),
    "SCRAPPED": frozenset(),
}

MOVEMENT_TYPES = frozenset(
    {"INBOUND", "LOCATION_CHANGE", "CUSTODIAN_CHANGE", "DISPOSITION"}
)

DISPOSAL_METHODS = frozenset({"SALE", "DISASSEMBLE_REUSE", "DESTROY"})

SCRAP_STATUSES = frozenset({"DRAFT", "PENDING", "APPROVED", "DISPOSED"})

PROTOTYPE_STATUS_LABELS = {
    "DEVELOPING": "研制中",
    "TESTING": "测试中",
    "CAPITALIZED": "已转固",
    "SOLD": "已转售",
    "DISASSEMBLED": "已拆解复用",
    "SCRAPPED": "已报废",
}

DISPOSAL_METHOD_LABELS = {
    "SALE": "废品变卖",
    "DISASSEMBLE_REUSE": "拆解回库复用",
    "DESTROY": "无害化销毁",
}
