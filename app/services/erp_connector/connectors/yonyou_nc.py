# -*- coding: utf-8 -*-
"""用友 NC 只读连接器。"""

from typing import Any, Dict

from app.services.erp_connector.connectors.base import (
    BaseErpConnector,
    first_present,
    normalize_row,
)
from app.services.erp_connector.constants import (
    CONNECTOR_YONYOU_NC,
    DOC_BANK_RECEIPT,
    DOC_INVENTORY_MOVEMENT,
    DOC_SALES_INVOICE,
    DOC_VOUCHER,
)


class YonyouNcConnector(BaseErpConnector):
    connector_type = CONNECTOR_YONYOU_NC

    def map_row(self, document_type: str, row: Dict[str, Any]) -> Dict[str, Any]:
        if document_type == DOC_VOUCHER:
            return normalize_row(
                document_no=first_present(row, ("voucherno", "document_no")),
                document_date=first_present(
                    row, ("prepareddate", "document_date")
                ),
                entity_code=first_present(row, ("pk_org", "entity_code")),
                entity_name=first_present(row, ("orgname", "entity_name")),
                account_code=first_present(row, ("accountcode", "account_code")),
                account_name=first_present(row, ("accountname", "account_name")),
                project_code=first_present(row, ("projectcode", "project_code")),
                debit_amount=first_present(row, ("debitamount", "debit_amount")),
                credit_amount=first_present(row, ("creditamount", "credit_amount")),
                amount=first_present(row, ("nmoney", "amount")),
                currency=first_present(row, ("pk_currtype", "currency")) or "CNY",
                accounting_period=first_present(row, ("yearmth", "accounting_period")),
                raw=row,
            )
        if document_type == DOC_INVENTORY_MOVEMENT:
            return normalize_row(
                document_no=first_present(row, ("voucherno", "document_no")),
                document_date=first_present(
                    row, ("prepareddate", "document_date")
                ),
                entity_code=first_present(row, ("pk_org", "entity_code")),
                material_code=first_present(row, ("materialcode", "material_code")),
                project_code=first_present(row, ("projectcode", "project_code")),
                quantity=first_present(row, ("nnum", "quantity")),
                amount=first_present(row, ("nmoney", "amount")),
                accounting_period=first_present(row, ("yearmth", "accounting_period")),
                raw=row,
            )
        if document_type == DOC_SALES_INVOICE:
            return normalize_row(
                document_no=first_present(row, ("voucherno", "document_no")),
                document_date=first_present(
                    row, ("prepareddate", "document_date")
                ),
                counterparty_code=first_present(
                    row, ("customercode", "counterparty_code")
                ),
                counterparty_name=first_present(
                    row, ("customername", "counterparty_name")
                ),
                account_code=first_present(row, ("accountcode", "account_code")),
                project_code=first_present(row, ("projectcode", "project_code")),
                amount=first_present(row, ("nmoney", "amount")),
                accounting_period=first_present(row, ("yearmth", "accounting_period")),
                raw=row,
            )
        if document_type == DOC_BANK_RECEIPT:
            return normalize_row(
                document_no=first_present(row, ("voucherno", "document_no")),
                document_date=first_present(
                    row, ("prepareddate", "document_date")
                ),
                counterparty_code=first_present(row, ("oppcode", "counterparty_code")),
                counterparty_name=first_present(row, ("oppname", "counterparty_name")),
                account_code=first_present(row, ("accountcode", "account_code")),
                amount=first_present(row, ("nmoney", "amount")),
                accounting_period=first_present(row, ("yearmth", "accounting_period")),
                raw=row,
            )
        raise ValueError(f"不支持的单据类型: {document_type}")
