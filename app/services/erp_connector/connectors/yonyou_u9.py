# -*- coding: utf-8 -*-
"""用友 U9 Cloud 只读连接器。"""

from typing import Any, Dict

from app.services.erp_connector.connectors.base import (
    BaseErpConnector,
    first_present,
    normalize_row,
)
from app.services.erp_connector.constants import (
    CONNECTOR_YONYOU_U9,
    DOC_BANK_RECEIPT,
    DOC_INVENTORY_MOVEMENT,
    DOC_SALES_INVOICE,
    DOC_VOUCHER,
)


class YonyouU9Connector(BaseErpConnector):
    connector_type = CONNECTOR_YONYOU_U9

    def map_row(self, document_type: str, row: Dict[str, Any]) -> Dict[str, Any]:
        if document_type == DOC_VOUCHER:
            return normalize_row(
                document_no=first_present(row, ("DocNo", "document_no")),
                document_date=first_present(
                    row, ("BusinessDate", "document_date")
                ),
                entity_code=first_present(row, ("OrgCode", "entity_code")),
                entity_name=first_present(row, ("OrgName", "entity_name")),
                account_code=first_present(row, ("AccountCode", "account_code")),
                account_name=first_present(row, ("AccountName", "account_name")),
                project_code=first_present(row, ("ProjectCode", "project_code")),
                debit_amount=first_present(row, ("DebitMoney", "debit_amount")),
                credit_amount=first_present(row, ("CreditMoney", "credit_amount")),
                amount=first_present(row, ("Amount", "amount")),
                currency=first_present(row, ("Currency", "currency")) or "CNY",
                accounting_period=first_present(row, ("Period", "accounting_period")),
                raw=row,
            )
        if document_type == DOC_INVENTORY_MOVEMENT:
            return normalize_row(
                document_no=first_present(row, ("DocNo", "document_no")),
                document_date=first_present(
                    row, ("BusinessDate", "document_date")
                ),
                entity_code=first_present(row, ("OrgCode", "entity_code")),
                material_code=first_present(row, ("ItemCode", "material_code")),
                project_code=first_present(row, ("ProjectCode", "project_code")),
                quantity=first_present(row, ("Qty", "quantity")),
                amount=first_present(row, ("Amount", "amount")),
                accounting_period=first_present(row, ("Period", "accounting_period")),
                raw=row,
            )
        if document_type == DOC_SALES_INVOICE:
            return normalize_row(
                document_no=first_present(row, ("DocNo", "document_no")),
                document_date=first_present(
                    row, ("BusinessDate", "document_date")
                ),
                counterparty_code=first_present(
                    row, ("CustomerCode", "counterparty_code")
                ),
                counterparty_name=first_present(
                    row, ("CustomerName", "counterparty_name")
                ),
                account_code=first_present(row, ("AccountCode", "account_code")),
                project_code=first_present(row, ("ProjectCode", "project_code")),
                amount=first_present(row, ("Amount", "amount")),
                accounting_period=first_present(row, ("Period", "accounting_period")),
                raw=row,
            )
        if document_type == DOC_BANK_RECEIPT:
            return normalize_row(
                document_no=first_present(row, ("DocNo", "document_no")),
                document_date=first_present(
                    row, ("BusinessDate", "document_date")
                ),
                counterparty_code=first_present(
                    row, ("OppositeCode", "counterparty_code")
                ),
                counterparty_name=first_present(
                    row, ("OppositeName", "counterparty_name")
                ),
                account_code=first_present(row, ("AccountCode", "account_code")),
                amount=first_present(row, ("Amount", "amount")),
                accounting_period=first_present(row, ("Period", "accounting_period")),
                raw=row,
            )
        raise ValueError(f"不支持的单据类型: {document_type}")
