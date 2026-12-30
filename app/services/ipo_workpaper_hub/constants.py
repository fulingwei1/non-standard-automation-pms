# -*- coding: utf-8 -*-
"""IPO 四大循环迎检底稿常量。"""

from decimal import Decimal

# 毛利率偏离同类均值阈值（百分点）
MARGIN_DEVIATION_THRESHOLD_PCT = Decimal("15")

# 结项/资产负债日前夕扫描窗口（天）
NEAR_CLOSEOUT_WINDOW_DAYS = 30

# 跨项目物料大额转移阈值（元）
MATERIAL_TRANSFER_AMOUNT_THRESHOLD = Decimal("10000")

# 跨项目工时集中转移阈值（小时）
TIMESHEET_TRANSFER_HOURS_THRESHOLD = Decimal("40")

CYCLE_REVENUE = "REVENUE"
CYCLE_COST = "COST"
CYCLE_INVENTORY = "INVENTORY"
CYCLE_VOUCHER = "VOUCHER"

CYCLES = (
    {
        "key": CYCLE_REVENUE,
        "name": "收入循环",
        "dir": "01_revenue",
        "tables": (
            "contract_ledger",
            "delivery_receipt_detail",
            "acceptance_detail",
            "collection_aging_detail",
            "cutoff_checklist",
        ),
    },
    {
        "key": CYCLE_COST,
        "name": "成本循环",
        "dir": "02_cost",
        "tables": (
            "project_cost_breakdown",
            "margin_waterfall_summary",
            "cross_project_anomaly_redlights",
            "post_acceptance_after_sales",
        ),
    },
    {
        "key": CYCLE_INVENTORY,
        "name": "存货循环",
        "dir": "03_inventory",
        "tables": (
            "wip_project_cost_balance",
            "shipped_goods_detail",
            "material_issue_bom_variance",
        ),
    },
    {
        "key": CYCLE_VOUCHER,
        "name": "凭证与研发循环",
        "dir": "04_voucher_rd",
        "tables": (
            "finance_voucher_summary",
            "rd_expense_timesheet_consistency",
            "rd_project_ledger",
            "rd_timesheet_detail",
            "rd_material_disposition_ledger",
            "rd_expense_voucher_ledger",
            "rd_compliance_redlights",
        ),
    },
)

ANOMALY_MARGIN_DEVIATION = "MARGIN_PEER_DEVIATION"
ANOMALY_CROSS_TRANSFER = "CROSS_PROJECT_TRANSFER"
ANOMALY_POST_ACCEPTANCE_COGS = "POST_ACCEPTANCE_COGS"
ANOMALY_RD_PROD_MIX = "RD_PRODUCTION_BOUNDARY_MIX"
ANOMALY_RD_TIMESHEET_OVER_ATTENDANCE = "RD_TIMESHEET_OVER_ATTENDANCE"
ANOMALY_RD_TIMESHEET_SELF_APPROVE = "RD_TIMESHEET_SELF_APPROVE"
ANOMALY_RD_MATERIAL_OPEN_LOOP = "RD_MATERIAL_OPEN_LOOP"
ANOMALY_RD_PROTOTYPE_UNOFFSET = "RD_PROTOTYPE_UNOFFSET"
ANOMALY_RD_EXPENSE_WITHOUT_PROJECT = "RD_EXPENSE_WITHOUT_PROJECT"

ANOMALY_LABELS = {
    ANOMALY_MARGIN_DEVIATION: "毛利率异常偏离同类均值",
    ANOMALY_CROSS_TRANSFER: "跨项目工时领料集中异常转移",
    ANOMALY_POST_ACCEPTANCE_COGS: "终验后费用误入项目COGS",
    ANOMALY_RD_PROD_MIX: "研发与生产成本边界混同",
    ANOMALY_RD_TIMESHEET_OVER_ATTENDANCE: "工时超考勤告警",
    ANOMALY_RD_TIMESHEET_SELF_APPROVE: "工时自审告警",
    ANOMALY_RD_MATERIAL_OPEN_LOOP: "研发领料未完成处置闭环",
    ANOMALY_RD_PROTOTYPE_UNOFFSET: "样机转售未冲减研发费用",
    ANOMALY_RD_EXPENSE_WITHOUT_PROJECT: "无立项直接归集研发费用",
}

ANOMALY_TO_CYCLE = {
    ANOMALY_MARGIN_DEVIATION: CYCLE_COST,
    ANOMALY_CROSS_TRANSFER: CYCLE_COST,
    ANOMALY_POST_ACCEPTANCE_COGS: CYCLE_COST,
    ANOMALY_RD_PROD_MIX: CYCLE_VOUCHER,
    ANOMALY_RD_TIMESHEET_OVER_ATTENDANCE: CYCLE_VOUCHER,
    ANOMALY_RD_TIMESHEET_SELF_APPROVE: CYCLE_VOUCHER,
    ANOMALY_RD_MATERIAL_OPEN_LOOP: CYCLE_VOUCHER,
    ANOMALY_RD_PROTOTYPE_UNOFFSET: CYCLE_VOUCHER,
    ANOMALY_RD_EXPENSE_WITHOUT_PROJECT: CYCLE_VOUCHER,
}

FINDING_STATUS_OPEN = "OPEN"
FINDING_STATUS_ASSIGNED = "ASSIGNED"
FINDING_STATUS_IN_PROGRESS = "IN_PROGRESS"
FINDING_STATUS_RESOLVED = "RESOLVED"
FINDING_STATUS_CLOSED = "CLOSED"

PACKAGE_STATUS_GENERATING = "GENERATING"
PACKAGE_STATUS_READY = "READY"
PACKAGE_STATUS_FAILED = "FAILED"

PACK_TYPE = "bjse_ipo_four_cycle_workpaper"
PACK_VERSION = "1.0"
