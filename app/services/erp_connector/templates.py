# -*- coding: utf-8 -*-
"""各连接器内置标准模板：同一组样例按厂商字段名输出。"""

import csv
import io
from typing import Dict, List

from app.services.erp_connector.connectors import create_connector
from app.services.erp_connector.constants import (
    CONNECTOR_FEISHU_RDM,
    CONNECTOR_GENERIC_CSV,
    CONNECTOR_KINGDEE_CLOUD,
    CONNECTOR_YONYOU_NC,
    CONNECTOR_YONYOU_U9,
    DOC_BANK_RECEIPT,
    DOC_INVENTORY_MOVEMENT,
    DOC_RD_EXPENSE_VOUCHER,
    DOC_RD_MATERIAL_DISPOSITION,
    DOC_RD_PROJECT,
    DOC_RD_TIMESHEET,
    DOC_SALES_INVOICE,
    DOC_VOUCHER,
)

_PREFIX = {
    CONNECTOR_KINGDEE_CLOUD: "KD",
    CONNECTOR_YONYOU_U9: "U9",
    CONNECTOR_YONYOU_NC: "NC",
    CONNECTOR_GENERIC_CSV: "GEN",
    CONNECTOR_FEISHU_RDM: "RDM",
}
_COMMON = {"entity_code": "ORG01", "accounting_period": "2026-01", "currency": "CNY"}


def _voucher_line(line_no: str, code: str, name: str, debit: str, credit: str) -> Dict[str, str]:
    return {
        "document_no": "V-001", "line_no": line_no, "document_date": "2026-01-15", **_COMMON,
        "account_code": code, "account_name": name, "project_code": "PJ260101001",
        "debit_amount": debit, "credit_amount": credit, "summary": "项目领料",
    }


def _movement_line(line_no: str, material: str, qty: str, amount: str) -> Dict[str, str]:
    return {
        "document_no": "IM-001", "line_no": line_no, "document_date": "2026-01-16", **_COMMON,
        "material_code": material, "project_code": "PJ260101001", "direction": "OUT",
        "quantity": qty, "amount": amount,
    }


_SAMPLES: Dict[str, List[Dict[str, str]]] = {
    DOC_VOUCHER: [
        _voucher_line("1", "5001.01", "生产成本-直接材料", "1000.00", "0"),
        _voucher_line("2", "1403", "原材料", "0", "1000.00"),
    ],
    DOC_INVENTORY_MOVEMENT: [
        _movement_line("1", "M-001", "10", "500.00"),
        _movement_line("2", "M-002", "4", "300.00"),
    ],
    DOC_SALES_INVOICE: [{
        "document_no": "SI-001", "document_date": "2026-01-18", **_COMMON,
        "customer_code": "C-001", "customer_name": "示例客户",
        "project_code": "PJ260101001", "amount": "8800.00",
    }],
    DOC_BANK_RECEIPT: [{
        "document_no": "BR-001", "document_date": "2026-01-20", **_COMMON,
        "counterparty_code": "C-001", "counterparty_name": "示例客户",
        "account_code": "1002", "direction": "RECEIPT", "amount": "8800.00",
    }],
    DOC_RD_PROJECT: [{
        "document_no": "RD-P-001", "document_date": "2026-01-05", **_COMMON,
        "project_code": "RD260101001", "project_name": "视觉检测算法预研",
        "start_date": "2026-01-05", "end_date": "2026-06-30",
        "tech_goal": "完成缺陷检出率≥99.5% 的视觉方案",
        "approval_status": "APPROVED", "capitalize_stage": "EXPENSE",
        "amount": "0",
    }],
    DOC_RD_TIMESHEET: [{
        "document_no": "RD-TS-001", "line_no": "1", "document_date": "2026-01-12", **_COMMON,
        "employee_code": "E1001", "employee_name": "张三",
        "project_code": "RD260101001", "hours": "7.5",
        "approver_code": "E2001", "approver_name": "李四",
        "approval_status": "APPROVED", "attendance_hours": "8",
        "attendance_diff_flag": "N",
    }],
    DOC_RD_MATERIAL_DISPOSITION: [{
        "document_no": "RD-MD-001", "line_no": "1", "document_date": "2026-01-14", **_COMMON,
        "pick_order_no": "PICK-202601-001", "project_code": "RD260101001",
        "material_code": "M-RD-01", "amount": "1200.00",
        "disposition_type": "CONSUME", "offset_amount": "0",
    }],
    DOC_RD_EXPENSE_VOUCHER: [{
        "document_no": "RD-V-001", "line_no": "1", "document_date": "2026-01-31", **_COMMON,
        "project_code": "RD260101001", "account_code": "6602.01",
        "account_name": "研发费用-材料", "amount": "1200.00",
        "voucher_no": "JZ-202601-RD01", "mixed_use_alert": "N",
    }],
}


def template_rows(connector_type: str, document_type: str) -> List[Dict[str, str]]:
    aliases = create_connector(connector_type).aliases
    if document_type not in _SAMPLES:
        raise ValueError(f"不支持的单据类型: {document_type}")
    rows = []
    for sample in _SAMPLES[document_type]:
        values = {**sample, "document_no": f"{_PREFIX[connector_type]}-{sample['document_no']}"}
        rows.append({aliases.get(k, (k,))[0]: v for k, v in values.items()})
    return rows


def template_csv(connector_type: str, document_type: str) -> str:
    rows = template_rows(connector_type, document_type)
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()
