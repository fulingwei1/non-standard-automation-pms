# -*- coding: utf-8 -*-
"""ITGC 控制点与财务报告清单常量。"""

from datetime import date, timedelta
from typing import Dict, List, Tuple

# IT-01 ~ IT-15 控制点矩阵（ZG-099 ~ ZG-113）
ITGC_CONTROLS: List[Tuple[str, str]] = [
    ("IT-01", "访问权限申请与审批"),
    ("IT-02", "特权账号管理与定期复核"),
    ("IT-03", "离职/转岗权限回收"),
    ("IT-04", "密码与认证策略"),
    ("IT-05", "程序变更需求与审批"),
    ("IT-06", "开发/测试/生产环境隔离"),
    ("IT-07", "变更测试与上线 SOD"),
    ("IT-08", "紧急变更与补救文档"),
    ("IT-09", "数据备份策略执行"),
    ("IT-10", "备份恢复演练"),
    ("IT-11", "作业调度与失败监控"),
    ("IT-12", "接口与批处理完整性"),
    ("IT-13", "后台改数特权审批"),
    ("IT-14", "审计日志完整性与留存"),
    ("IT-15", "第三方/云服务控制监督"),
]

ITGC_CONTROL_MAP: Dict[str, str] = {code: name for code, name in ITGC_CONTROLS}

# EQ-01 ~ EQ-08 财务报告编制与复核清单
EQ_CHECKLIST_ITEMS: List[Tuple[str, str]] = [
    ("EQ-01", "科目映射复核"),
    ("EQ-02", "重分类调整核对"),
    ("EQ-03", "内部往来抵消完整性"),
    ("EQ-04", "存货未实现内部销售损益"),
    ("EQ-05", "固定资产未实现内部交易损益"),
    ("EQ-06", "长期股权投资与子公司权益抵消"),
    ("EQ-07", "现金流量表勾稽"),
    ("EQ-08", "附注披露核对"),
]

EQ_CHECKLIST_MAP: Dict[str, str] = {code: name for code, name in EQ_CHECKLIST_ITEMS}

# 季度恢复演练超期阈值（天）
BACKUP_DRILL_OVERDUE_DAYS = 90
BACKUP_DRILL_WARNING_DAYS = 75


def compute_backup_alert(
    last_drill_at: date | None,
    next_drill_due: date | None,
    today: date | None = None,
) -> str:
    """根据演练日期计算告警灯色。"""
    today = today or date.today()
    due = next_drill_due
    if due is None and last_drill_at is not None:
        due = last_drill_at + timedelta(days=BACKUP_DRILL_OVERDUE_DAYS)
    if due is None:
        return "RED"
    days_left = (due - today).days
    if days_left < 0:
        return "RED"
    if days_left <= (BACKUP_DRILL_OVERDUE_DAYS - BACKUP_DRILL_WARNING_DAYS):
        return "YELLOW"
    return "GREEN"
