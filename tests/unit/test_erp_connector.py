# -*- coding: utf-8 -*-
"""ERP 连接器解析、在线协议与清洗规则单元测试。"""

import io
import json
from datetime import date
from decimal import Decimal

import httpx
import pytest
from openpyxl import Workbook

from app.services.erp_connector import constants as c
from app.services.erp_connector.cleaning_pipeline import (
    CleaningContext,
    assign_line_numbers,
    compute_source_hash,
    validate_row,
)
from app.services.erp_connector.connectors import create_connector, transport
from app.services.erp_connector.parsing import parse_date, parse_decimal, parse_period
from app.services.erp_connector.templates import template_csv, template_rows
from app.services.finance_voucher_export.exporters import HEADERS, FinanceVoucherExporter

MAPS = {
    c.MAP_ACCOUNT_SUBJECT: {
        "1002": "bank",
        "1403": "material",
        "5001.01": "material_out",
        "6602.01": "rd_material",
    },
    c.MAP_PROJECT: {"PJ260101001": "PJ-INNER", "RD260101001": "RD-INNER"},
    c.MAP_CUSTOMER: {"C-001": "CUST-1"},
    c.MAP_MATERIAL: {"M-001": "MAT-1", "M-RD-01": "MAT-RD"},
}


def _ctx(doc=c.DOC_VOUCHER, **kw):
    return CleaningContext(tenant_id=1, source_key="SRC", document_type=doc, mappings=MAPS, **kw)


def _row(doc=c.DOC_VOUCHER, **overrides):
    raw = {
        "document_no": "V1", "document_date": "2026-01-15", "entity_code": "ORG",
        "account_code": "1002", "project_code": "PJ260101001", "amount": "100.00",
    }
    raw.update(overrides)
    return create_connector(c.CONNECTOR_GENERIC_CSV).map_row(doc, raw)


def _code(row, ctx=None):
    _, issue = validate_row(ctx or _ctx(), row)
    return issue and issue["error_code"]


@pytest.mark.parametrize("connector_type", c.CONNECTOR_TYPES)
@pytest.mark.parametrize("document_type", c.DOCUMENT_TYPES)
def test_builtin_templates_pass_cleaning(connector_type, document_type):
    connector = create_connector(connector_type)
    rows = connector.parse(document_type, template_csv(connector_type, document_type))
    assert rows == connector.parse(document_type, json.dumps(template_rows(connector_type, document_type)))
    ctx = _ctx(document_type, declared_period="2026-01")
    for row in rows:
        cleaned, issue = validate_row(ctx, row)
        assert issue is None
        assert cleaned["entity_code"] == "ORG01"
        if document_type in c.RD_ZERO_AMOUNT_ALLOWED:
            assert cleaned["amount"] is not None and cleaned["amount"] >= 0
        else:
            assert cleaned["amount"] > 0


def test_vendor_specific_fields():
    kd = create_connector(c.CONNECTOR_KINGDEE_CLOUD).map_row(c.DOC_VOUCHER, {
        "FBillNo": "KD1", "FDate": "2026-01-05T00:00:00", "FAccountBookID.FNumber": "001",
        "FACCOUNTID.FNumber": "1002", "FDEBIT": 0, "FCREDIT": 88.5,
        "FYEAR": 2026, "FPERIOD": 1, "FCurrencyID": "PRE001",
    })
    assert (kd["entity_code"], kd["direction"], kd["amount"]) == ("001", "CREDIT", Decimal("88.50"))
    assert (kd["accounting_period"], kd["currency"]) == ("2026-01", "CNY")
    nc = create_connector(c.CONNECTOR_YONYOU_NC).map_row(c.DOC_INVENTORY_MOVEMENT, {
        "vbillcode": "N1", "dbilldate": "2026-01-05 00:00:00", "pk_org": "O",
        "cmaterialvid": "M-001", "nnum": "2.5", "ncostmny": "10", "year": "2026", "period": "01",
    })
    assert (nc["material_code"], nc["quantity"], nc["accounting_period"]) == ("M-001", Decimal("2.5"), "2026-01")


@pytest.mark.parametrize("fmt,connector_type", [
    ("kingdee", c.CONNECTOR_KINGDEE_CLOUD), ("yonyou", c.CONNECTOR_YONYOU_U9),
    ("yonyou", c.CONNECTOR_YONYOU_NC), ("generic", c.CONNECTOR_GENERIC_CSV),
])
def test_accepts_existing_voucher_export(fmt, connector_type):
    exporter = FinanceVoucherExporter.__new__(FinanceVoucherExporter)
    line = {"summary": "领料", "project_code": "PJ260101001", "customer_name": "甲公司"}
    vouchers = [{"voucher_no": "JZ-202601-0001", "voucher_date": "2026-01-31", "lines": [
        {**line, "account_code": "5001.01", "debit": 60},
        {**line, "summary": "补料", "account_code": "5001.01", "debit": 40},
        {**line, "account_code": "1403", "credit": 100},
    ]}]
    text = exporter._to_csv(exporter._flatten_rows(vouchers, fmt), fmt)
    assert text.startswith(HEADERS[fmt][0])
    ctx = _ctx(default_entity_code="ORG")
    for expected in (None, c.ERR_DUPLICATE_RECORD):
        rows = create_connector(connector_type).parse(c.DOC_VOUCHER, text)
        assign_line_numbers(c.DOC_VOUCHER, rows)
        assert [_code(r, ctx) for r in rows] == [expected] * 3


def test_excel_and_gbk_payloads():
    book = Workbook()
    book.active.append(["单据号", "单据日期", "主体编码", "金额"])
    book.active.append(["00123", date(2026, 1, 3), "ORG", 12.5])
    buf = io.BytesIO()
    book.save(buf)
    connector = create_connector(c.CONNECTOR_GENERIC_CSV)
    row = connector.parse(c.DOC_BANK_RECEIPT, buf.getvalue())[0]
    assert (row["document_no"], row["document_date"], row["amount"]) == ("00123", date(2026, 1, 3), Decimal("12.50"))
    gbk = "单据号,日期,金额\nA1,2026/1/3,5".encode("gbk")
    assert connector.parse(c.DOC_BANK_RECEIPT, gbk)[0]["document_no"] == "A1"


@pytest.mark.parametrize("payload", ["[{bad", "[1, 2]", b"PK\x03\x04broken"])
def test_malformed_payload_rejected(payload):
    with pytest.raises(ValueError):
        create_connector(c.CONNECTOR_GENERIC_CSV).parse(c.DOC_VOUCHER, payload)


def test_parsers():
    assert parse_date("20260131") == date(2026, 1, 31)
    assert parse_date("20260230") is None
    assert parse_period("202601") == parse_period("2026-1") == "2026-01"
    assert parse_period("2026-13") is None
    assert parse_decimal("¥1,234.565") == Decimal("1234.57")


@pytest.mark.parametrize("field", ["document_no", "document_date", "entity_code", "amount", "account_code"])
def test_missing_required_field(field):
    _, issue = validate_row(_ctx(), _row(**{field: ""}))
    assert (issue["error_code"], issue["field_name"]) == (c.ERR_MISSING_REQUIRED_FIELD, field)


def test_invalid_compact_date_is_row_error():
    _, issue = validate_row(_ctx(), _row(document_date="20260230"))
    assert issue["error_code"] == c.ERR_MISSING_REQUIRED_FIELD and "20260230" in issue["error_message"]


@pytest.mark.parametrize("amount", ["abc", "0", "0.001", "-5", "NaN", "sNaN", "Infinity", "-inf", "1e30", "9" * 13])
def test_invalid_amount(amount):
    assert _code(_row(amount=amount)) == c.ERR_INVALID_AMOUNT


def test_debit_credit_rules():
    assert _code(_row(amount="", debit_amount="-10")) == c.ERR_INVALID_AMOUNT
    assert _code(_row(amount="", debit_amount="10", credit_amount="10")) == c.ERR_INVALID_AMOUNT
    assert _code(_row(amount="", debit_amount="x", credit_amount="0")) == c.ERR_INVALID_AMOUNT
    assert _code(_row(amount="-10", is_reversal="Y")) is None


def test_duplicate_key_includes_source_and_line():
    ctx = _ctx()
    assert _code(_row(line_no="1"), ctx) is None
    assert _code(_row(line_no="2"), ctx) is None
    assert _code(_row(line_no="1", amount="200"), ctx) == c.ERR_DUPLICATE_RECORD
    base = compute_source_hash(1, "A", "VOUCHER", "V1", "1")
    assert base != compute_source_hash(1, "B", "VOUCHER", "V1", "1")
    assert base != compute_source_hash(2, "A", "VOUCHER", "V1", "1")
    # 单头单据忽略金额等非标识字段
    inv = _ctx(c.DOC_SALES_INVOICE)
    assign_line_numbers(c.DOC_SALES_INVOICE, rows := [_row(c.DOC_SALES_INVOICE), _row(c.DOC_SALES_INVOICE, amount="9")])
    assert [_code(r, inv) for r in rows] == [None, c.ERR_DUPLICATE_RECORD]


def test_mapping_rules():
    _, issue = validate_row(_ctx(c.DOC_SALES_INVOICE), _row(c.DOC_SALES_INVOICE, account_code="9999", project_code="X"))
    assert issue["error_code"] == c.ERR_UNMAPPED_SUBJECT
    assert [u["erp_code"] for u in issue["unmapped"]] == ["9999", "X"]
    cleaned, _ = validate_row(_ctx(), _row(customer_code="C-001", material_code="M-001"))
    assert cleaned["pms_account_code"] == "bank" and cleaned["pms_project_code"] == "PJ-INNER"
    assert cleaned["pms_counterparty_code"] == "CUST-1" and cleaned["pms_material_code"] == "MAT-1"


def test_cross_period_uses_document_date():
    assert _code(_row(), _ctx(declared_period="2026-02")) == c.ERR_CROSS_PERIOD_ANOMALY
    assert _code(_row(accounting_period="2026-02"), _ctx(declared_period="2026-02")) == c.ERR_CROSS_PERIOD_ANOMALY
    assert _code(_row(accounting_period="2026-02")) == c.ERR_CROSS_PERIOD_ANOMALY
    assert _code(_row(accounting_period="abc")) == c.ERR_CROSS_PERIOD_ANOMALY
    assert _code(_row(document_date="2026-01-31"), _ctx(declared_period="2026-01")) is None


def _online(connector_type, monkeypatch, handler, **kw):
    monkeypatch.setattr(transport, "TRANSPORT_OVERRIDE", httpx.MockTransport(handler))
    options = {"app_key": "ak", "app_secret": "sk", "acct_id": "A1", "username": "u", **kw}
    return create_connector(connector_type, base_url="https://erp.example.com", connection_mode="ONLINE", **options)


def test_kingdee_online_pull(monkeypatch):
    def handler(request):
        body = json.loads(request.content)
        if "LoginByAppSecret" in request.url.path:
            assert body["appSecret"] == "sk"
            return httpx.Response(200, json={"LoginResultType": 1})
        assert "2026-01-31" in body["data"]["FilterString"]
        return httpx.Response(200, json=[["KD9", "2026-01-10T00:00:00", "001", "C-001", "甲", 300]])

    rows = _online(c.CONNECTOR_KINGDEE_CLOUD, monkeypatch, handler).pull(c.DOC_SALES_INVOICE, "2026-01")
    assert rows[0]["document_no"] == "KD9" and rows[0]["counterparty_type"] == c.MAP_CUSTOMER


@pytest.mark.parametrize("connector_type,login,envelope,header", [
    (c.CONNECTOR_YONYOU_U9, {"Success": True, "Data": "tok"}, "Data", "token"),
    (c.CONNECTOR_YONYOU_NC, {"success": True, "data": {"access_token": "tok"}}, "data", "access_token"),
])
def test_yonyou_online_pull(monkeypatch, connector_type, login, envelope, header):
    sample = template_rows(connector_type, c.DOC_VOUCHER)

    def handler(request):
        if header not in request.headers:
            return httpx.Response(200, json=login)
        assert request.headers[header] == "tok"
        return httpx.Response(200, json={envelope: sample})

    connector = _online(connector_type, monkeypatch, handler)
    assert connector.test_connection()[0] is True
    assert len(connector.pull(c.DOC_VOUCHER, "2026-01")) == 2


def test_online_failure_never_falls_back(monkeypatch):
    connector = _online(c.CONNECTOR_GENERIC_CSV, monkeypatch, lambda r: httpx.Response(500))
    ok, message = connector.test_connection()
    assert not ok and "500" in message and "sk" not in message
    with pytest.raises(transport.ConnectorError):
        connector.pull(c.DOC_VOUCHER)


@pytest.mark.parametrize("url", ["ftp://x", "http://u:p@x.com", "http://127.0.0.1:8000", "http://169.254.169.254"])
def test_unsafe_urls_blocked(url, monkeypatch):
    monkeypatch.delenv("ERP_CONNECTOR_ALLOWED_HOSTS", raising=False)
    connector = create_connector(c.CONNECTOR_GENERIC_CSV, base_url=url, access_token="t", connection_mode="ONLINE")
    assert connector.test_connection()[0] is False
