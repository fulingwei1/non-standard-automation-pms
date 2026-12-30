# -*- coding: utf-8 -*-
"""用友 NC 只读连接器（OpenAPI 查询）。"""

from typing import Optional

from app.services.erp_connector.connectors.base import (
    BaseErpConnector,
    Rows,
    date_window,
    extract_rows,
)
from app.services.erp_connector.connectors.normalizer import pick_fields
from app.services.erp_connector.connectors.transport import ConnectorError, HttpSession
from app.services.erp_connector.constants import (
    CONNECTOR_YONYOU_NC,
    DOC_BANK_RECEIPT,
    DOC_INVENTORY_MOVEMENT,
    DOC_SALES_INVOICE,
    DOC_VOUCHER,
)
from app.services.erp_connector.parsing import to_text

_LOGIN = "/nccloud/opm/accesstoken"
_PATHS = {
    DOC_VOUCHER: "/nccloud/api/gl/voucher/list",
    DOC_INVENTORY_MOVEMENT: "/nccloud/api/ic/materialout/query",
    DOC_SALES_INVOICE: "/nccloud/api/so/saleinvoice/query",
    DOC_BANK_RECEIPT: "/nccloud/api/arap/gatheringbill/query",
}


class YonyouNcConnector(BaseErpConnector):
    connector_type = CONNECTOR_YONYOU_NC
    aliases = {
        "document_no": ("voucherno", "vbillcode", "billno", "pk_voucher"),
        "line_no": ("detailindex", "crowno", "rowno"),
        "document_date": ("prepareddate", "dbilldate", "billdate"),
        "accounting_period": ("yearmth", "caccountperiod"),
        "entity_code": ("pk_org", "pk_accountingbook", "orgcode"),
        "entity_name": ("orgname",),
        "customer_code": ("customercode", "ccustomerid", "customer"),
        "customer_name": ("customername",),
        "supplier_code": ("suppliercode", "cvendorid", "supplier"),
        "supplier_name": ("suppliername",),
        "counterparty_code": ("oppcode",),
        "counterparty_name": ("oppname",),
        "account_code": ("accountcode", "pk_accasoa"),
        "account_name": ("accountname",),
        "project_code": ("projectcode", "cprojectid"),
        "material_code": ("materialcode", "cmaterialvid"),
        "currency": ("pk_currtype", "currtype"),
        "direction": ("direction",),
        "amount": ("nmoney", "ncostmny", "ntaxmny", "money", "local_money"),
        "debit_amount": ("debitamount", "localdebitamount"),
        "credit_amount": ("creditamount", "localcreditamount"),
        "quantity": ("nnum",),
        "summary": ("explanation", "scomment", "vnote"),
        "is_reversal": ("isred",),
    }

    def prepare_fields(self, document_type, fields, row):
        if "accounting_period" not in fields:
            parts = pick_fields(row, {"year": ("year",), "period": ("period",)})
            if "year" in parts and "period" in parts:
                fields["accounting_period"] = f"{to_text(parts['year'])}-{to_text(parts['period'])}"
        return fields

    def _token(self, session: HttpSession) -> str:
        if self.access_token:
            return self.access_token
        result = session.request_json("POST", _LOGIN, data={
            "grant_type": "client_credentials", "client_id": self.app_key,
            "client_secret": self.app_secret, "biz_center": self.acct_id,
        })
        data = result.get("data") if isinstance(result, dict) else None
        token = data.get("access_token") if isinstance(data, dict) else None
        if not isinstance(token, str) or not token:
            raise ConnectorError("NC 获取令牌失败，请检查应用密钥与账套")
        return token

    def probe(self, session: HttpSession) -> None:
        if self.access_token:
            self.query(session, DOC_VOUCHER, None)
        else:
            self._token(session)

    def query(self, session: HttpSession, document_type: str, period: Optional[str]) -> Rows:
        headers = {"access_token": self._token(session), "client_id": self.app_key}
        window = date_window(period)
        body = {"pk_org": self.acct_id}
        if window:
            body.update(begindate=window["start_date"], enddate=window["end_date"])
        data = session.request_json("POST", _PATHS[document_type], headers=headers, json=body)
        if isinstance(data, dict) and data.get("success") is False:
            raise ConnectorError("NC 查询失败，请检查接口授权")
        return extract_rows(data)
