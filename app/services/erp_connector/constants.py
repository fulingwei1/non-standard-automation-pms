# -*- coding: utf-8 -*-
"""ERP 连接器与清洗流水线常量。"""

CONNECTOR_KINGDEE_CLOUD = "KINGDEE_CLOUD"
CONNECTOR_YONYOU_U9 = "YONYOU_U9"
CONNECTOR_YONYOU_NC = "YONYOU_NC"
CONNECTOR_GENERIC_CSV = "GENERIC_CSV"

CONNECTOR_TYPES = (
    CONNECTOR_KINGDEE_CLOUD,
    CONNECTOR_YONYOU_U9,
    CONNECTOR_YONYOU_NC,
    CONNECTOR_GENERIC_CSV,
)

CONNECTOR_LABELS = {
    CONNECTOR_KINGDEE_CLOUD: "金蝶云星空 K/3 Cloud",
    CONNECTOR_YONYOU_U9: "用友 U9 Cloud",
    CONNECTOR_YONYOU_NC: "用友 NC",
    CONNECTOR_GENERIC_CSV: "通用 CSV/Excel/JSON",
}

DOC_VOUCHER = "VOUCHER"
DOC_INVENTORY_MOVEMENT = "INVENTORY_MOVEMENT"
DOC_SALES_INVOICE = "SALES_INVOICE"
DOC_BANK_RECEIPT = "BANK_RECEIPT"

DOCUMENT_TYPES = (
    DOC_VOUCHER,
    DOC_INVENTORY_MOVEMENT,
    DOC_SALES_INVOICE,
    DOC_BANK_RECEIPT,
)

DOCUMENT_LABELS = {
    DOC_VOUCHER: "财务凭证",
    DOC_INVENTORY_MOVEMENT: "领料/出库/存货流水",
    DOC_SALES_INVOICE: "销售发票/开票",
    DOC_BANK_RECEIPT: "银行收付款回单",
}

MAP_ACCOUNT_SUBJECT = "ACCOUNT_SUBJECT"
MAP_CUSTOMER = "CUSTOMER"
MAP_SUPPLIER = "SUPPLIER"
MAP_MATERIAL = "MATERIAL"
MAP_PROJECT = "PROJECT"

MAPPING_TYPES = (
    MAP_ACCOUNT_SUBJECT,
    MAP_CUSTOMER,
    MAP_SUPPLIER,
    MAP_MATERIAL,
    MAP_PROJECT,
)

MAPPING_LABELS = {
    MAP_ACCOUNT_SUBJECT: "会计科目映射",
    MAP_CUSTOMER: "客户映射",
    MAP_SUPPLIER: "供应商映射",
    MAP_MATERIAL: "物料映射",
    MAP_PROJECT: "项目映射",
}

ERR_MISSING_REQUIRED_FIELD = "MISSING_REQUIRED_FIELD"
ERR_INVALID_AMOUNT = "INVALID_AMOUNT"
ERR_DUPLICATE_RECORD = "DUPLICATE_RECORD"
ERR_UNMAPPED_SUBJECT = "UNMAPPED_SUBJECT"
ERR_CROSS_PERIOD_ANOMALY = "CROSS_PERIOD_ANOMALY"

ERROR_CODES = (
    ERR_MISSING_REQUIRED_FIELD,
    ERR_INVALID_AMOUNT,
    ERR_DUPLICATE_RECORD,
    ERR_UNMAPPED_SUBJECT,
    ERR_CROSS_PERIOD_ANOMALY,
)

ERROR_LABELS = {
    ERR_MISSING_REQUIRED_FIELD: "缺必填字段",
    ERR_INVALID_AMOUNT: "金额异常",
    ERR_DUPLICATE_RECORD: "重复记录（幂等跳过）",
    ERR_UNMAPPED_SUBJECT: "科目/项目未映射",
    ERR_CROSS_PERIOD_ANOMALY: "跨期异常",
}

MODE_ONLINE = "ONLINE"
MODE_OFFLINE = "OFFLINE"
CONNECTION_MODES = (MODE_ONLINE, MODE_OFFLINE)

SOURCE_ONLINE_PULL = "ONLINE_PULL"
SOURCE_MANUAL_IMPORT = "MANUAL_IMPORT"
SOURCE_RERUN = "RERUN"

BATCH_RUNNING = "RUNNING"
BATCH_SUCCESS = "SUCCESS"
BATCH_PARTIAL = "PARTIAL"
BATCH_FAILED = "FAILED"

# 标准模板字段（各连接器解析后归一到此口径）
STANDARD_FIELDS = (
    "document_no",
    "document_date",
    "entity_code",
    "entity_name",
    "counterparty_code",
    "counterparty_name",
    "account_code",
    "account_name",
    "project_code",
    "material_code",
    "currency",
    "amount",
    "debit_amount",
    "credit_amount",
    "quantity",
    "accounting_period",
)

# 内置样例模板（离线/测试稳定解析）
BUILTIN_TEMPLATES = {
    CONNECTOR_KINGDEE_CLOUD: {
        DOC_VOUCHER: [
            {
                "FBillNo": "KD-V-20260101-001",
                "FDate": "2026-01-15",
                "FAccountBookID": "100",
                "FAccountBookName": "总部账套",
                "FAccountID": "1002",
                "FAccountName": "银行存款",
                "FProjectID": "PJ260101001",
                "FDebit": "1000.00",
                "FCredit": "0",
                "FCurrencyID": "CNY",
                "FYearPeriod": "2026-01",
            }
        ],
        DOC_INVENTORY_MOVEMENT: [
            {
                "FBillNo": "KD-IM-001",
                "FDate": "2026-01-16",
                "FStockOrgId": "100",
                "FMaterialId": "M-001",
                "FQty": "10",
                "FAmount": "500.00",
                "FProjectID": "PJ260101001",
                "FYearPeriod": "2026-01",
            }
        ],
        DOC_SALES_INVOICE: [
            {
                "FBillNo": "KD-SI-001",
                "FDate": "2026-01-18",
                "FCustomerID": "C-001",
                "FCustomerName": "示例客户",
                "FAmount": "8800.00",
                "FAccountID": "1122",
                "FProjectID": "PJ260101001",
                "FYearPeriod": "2026-01",
            }
        ],
        DOC_BANK_RECEIPT: [
            {
                "FBillNo": "KD-BR-001",
                "FDate": "2026-01-20",
                "FOppositeBankAccount": "C-001",
                "FOppositeName": "示例客户",
                "FAmount": "8800.00",
                "FAccountID": "1002",
                "FYearPeriod": "2026-01",
            }
        ],
    },
    CONNECTOR_YONYOU_U9: {
        DOC_VOUCHER: [
            {
                "DocNo": "U9-V-001",
                "BusinessDate": "2026-01-15",
                "OrgCode": "U9-ORG",
                "OrgName": "U9组织",
                "AccountCode": "1002",
                "AccountName": "银行存款",
                "ProjectCode": "PJ260101001",
                "DebitMoney": "2000.00",
                "CreditMoney": "0",
                "Currency": "CNY",
                "Period": "2026-01",
            }
        ],
        DOC_INVENTORY_MOVEMENT: [
            {
                "DocNo": "U9-IM-001",
                "BusinessDate": "2026-01-16",
                "OrgCode": "U9-ORG",
                "ItemCode": "M-002",
                "Qty": "5",
                "Amount": "300.00",
                "ProjectCode": "PJ260101001",
                "Period": "2026-01",
            }
        ],
        DOC_SALES_INVOICE: [
            {
                "DocNo": "U9-SI-001",
                "BusinessDate": "2026-01-18",
                "CustomerCode": "C-002",
                "CustomerName": "U9客户",
                "Amount": "6600.00",
                "AccountCode": "1122",
                "ProjectCode": "PJ260101001",
                "Period": "2026-01",
            }
        ],
        DOC_BANK_RECEIPT: [
            {
                "DocNo": "U9-BR-001",
                "BusinessDate": "2026-01-20",
                "OppositeCode": "C-002",
                "OppositeName": "U9客户",
                "Amount": "6600.00",
                "AccountCode": "1002",
                "Period": "2026-01",
            }
        ],
    },
    CONNECTOR_YONYOU_NC: {
        DOC_VOUCHER: [
            {
                "voucherno": "NC-V-001",
                "prepareddate": "2026-01-15",
                "pk_org": "NC-ORG",
                "orgname": "NC组织",
                "accountcode": "1002",
                "accountname": "银行存款",
                "projectcode": "PJ260101001",
                "debitamount": "1500.00",
                "creditamount": "0",
                "pk_currtype": "CNY",
                "yearmth": "2026-01",
            }
        ],
        DOC_INVENTORY_MOVEMENT: [
            {
                "voucherno": "NC-IM-001",
                "prepareddate": "2026-01-16",
                "pk_org": "NC-ORG",
                "materialcode": "M-003",
                "nnum": "8",
                "nmoney": "400.00",
                "projectcode": "PJ260101001",
                "yearmth": "2026-01",
            }
        ],
        DOC_SALES_INVOICE: [
            {
                "voucherno": "NC-SI-001",
                "prepareddate": "2026-01-18",
                "customercode": "C-003",
                "customername": "NC客户",
                "nmoney": "9900.00",
                "accountcode": "1122",
                "projectcode": "PJ260101001",
                "yearmth": "2026-01",
            }
        ],
        DOC_BANK_RECEIPT: [
            {
                "voucherno": "NC-BR-001",
                "prepareddate": "2026-01-20",
                "oppcode": "C-003",
                "oppname": "NC客户",
                "nmoney": "9900.00",
                "accountcode": "1002",
                "yearmth": "2026-01",
            }
        ],
    },
    CONNECTOR_GENERIC_CSV: {
        DOC_VOUCHER: [
            {
                "document_no": "GEN-V-001",
                "document_date": "2026-01-15",
                "entity_code": "GEN-ORG",
                "entity_name": "通用组织",
                "account_code": "1002",
                "account_name": "银行存款",
                "project_code": "PJ260101001",
                "debit_amount": "1200.00",
                "credit_amount": "0",
                "currency": "CNY",
                "accounting_period": "2026-01",
            }
        ],
        DOC_INVENTORY_MOVEMENT: [
            {
                "document_no": "GEN-IM-001",
                "document_date": "2026-01-16",
                "entity_code": "GEN-ORG",
                "material_code": "M-010",
                "quantity": "12",
                "amount": "600.00",
                "project_code": "PJ260101001",
                "accounting_period": "2026-01",
            }
        ],
        DOC_SALES_INVOICE: [
            {
                "document_no": "GEN-SI-001",
                "document_date": "2026-01-18",
                "counterparty_code": "C-010",
                "counterparty_name": "通用客户",
                "amount": "5500.00",
                "account_code": "1122",
                "project_code": "PJ260101001",
                "accounting_period": "2026-01",
            }
        ],
        DOC_BANK_RECEIPT: [
            {
                "document_no": "GEN-BR-001",
                "document_date": "2026-01-20",
                "counterparty_code": "C-010",
                "counterparty_name": "通用客户",
                "amount": "5500.00",
                "account_code": "1002",
                "accounting_period": "2026-01",
            }
        ],
    },
}
