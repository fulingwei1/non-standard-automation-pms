# -*- coding: utf-8 -*-
"""各连接器内置标准模板：同一组样例按厂商字段名输出。"""

import csv
import io
from typing import Dict, List

from app.services.erp_connector.connectors import create_connector
from app.services.erp_connector.constants import (
    CONNECTOR_GENERIC_CSV,
    CONNECTOR_KINGDEE_CLOUD,
    CONNECTOR_YONYOU_NC,
    CONNECTOR_YONYOU_U9,
    DOC_BANK_RECEIPT,
    DOC_INVENTORY_MOVEMENT,
    DOC_SALES_INVOICE,
    DOC_VOUCHER,
    check_document_type,
)
from app.services.erp_connector.rd_templates import RD_SAMPLE_ISSUES, RD_TEMPLATES

_PREFIX = {
    CONNECTOR_KINGDEE_CLOUD: "KD",
    CONNECTOR_YONYOU_U9: "U9",
    CONNECTOR_YONYOU_NC: "NC",
    CONNECTOR_GENERIC_CSV: "GEN",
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
}


def template_rows(connector_type: str, document_type: str) -> List[Dict[str, str]]:
    aliases = create_connector(connector_type).aliases
    check_document_type(connector_type, document_type)
    if document_type in RD_TEMPLATES:
        return [dict(r) for r in RD_TEMPLATES[document_type]]
    if document_type not in _SAMPLES:
        raise ValueError(f"不支持的单据类型: {document_type}")
    rows = []
    for sample in _SAMPLES[document_type]:
        values = {**sample, "document_no": f"{_PREFIX[connector_type]}-{sample['document_no']}"}
        rows.append({aliases.get(k, (k,))[0]: v for k, v in values.items()})
    return rows


def sample_rows(connector_type: str, document_type: str) -> List[Dict[str, str]]:
    """模拟同步使用的样例；研发样例附带可触发红灯的记录。"""
    rows = template_rows(connector_type, document_type)
    return rows + [dict(r) for r in RD_SAMPLE_ISSUES.get(document_type, [])]


def template_csv(connector_type: str, document_type: str) -> str:
    rows = template_rows(connector_type, document_type)
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()
