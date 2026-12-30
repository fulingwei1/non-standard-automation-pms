# -*- coding: utf-8 -*-
"""用友 U9 Cloud 只读连接器（OAuth2 取令牌 + WebAPI 查询）。"""

from typing import Optional

from app.services.erp_connector.connectors.base import (
    BaseErpConnector,
    Rows,
    date_window,
    extract_rows,
)
from app.services.erp_connector.connectors.transport import ConnectorError, HttpSession
from app.services.erp_connector.constants import (
    CONNECTOR_YONYOU_U9,
    DOC_BANK_RECEIPT,
    DOC_INVENTORY_MOVEMENT,
    DOC_SALES_INVOICE,
    DOC_VOUCHER,
)

_LOGIN = "/webapi/OAuth2/AuthLogin"
_PATHS = {
    DOC_VOUCHER: "/webapi/Voucher/Query",
    DOC_INVENTORY_MOVEMENT: "/webapi/IssueDoc/Query",
    DOC_SALES_INVOICE: "/webapi/ARBill/Query",
    DOC_BANK_RECEIPT: "/webapi/RecBill/Query",
}


class YonyouU9Connector(BaseErpConnector):
    connector_type = CONNECTOR_YONYOU_U9
    aliases = {
        "document_no": ("DocNo", "VoucherDisplayCode"),
        "line_no": ("DocLineNo", "SerialNo", "LineNum"),
        "document_date": ("BusinessDate", "CreateDate"),
        "accounting_period": ("Period", "PostedPeriod"),
        "entity_code": ("OrgCode", "SOBCode"),
        "entity_name": ("OrgName",),
        "customer_code": ("CustomerCode",),
        "customer_name": ("CustomerName",),
        "supplier_code": ("SupplierCode",),
        "supplier_name": ("SupplierName",),
        "counterparty_code": ("OppositeCode",),
        "counterparty_name": ("OppositeName",),
        "account_code": ("AccountCode",),
        "account_name": ("AccountName",),
        "project_code": ("ProjectCode",),
        "material_code": ("ItemCode",),
        "currency": ("Currency", "CurrencyCode"),
        "direction": ("Direction",),
        "amount": ("Amount", "TotalMoney", "CostAmt"),
        "debit_amount": ("DebitMoney", "AccountedDr"),
        "credit_amount": ("CreditMoney", "AccountedCr"),
        "quantity": ("Qty", "IssuedQty"),
        "summary": ("Abstracts", "Memo"),
        "is_reversal": ("IsReversal",),
    }

    def _token(self, session: HttpSession) -> str:
        if self.access_token:
            return self.access_token
        if not (self.acct_id and self.username):
            raise ConnectorError("U9 在线连接需要填写企业编码（账套）和集成用户")
        result = session.request_json("GET", _LOGIN, params={
            "clientid": self.app_key, "clientsecret": self.app_secret,
            "entCode": self.acct_id, "userCode": self.username,
        })
        token = result.get("Data") if isinstance(result, dict) else None
        if not isinstance(token, str) or not token:
            raise ConnectorError("U9 登录失败，请检查企业编码、集成用户与应用密钥")
        return token

    def probe(self, session: HttpSession) -> None:
        if self.access_token:
            self.query(session, DOC_VOUCHER, None)
        else:
            self._token(session)

    def query(self, session: HttpSession, document_type: str, period: Optional[str]) -> Rows:
        token = self._token(session)
        window = date_window(period)
        body = {"OrgCode": self.acct_id}
        if window:
            body.update(StartDate=window["start_date"], EndDate=window["end_date"])
        data = session.request_json("POST", _PATHS[document_type], headers={"token": token}, json=body)
        if isinstance(data, dict) and data.get("Success") is False:
            raise ConnectorError("U9 查询失败，请检查接口授权")
        return extract_rows(data)
