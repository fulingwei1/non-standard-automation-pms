# -*- coding: utf-8 -*-
"""金蝶云星空 K/3 Cloud 只读连接器（WebAPI ExecuteBillQuery）。"""

from typing import Any, Dict, List, Optional, Tuple

from app.services.erp_connector.connectors.base import BaseErpConnector, Rows, date_window
from app.services.erp_connector.connectors.normalizer import pick_fields
from app.services.erp_connector.connectors.transport import ConnectorError, HttpSession
from app.services.erp_connector.constants import (
    CONNECTOR_KINGDEE_CLOUD,
    DOC_BANK_RECEIPT,
    DOC_INVENTORY_MOVEMENT,
    DOC_SALES_INVOICE,
    DOC_VOUCHER,
    MAX_IMPORT_ROWS,
)
from app.services.erp_connector.parsing import to_text

_LOGIN = "/Kingdee.BOS.WebApi.ServicesStub.AuthService.LoginByAppSecret.common.kdsvc"
_QUERY = "/Kingdee.BOS.WebApi.ServicesStub.DynamicFormService.ExecuteBillQuery.common.kdsvc"
_PAGE_SIZE = 2000

# 单据类型 -> [(FormId, [(FieldKey, 落地字段名)], 固定字段)]
_Form = Tuple[str, Tuple[Tuple[str, str], ...], Dict[str, str]]
_HEAD = (("FBillNo", "FBillNo"), ("FDate", "FDate"))
_FORMS: Dict[str, List[_Form]] = {
    DOC_VOUCHER: [("GL_VOUCHER", _HEAD + (
        ("FEntity_FEntryID", "FEntryID"), ("FAccountBookID.FNumber", "FAccountBookID"),
        ("FAccountBookID.FName", "FAccountBookName"), ("FACCOUNTID.FNumber", "FAccountID"),
        ("FACCOUNTID.FName", "FAccountName"), ("FDEBIT", "FDebit"), ("FCREDIT", "FCredit"),
        ("FEXPLANATION", "FExplanation"), ("FYEAR", "FYear"), ("FPERIOD", "FPeriod"),
    ), {})],
    DOC_INVENTORY_MOVEMENT: [("PRD_PickMtrl", _HEAD + (
        ("FEntity_FEntryID", "FEntryID"), ("FStockOrgId.FNumber", "FStockOrgId"),
        ("FMaterialId.FNumber", "FMaterialId"), ("FActualQty", "FQty"), ("FAmount", "FAmount"),
    ), {"FDirection": "OUT"})],
    DOC_SALES_INVOICE: [("IV_SALESIC", _HEAD + (
        ("FSETTLEORGID.FNumber", "FSettleOrgId"), ("FCUSTOMERID.FNumber", "FCustomerID"),
        ("FCUSTOMERID.FName", "FCustomerName"), ("FALLAMOUNTFOR", "FAmount"),
    ), {})],
    DOC_BANK_RECEIPT: [
        ("AR_RECEIVEBILL", _HEAD + (
            ("FPAYORGID.FNumber", "FPayOrgId"), ("FCONTACTUNIT.FNumber", "FContactUnit"),
            ("FCONTACTUNIT.FName", "FOppositeName"), ("FREALRECAMOUNTFOR", "FAmount"),
        ), {"FDirection": "RECEIPT"}),
        ("AP_PAYBILL", _HEAD + (
            ("FPAYORGID.FNumber", "FPayOrgId"), ("FCONTACTUNIT.FNumber", "FContactUnit"),
            ("FCONTACTUNIT.FName", "FOppositeName"), ("FREALPAYAMOUNTFOR_H", "FAmount"),
        ), {"FDirection": "PAYMENT"}),
    ],
}


class KingdeeCloudConnector(BaseErpConnector):
    connector_type = CONNECTOR_KINGDEE_CLOUD
    aliases = {
        "document_no": ("FBillNo",),
        "line_no": ("FEntryID", "FEntity_FEntryID", "FSeq"),
        "document_date": ("FDate",),
        "accounting_period": ("FYearPeriod",),
        "entity_code": ("FAccountBookID", "FAccountBookID.FNumber", "FStockOrgId", "FSettleOrgId", "FPayOrgId"),
        "entity_name": ("FAccountBookName", "FAccountBookID.FName"),
        "customer_code": ("FCustomerID", "FCustomerID.FNumber"),
        "customer_name": ("FCustomerName", "FCustomerID.FName"),
        "supplier_code": ("FSupplierID", "FSupplierID.FNumber"),
        "supplier_name": ("FSupplierName", "FSupplierID.FName"),
        "counterparty_code": ("FContactUnit", "FOppositeBankAccount"),
        "counterparty_name": ("FOppositeName",),
        "account_code": ("FAccountID", "FAccountID.FNumber"),
        "account_name": ("FAccountName", "FAccountID.FName"),
        "project_code": ("FProjectID", "FProjectNo"),
        "material_code": ("FMaterialId", "FMaterialId.FNumber"),
        "currency": ("FCurrencyID", "FCurrencyID.FNumber"),
        "direction": ("FDirection",),
        "amount": ("FAmount", "FAllAmountFor", "FAllAmount"),
        "debit_amount": ("FDebit",),
        "credit_amount": ("FCredit",),
        "quantity": ("FQty", "FActualQty"),
        "summary": ("FExplanation", "FNote"),
        "is_reversal": ("FRedBlue",),
    }

    def prepare_fields(self, document_type, fields, row):
        if "accounting_period" not in fields:
            parts = pick_fields(row, {"year": ("FYear",), "period": ("FPeriod",)})
            if "year" in parts and "period" in parts:
                fields["accounting_period"] = f"{to_text(parts['year'])}-{to_text(parts['period'])}"
        return fields

    def _login(self, session: HttpSession) -> Dict[str, str]:
        if self.access_token:
            return {"kdservice-sessionid": self.access_token}
        if not (self.acct_id and self.username):
            raise ConnectorError("金蝶在线连接需要填写账套 ID 和集成用户")
        result = session.request_json("POST", _LOGIN, json={
            "acctID": self.acct_id, "username": self.username,
            "appId": self.app_key, "appSecret": self.app_secret, "lcid": 2052,
        })
        if not isinstance(result, dict) or result.get("LoginResultType") not in (1, -5):
            raise ConnectorError("金蝶登录失败，请检查账套、集成用户与应用密钥")
        return {}

    def probe(self, session: HttpSession) -> None:
        headers = self._login(session)
        form_id, columns, _ = _FORMS[DOC_VOUCHER][0]
        self._page(session, headers, form_id, columns, "", 0, 1)

    def query(self, session: HttpSession, document_type: str, period: Optional[str]) -> Rows:
        headers = self._login(session)
        window = date_window(period)
        condition = ""
        if window:
            condition = f"FDate >= '{window['start_date']}' AND FDate <= '{window['end_date']}'"
        rows: Rows = []
        for form_id, columns, fixed in _FORMS[document_type]:
            start = 0
            while True:
                page = self._page(session, headers, form_id, columns, condition, start, _PAGE_SIZE)
                names = [name for _, name in columns]
                rows.extend({**dict(zip(names, values)), **fixed} for values in page)
                if len(rows) > MAX_IMPORT_ROWS:
                    raise ConnectorError(f"单次拉取超过 {MAX_IMPORT_ROWS} 行，请指定会计期间")
                if len(page) < _PAGE_SIZE:
                    break
                start += _PAGE_SIZE
        return rows

    @staticmethod
    def _page(session, headers, form_id, columns, condition, start, limit) -> List[List[Any]]:
        data = session.request_json("POST", _QUERY, headers=headers, json={"data": {
            "FormId": form_id,
            "FieldKeys": ",".join(key for key, _ in columns),
            "FilterString": condition,
            "OrderString": "FID ASC",
            "TopRowCount": 0,
            "StartRow": start,
            "Limit": limit,
        }})
        if not isinstance(data, list) or any(
            not isinstance(r, list) or (r and isinstance(r[0], dict)) for r in data
        ):
            raise ConnectorError(f"金蝶查询 {form_id} 失败，请检查会话与单据查询权限")
        return data
