# -*- coding: utf-8 -*-
"""飞书 RDM 导入模板与模拟同步样例。模板只含合规数据，模拟样例额外覆盖各类红灯。"""

from typing import Dict, List

from app.services.erp_connector import constants as c

Samples = Dict[str, List[Dict[str, str]]]
_P1, _P2 = "RD2026-001", "RD2026-002"


def _project(code, name, start, end, goal, status, stage):
    return {"项目编码": code, "项目名称": name, "开始日期": start, "结束日期": end,
            "技术目标": goal, "立项审批状态": status, "资本化/费用化阶段": stage}


def _hours(emp, name, day, code, hours, approver, attendance="8", diff="否"):
    return {"员工工号": emp, "员工姓名": name, "日期": day, "项目编码": code, "工时": hours,
            "审批人": approver, "审批状态": "已通过", "考勤工时": attendance, "考勤比对差异标记": diff}


def _material(pick, day, code, material, amount, kind, offset="0.00"):
    return {"ERP领料单号": pick, "领料日期": day, "项目编码": code, "物料编码": material,
            "金额": amount, "处置方式": kind, "冲减金额": offset}


def _expense(code, account, name, amount, voucher, mixed="否"):
    return {"期间": "2026-11", "项目编码": code, "费用科目": account, "科目名称": name,
            "金额": amount, "凭证号": voucher, "是否含非研发混用告警": mixed}


RD_TEMPLATES: Samples = {
    c.DOC_RD_PROJECT: [
        _project(_P1, "高速视觉检测算法预研", "2026-03-01", "2027-02-28", "缺陷检出率不低于 99.5%", "已通过", "费用化"),
        _project(_P2, "柔性装配平台开发", "2026-06-01", "2027-05-31", "换型时间缩短至 10 分钟", "已通过", "资本化"),
    ],
    c.DOC_RD_TIMESHEET: [
        _hours("E1001", "示例员工甲", "2026-11-10", _P1, "5", "E2001"),
        _hours("E1001", "示例员工甲", "2026-11-10", _P2, "3", "E2001"),
    ],
    c.DOC_RD_MATERIAL_DISPOSITION: [
        _material("LL202611001", "2026-11-05", _P1, "M-RD-01", "12000.00", "耗用"),
        _material("LL202611002", "2026-11-06", _P2, "M-RD-02", "36000.00", "样机"),
        _material("LL202611003", "2026-11-09", _P1, "M-RD-03", "2400.00", "退库"),
        _material("LL202611004", "2026-11-12", _P2, "M-RD-04", "1800.00", "报废"),
        _material("LL202611005", "2026-11-18", _P2, "M-RD-05", "20000.00", "转售冲减", "20000.00"),
    ],
    c.DOC_RD_EXPENSE_VOUCHER: [
        _expense(_P1, "6604.01", "研发费用-直接投入", "12000.00", "记-1101"),
        _expense(_P2, "6604.01", "研发费用-直接投入", "-20000.00", "记-1102"),
    ],
}

RD_SAMPLE_ISSUES: Samples = {
    c.DOC_RD_PROJECT: [
        _project("RD2026-003", "边缘计算网关预研", "2026-11-01", "2027-10-31", "端侧推理时延低于 20ms", "审批中", "费用化"),
    ],
    c.DOC_RD_TIMESHEET: [
        _hours("E1002", "示例员工乙", "2026-11-11", _P1, "6", "E2001"),
        _hours("E1002", "示例员工乙", "2026-11-11", _P2, "4", "E1002"),
    ],
    c.DOC_RD_MATERIAL_DISPOSITION: [
        _material("LL202611006", "2026-11-20", _P1, "M-RD-06", "5600.00", ""),
        _material("LL202611007", "2026-11-23", _P2, "M-RD-07", "15000.00", "转售冲减"),
    ],
    c.DOC_RD_EXPENSE_VOUCHER: [
        _expense("RD2026-003", "6604.02", "研发费用-人员人工", "8000.00", "记-1103"),
        _expense(_P1, "6604.03", "研发费用-其他", "3200.00", "记-1104", "是"),
    ],
}
