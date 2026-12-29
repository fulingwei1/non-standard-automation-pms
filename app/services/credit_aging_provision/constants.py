# -*- coding: utf-8 -*-
"""客户信用与坏账准备常量。"""

from decimal import Decimal

CREDIT_GRADES = ("AAA", "AA", "A", "B", "C", "BLACKLIST")

# IPO 标准账龄段（按开票日或到期日起算天数）
AGING_BUCKETS = (
    "WITHIN_1Y",
    "Y1_2",
    "Y2_3",
    "Y3_4",
    "Y4_5",
    "OVER_5Y",
)

AGING_BUCKET_LABELS = {
    "WITHIN_1Y": "1年以内",
    "Y1_2": "1–2年",
    "Y2_3": "2–3年",
    "Y3_4": "3–4年",
    "Y4_5": "4–5年",
    "OVER_5Y": "5年以上",
}

# 天数上界（含），最后一段无上界
AGING_DAY_BOUNDS = (
    ("WITHIN_1Y", 365),
    ("Y1_2", 730),
    ("Y2_3", 1095),
    ("Y3_4", 1460),
    ("Y4_5", 1825),
    ("OVER_5Y", None),
)

# 默认组合计提比例（%）
DEFAULT_PORTFOLIO_RATES = {
    "WITHIN_1Y": Decimal("0.5000"),
    "Y1_2": Decimal("10.0000"),
    "Y2_3": Decimal("30.0000"),
    "Y3_4": Decimal("50.0000"),
    "Y4_5": Decimal("80.0000"),
    "OVER_5Y": Decimal("100.0000"),
}

OVERRIDE_STATUSES = ("PENDING", "APPROVED", "REJECTED", "CANCELLED")
WORKSHEET_STATUSES = ("DRAFT", "FINALIZED")
INDIVIDUAL_REASONS = ("LAWSUIT", "BANKRUPTCY", "DISPUTE", "OTHER")
COLLECTION_ACTIONS = ("LETTER", "CALL", "VISIT", "LEGAL", "OTHER")
BLOCK_REASONS = {
    "BLACKLIST": "客户已列入黑名单",
    "OVERDUE": "存在超期未结逾期款",
    "OVER_LIMIT": "拟占用金额超过剩余可用授信额度",
}

TRAFFIC_LIGHT = {
    "GREEN": "正常",
    "YELLOW": "接近额度或有轻微逾期风险",
    "RED": "超限/逾期/黑名单",
}
