-- 北交所 IPO 研发成本硬隔离（ZG-088/145/146/160/161）SQLite

CREATE TABLE IF NOT EXISTS rd_contract_boundary_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL,
    rule_code VARCHAR(40) NOT NULL,
    rule_name VARCHAR(100) NOT NULL,
    project_type VARCHAR(30) NOT NULL,
    rd_expense_accounts VARCHAR(64) NOT NULL DEFAULT '6604/5301',
    contract_cost_accounts VARCHAR(64) NOT NULL DEFAULT '1471/5001',
    description TEXT,
    is_active BOOLEAN NOT NULL DEFAULT 1,
    created_by INTEGER,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    UNIQUE (tenant_id, rule_code)
);

CREATE TABLE IF NOT EXISTS rd_project_classifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL,
    rd_project_id INTEGER,
    project_code VARCHAR(40) NOT NULL,
    project_name VARCHAR(200) NOT NULL,
    classification VARCHAR(30) NOT NULL,
    order_signed_at DATETIME,
    contract_cutoff_date DATE,
    linked_sales_order_no VARCHAR(64),
    linked_contract_no VARCHAR(64),
    boundary_rule_id INTEGER,
    status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
    notes TEXT,
    created_by INTEGER,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    UNIQUE (tenant_id, project_code)
);

CREATE TABLE IF NOT EXISTS rd_boundary_intercept_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL,
    classification_id INTEGER NOT NULL,
    attempt_type VARCHAR(30) NOT NULL,
    attempt_at DATETIME NOT NULL,
    amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
    attempted_account VARCHAR(32) NOT NULL,
    forced_account VARCHAR(32) NOT NULL,
    source_ref VARCHAR(100),
    description TEXT,
    actor_user_id INTEGER,
    is_immutable BOOLEAN NOT NULL DEFAULT 1,
    payload_json TEXT,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL
);

CREATE TABLE IF NOT EXISTS rd_tech_spinoff_approvals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL,
    classification_id INTEGER NOT NULL,
    title VARCHAR(200) NOT NULL,
    technical_review_basis TEXT NOT NULL,
    finance_review_notes TEXT,
    amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
    status VARCHAR(20) NOT NULL DEFAULT 'DRAFT',
    submitted_by INTEGER,
    approved_by INTEGER,
    approved_at DATETIME,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL
);

CREATE TABLE IF NOT EXISTS rd_timesheet_keyword_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL,
    keyword VARCHAR(50) NOT NULL,
    category VARCHAR(40) NOT NULL DEFAULT 'NON_RD',
    target_reclass VARCHAR(40) NOT NULL DEFAULT 'CONTRACT_FULFILLMENT',
    is_active BOOLEAN NOT NULL DEFAULT 1,
    is_builtin BOOLEAN NOT NULL DEFAULT 0,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    UNIQUE (tenant_id, keyword)
);

CREATE TABLE IF NOT EXISTS rd_timesheet_compliance_checks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL,
    timesheet_ref VARCHAR(64) NOT NULL,
    employee_name VARCHAR(100),
    work_date DATE,
    hours NUMERIC(10, 2) NOT NULL DEFAULT 0,
    description TEXT,
    hit_keywords TEXT,
    original_account VARCHAR(32) NOT NULL DEFAULT '6604',
    suggested_reclass VARCHAR(40),
    status VARCHAR(20) NOT NULL DEFAULT 'HIT',
    v1_snapshot TEXT,
    v2_snapshot TEXT,
    cleaned_at DATETIME,
    cleaned_by INTEGER,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL
);

CREATE TABLE IF NOT EXISTS rd_expense_reclassifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL,
    expense_ref VARCHAR(64) NOT NULL,
    employee_name VARCHAR(100),
    expense_date DATE,
    amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
    expense_type VARCHAR(30) NOT NULL DEFAULT 'TRAVEL',
    original_account VARCHAR(32) NOT NULL,
    expense_nature VARCHAR(40) NOT NULL,
    suggested_debit_account VARCHAR(32),
    suggested_credit_account VARCHAR(32),
    journal_suggestion TEXT,
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    before_rd_amount NUMERIC(14, 2),
    after_rd_amount NUMERIC(14, 2),
    notes TEXT,
    created_by INTEGER,
    processed_by INTEGER,
    processed_at DATETIME,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_rd_boundary_rule_tenant ON rd_contract_boundary_rules(tenant_id);
CREATE INDEX IF NOT EXISTS idx_rd_proj_class_tenant ON rd_project_classifications(tenant_id);
CREATE INDEX IF NOT EXISTS idx_rd_intercept_tenant ON rd_boundary_intercept_logs(tenant_id);
CREATE INDEX IF NOT EXISTS idx_rd_ts_keyword_tenant ON rd_timesheet_keyword_rules(tenant_id);
CREATE INDEX IF NOT EXISTS idx_rd_ts_check_tenant ON rd_timesheet_compliance_checks(tenant_id);
CREATE INDEX IF NOT EXISTS idx_rd_exp_reclass_tenant ON rd_expense_reclassifications(tenant_id);
