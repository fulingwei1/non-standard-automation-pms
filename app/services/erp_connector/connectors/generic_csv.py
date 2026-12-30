# -*- coding: utf-8 -*-
"""通用 CSV/Excel/JSON 标准模板连接器。"""

from typing import Any, Dict

from app.services.erp_connector.connectors.base import (
    BaseErpConnector,
    first_present,
    normalize_row,
)
from app.services.erp_connector.constants import (
    CONNECTOR_GENERIC_CSV,
    DOC_BANK_RECEIPT,
    DOC_INVENTORY_MOVEMENT,
    DOC_SALES_INVOICE,
    DOC_VOUCHER,
)


class GenericCsvConnector(BaseErpConnector):
    connector_type = CONNECTOR_GENERIC_CSV

    def map_row(self, document_type: str, row: Dict[str, Any]) -> Dict[str, Any]:
        common = dict(
            document_no=first_present(row, ("document_no", "单据号", "单号")),
            document_date=first_present(row, ("document_date", "单据日期", "日期")),
            entity_code=first_present(row, ("entity_code", "主体编码", "组织编码")),
            entity_name=first_present(row, ("entity_name", "主体名称", "组织名称")),
            counterparty_code=first_present(
                row, ("counterparty_code", "往来方编码", "客户编码")
            ),
            counterparty_name=first_present(
                row, ("counterparty_name", "往来方名称", "客户名称")
            ),
            account_code=first_present(row, ("account_code", "科目编码", "科目代码")),
            account_name=first_present(row, ("account_name", "科目名称")),
            project_code=first_present(row, ("project_code", "项目编码")),
            material_code=first_present(row, ("material_code", "物料编码")),
            currency=first_present(row, ("currency", "币种")) or "CNY",
            amount=first_present(row, ("amount", "金额")),
            debit_amount=first_present(row, ("debit_amount", "借方", "借方金额")),
            credit_amount=first_present(row, ("credit_amount", "贷方", "贷方金额")),
            quantity=first_present(row, ("quantity", "数量")),
            accounting_period=first_present(
                row, ("accounting_period", "会计期间", "期间")
            ),
            raw=row,
        )
        if document_type not in (
            DOC_VOUCHER,
            DOC_INVENTORY_MOVEMENT,
            DOC_SALES_INVOICE,
            DOC_BANK_RECEIPT,
        ):
            raise ValueError(f"不支持的单据类型: {document_type}")
        return normalize_row(**common)
