# -*- coding: utf-8 -*-
"""金蝶云星空 K/3 Cloud 只读连接器。"""

from typing import Any, Dict

from app.services.erp_connector.connectors.base import (
    BaseErpConnector,
    first_present,
    normalize_row,
)
from app.services.erp_connector.constants import (
    CONNECTOR_KINGDEE_CLOUD,
    DOC_BANK_RECEIPT,
    DOC_INVENTORY_MOVEMENT,
    DOC_SALES_INVOICE,
    DOC_VOUCHER,
)


class KingdeeCloudConnector(BaseErpConnector):
    connector_type = CONNECTOR_KINGDEE_CLOUD

    def map_row(self, document_type: str, row: Dict[str, Any]) -> Dict[str, Any]:
        if document_type == DOC_VOUCHER:
            return normalize_row(
                document_no=first_present(row, ("FBillNo", "BillNo", "document_no")),
                document_date=first_present(row, ("FDate", "Date", "document_date")),
                entity_code=first_present(
                    row, ("FAccountBookID", "FOrgId", "entity_code")
                ),
                entity_name=first_present(
                    row, ("FAccountBookName", "FOrgName", "entity_name")
                ),
                account_code=first_present(
                    row, ("FAccountID", "FAccountCode", "account_code")
                ),
                account_name=first_present(row, ("FAccountName", "account_name")),
                project_code=first_present(
                    row, ("FProjectID", "FProjectCode", "project_code")
                ),
                debit_amount=first_present(row, ("FDebit", "debit_amount")),
                credit_amount=first_present(row, ("FCredit", "credit_amount")),
                amount=first_present(row, ("FAmount", "amount")),
                currency=first_present(row, ("FCurrencyID", "currency")) or "CNY",
                accounting_period=first_present(
                    row, ("FYearPeriod", "accounting_period")
                ),
                raw=row,
            )
        if document_type == DOC_INVENTORY_MOVEMENT:
            return normalize_row(
                document_no=first_present(row, ("FBillNo", "document_no")),
                document_date=first_present(row, ("FDate", "document_date")),
                entity_code=first_present(row, ("FStockOrgId", "entity_code")),
                material_code=first_present(
                    row, ("FMaterialId", "FMaterialCode", "material_code")
                ),
                project_code=first_present(row, ("FProjectID", "project_code")),
                quantity=first_present(row, ("FQty", "quantity")),
                amount=first_present(row, ("FAmount", "amount")),
                accounting_period=first_present(
                    row, ("FYearPeriod", "accounting_period")
                ),
                raw=row,
            )
        if document_type == DOC_SALES_INVOICE:
            return normalize_row(
                document_no=first_present(row, ("FBillNo", "document_no")),
                document_date=first_present(row, ("FDate", "document_date")),
                counterparty_code=first_present(
                    row, ("FCustomerID", "counterparty_code")
                ),
                counterparty_name=first_present(
                    row, ("FCustomerName", "counterparty_name")
                ),
                account_code=first_present(row, ("FAccountID", "account_code")),
                project_code=first_present(row, ("FProjectID", "project_code")),
                amount=first_present(row, ("FAmount", "amount")),
                accounting_period=first_present(
                    row, ("FYearPeriod", "accounting_period")
                ),
                raw=row,
            )
        if document_type == DOC_BANK_RECEIPT:
            return normalize_row(
                document_no=first_present(row, ("FBillNo", "document_no")),
                document_date=first_present(row, ("FDate", "document_date")),
                counterparty_code=first_present(
                    row, ("FOppositeBankAccount", "FOppositeID", "counterparty_code")
                ),
                counterparty_name=first_present(
                    row, ("FOppositeName", "counterparty_name")
                ),
                account_code=first_present(row, ("FAccountID", "account_code")),
                amount=first_present(row, ("FAmount", "amount")),
                accounting_period=first_present(
                    row, ("FYearPeriod", "accounting_period")
                ),
                raw=row,
            )
        raise ValueError(f"不支持的单据类型: {document_type}")
