-- 北交所 IPO 内控：关联方及关联交易管控 + 母子公司资金往来红线（ZG-123~129、ZG-157）

CREATE TABLE IF NOT EXISTS related_parties (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL,
    party_name VARCHAR(200) NOT NULL,
    unified_social_credit_code VARCHAR(32),
    relation_type VARCHAR(50) NOT NULL,
    recognition_date DATE NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
    penetration_note TEXT,
    mapped_customer_id INTEGER,
    mapped_supplier_id INTEGER,
    is_controlling_shareholder BOOLEAN DEFAULT 0,
    remark TEXT,
    created_at DATETIME,
    updated_at DATETIME,
    FOREIGN KEY(tenant_id) REFERENCES tenants (id),
    CONSTRAINT uq_related_party_uscc UNIQUE (tenant_id, unified_social_credit_code)
);
CREATE INDEX IF NOT EXISTS ix_related_parties_tenant_status ON related_parties (tenant_id, status);
CREATE INDEX IF NOT EXISTS ix_related_parties_tenant_name ON related_parties (tenant_id, party_name);

CREATE TABLE IF NOT EXISTS related_party_reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL,
    related_party_id INTEGER NOT NULL,
    review_year INTEGER NOT NULL,
    review_period VARCHAR(20) NOT NULL,
    reviewer_id INTEGER,
    review_date DATE NOT NULL,
    review_result VARCHAR(30) NOT NULL,
    findings TEXT,
    created_at DATETIME,
    updated_at DATETIME,
    FOREIGN KEY(tenant_id) REFERENCES tenants (id),
    FOREIGN KEY(related_party_id) REFERENCES related_parties (id),
    FOREIGN KEY(reviewer_id) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS ix_rp_reviews_tenant_period ON related_party_reviews (tenant_id, review_year, review_period);

CREATE TABLE IF NOT EXISTS related_party_audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL,
    related_party_id INTEGER,
    actor_id INTEGER,
    action VARCHAR(40) NOT NULL,
    before_snapshot TEXT,
    after_snapshot TEXT,
    note VARCHAR(500),
    created_at DATETIME,
    updated_at DATETIME,
    FOREIGN KEY(tenant_id) REFERENCES tenants (id),
    FOREIGN KEY(related_party_id) REFERENCES related_parties (id),
    FOREIGN KEY(actor_id) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS ix_rp_audit_tenant_party ON related_party_audit_logs (tenant_id, related_party_id);

CREATE TABLE IF NOT EXISTS related_party_transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL,
    related_party_id INTEGER NOT NULL,
    transaction_type VARCHAR(50) NOT NULL,
    contract_no VARCHAR(100),
    amount_tax_incl NUMERIC(14, 2) NOT NULL,
    amount_tax_excl NUMERIC(14, 2) NOT NULL,
    pricing_basis VARCHAR(50) NOT NULL,
    comparable_avg_price NUMERIC(14, 2),
    price_variance_pct NUMERIC(8, 4),
    transaction_date DATE NOT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'DRAFT',
    approval_level VARCHAR(30) NOT NULL DEFAULT 'NONE',
    requires_graded_approval BOOLEAN DEFAULT 0,
    recused_approvers TEXT,
    approval_passed BOOLEAN DEFAULT 0,
    settled BOOLEAN DEFAULT 0,
    remark TEXT,
    created_at DATETIME,
    updated_at DATETIME,
    FOREIGN KEY(tenant_id) REFERENCES tenants (id),
    FOREIGN KEY(related_party_id) REFERENCES related_parties (id)
);
CREATE INDEX IF NOT EXISTS ix_rpt_tenant_status ON related_party_transactions (tenant_id, status);
CREATE INDEX IF NOT EXISTS ix_rpt_tenant_type ON related_party_transactions (tenant_id, transaction_type);
CREATE INDEX IF NOT EXISTS ix_rpt_tenant_party ON related_party_transactions (tenant_id, related_party_id);

CREATE TABLE IF NOT EXISTS intercompany_fund_ledgers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL,
    from_entity VARCHAR(100) NOT NULL,
    to_entity VARCHAR(100) NOT NULL,
    business_nature VARCHAR(50) NOT NULL,
    amount NUMERIC(14, 2) NOT NULL,
    settled_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
    balance NUMERIC(14, 2) NOT NULL,
    start_date DATE NOT NULL,
    end_date DATE,
    interest_rate_note VARCHAR(200),
    contract_attachment VARCHAR(500),
    related_party_id INTEGER,
    is_non_operating BOOLEAN DEFAULT 0,
    status VARCHAR(30) NOT NULL DEFAULT 'OPEN',
    remark TEXT,
    created_at DATETIME,
    updated_at DATETIME,
    FOREIGN KEY(tenant_id) REFERENCES tenants (id),
    FOREIGN KEY(related_party_id) REFERENCES related_parties (id)
);
CREATE INDEX IF NOT EXISTS ix_icf_tenant_status ON intercompany_fund_ledgers (tenant_id, status);
CREATE INDEX IF NOT EXISTS ix_icf_tenant_entities ON intercompany_fund_ledgers (tenant_id, from_entity, to_entity);

CREATE TABLE IF NOT EXISTS fund_occupation_alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL,
    ledger_id INTEGER,
    related_party_id INTEGER,
    alert_level VARCHAR(20) NOT NULL DEFAULT 'CRITICAL',
    alert_type VARCHAR(50) NOT NULL,
    message TEXT NOT NULL,
    blocked BOOLEAN DEFAULT 1,
    acknowledged BOOLEAN DEFAULT 0,
    actor_id INTEGER,
    created_at DATETIME,
    updated_at DATETIME,
    FOREIGN KEY(tenant_id) REFERENCES tenants (id),
    FOREIGN KEY(ledger_id) REFERENCES intercompany_fund_ledgers (id),
    FOREIGN KEY(related_party_id) REFERENCES related_parties (id),
    FOREIGN KEY(actor_id) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS ix_foa_tenant_level ON fund_occupation_alerts (tenant_id, alert_level);
CREATE INDEX IF NOT EXISTS ix_foa_tenant_ledger ON fund_occupation_alerts (tenant_id, ledger_id);

CREATE TABLE IF NOT EXISTS related_party_control_configs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL,
    price_variance_threshold_pct NUMERIC(8, 4) NOT NULL DEFAULT 10,
    material_amount_threshold NUMERIC(14, 2) NOT NULL DEFAULT 1000000,
    board_amount_threshold NUMERIC(14, 2) NOT NULL DEFAULT 5000000,
    shareholders_amount_threshold NUMERIC(14, 2) NOT NULL DEFAULT 30000000,
    created_at DATETIME,
    updated_at DATETIME,
    FOREIGN KEY(tenant_id) REFERENCES tenants (id),
    CONSTRAINT uq_rp_control_config_tenant UNIQUE (tenant_id)
);
