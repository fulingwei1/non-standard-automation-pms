-- 采购三方比价门禁与历史价格公允性预警（SQLite）
-- 2026-12-28

CREATE TABLE IF NOT EXISTS ppf_configs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER,
    comparison_threshold_amount NUMERIC(14,2) NOT NULL DEFAULT 10000,
    min_quote_count INTEGER NOT NULL DEFAULT 3,
    deviation_ratio_threshold NUMERIC(8,4) NOT NULL DEFAULT 0.10,
    require_premium_on_non_lowest BOOLEAN NOT NULL DEFAULT 1,
    is_active BOOLEAN DEFAULT 1,
    remark TEXT,
    updated_by INTEGER,
    created_at DATETIME,
    updated_at DATETIME,
    FOREIGN KEY(tenant_id) REFERENCES tenants(id),
    FOREIGN KEY(updated_by) REFERENCES users(id)
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_ppf_config_tenant ON ppf_configs(tenant_id);
CREATE INDEX IF NOT EXISTS idx_ppf_config_tenant ON ppf_configs(tenant_id);

CREATE TABLE IF NOT EXISTS ppf_rfqs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER,
    rfq_no VARCHAR(50) NOT NULL,
    project_id INTEGER,
    material_id INTEGER,
    material_code VARCHAR(50) NOT NULL,
    material_name VARCHAR(200) NOT NULL,
    specification VARCHAR(500),
    quantity NUMERIC(12,4) NOT NULL DEFAULT 1,
    estimated_amount NUMERIC(14,2) NOT NULL DEFAULT 0,
    status VARCHAR(30) NOT NULL DEFAULT 'DRAFT',
    is_single_source BOOLEAN NOT NULL DEFAULT 0,
    single_source_reason TEXT,
    single_source_approval_status VARCHAR(20) NOT NULL DEFAULT 'NONE',
    awarded_quote_id INTEGER,
    premium_reason TEXT,
    premium_approval_status VARCHAR(20) NOT NULL DEFAULT 'NONE',
    award_unit_price NUMERIC(14,4),
    award_amount NUMERIC(14,2),
    deviation_ratio NUMERIC(8,4),
    is_lowest_award BOOLEAN,
    remark TEXT,
    created_by INTEGER,
    awarded_by INTEGER,
    awarded_at DATETIME,
    created_at DATETIME,
    updated_at DATETIME,
    FOREIGN KEY(tenant_id) REFERENCES tenants(id),
    FOREIGN KEY(project_id) REFERENCES projects(id),
    FOREIGN KEY(material_id) REFERENCES materials(id),
    FOREIGN KEY(created_by) REFERENCES users(id),
    FOREIGN KEY(awarded_by) REFERENCES users(id)
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_ppf_rfq_tenant_no ON ppf_rfqs(tenant_id, rfq_no);
CREATE INDEX IF NOT EXISTS idx_ppf_rfq_tenant_status ON ppf_rfqs(tenant_id, status);
CREATE INDEX IF NOT EXISTS idx_ppf_rfq_material ON ppf_rfqs(material_code);
CREATE INDEX IF NOT EXISTS idx_ppf_rfq_project ON ppf_rfqs(project_id);

CREATE TABLE IF NOT EXISTS ppf_quotes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER,
    rfq_id INTEGER NOT NULL,
    supplier_id INTEGER,
    supplier_name VARCHAR(200) NOT NULL,
    unit_price_untaxed NUMERIC(14,4) NOT NULL DEFAULT 0,
    unit_price_taxed NUMERIC(14,4) NOT NULL DEFAULT 0,
    tax_rate NUMERIC(5,2) NOT NULL DEFAULT 13,
    delivery_days INTEGER,
    payment_terms VARCHAR(200),
    brand_model VARCHAR(200),
    is_valid BOOLEAN NOT NULL DEFAULT 1,
    quoted_at DATE,
    remark TEXT,
    created_at DATETIME,
    updated_at DATETIME,
    FOREIGN KEY(tenant_id) REFERENCES tenants(id),
    FOREIGN KEY(rfq_id) REFERENCES ppf_rfqs(id),
    FOREIGN KEY(supplier_id) REFERENCES vendors(id)
);
CREATE INDEX IF NOT EXISTS idx_ppf_quote_rfq ON ppf_quotes(rfq_id);
CREATE INDEX IF NOT EXISTS idx_ppf_quote_tenant ON ppf_quotes(tenant_id);
CREATE INDEX IF NOT EXISTS idx_ppf_quote_supplier ON ppf_quotes(supplier_id);

CREATE TABLE IF NOT EXISTS ppf_history_prices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER,
    material_id INTEGER,
    material_code VARCHAR(50) NOT NULL,
    specification VARCHAR(500) NOT NULL DEFAULT '',
    material_name VARCHAR(200),
    min_unit_price NUMERIC(14,4) NOT NULL DEFAULT 0,
    weighted_avg_price NUMERIC(14,4) NOT NULL DEFAULT 0,
    latest_unit_price NUMERIC(14,4) NOT NULL DEFAULT 0,
    deal_count INTEGER NOT NULL DEFAULT 0,
    total_quantity NUMERIC(14,4) NOT NULL DEFAULT 0,
    last_deal_date DATE,
    source VARCHAR(30) DEFAULT 'PO_AND_AWARD',
    created_at DATETIME,
    updated_at DATETIME,
    FOREIGN KEY(tenant_id) REFERENCES tenants(id),
    FOREIGN KEY(material_id) REFERENCES materials(id)
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_ppf_history_material_spec
    ON ppf_history_prices(tenant_id, material_code, specification);
CREATE INDEX IF NOT EXISTS idx_ppf_hist_tenant_code ON ppf_history_prices(tenant_id, material_code);

CREATE TABLE IF NOT EXISTS ppf_approvals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER,
    rfq_id INTEGER NOT NULL,
    approval_type VARCHAR(30) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    reason TEXT NOT NULL,
    requested_by INTEGER,
    decided_by INTEGER,
    decided_at DATETIME,
    decision_note TEXT,
    snapshot_json TEXT,
    created_at DATETIME,
    updated_at DATETIME,
    FOREIGN KEY(tenant_id) REFERENCES tenants(id),
    FOREIGN KEY(rfq_id) REFERENCES ppf_rfqs(id),
    FOREIGN KEY(requested_by) REFERENCES users(id),
    FOREIGN KEY(decided_by) REFERENCES users(id)
);
CREATE INDEX IF NOT EXISTS idx_ppf_approval_tenant_status ON ppf_approvals(tenant_id, status);
CREATE INDEX IF NOT EXISTS idx_ppf_approval_rfq ON ppf_approvals(rfq_id);

CREATE TABLE IF NOT EXISTS ppf_audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER,
    rfq_id INTEGER,
    action VARCHAR(50) NOT NULL,
    actor_id INTEGER,
    detail TEXT,
    created_at DATETIME NOT NULL,
    FOREIGN KEY(tenant_id) REFERENCES tenants(id),
    FOREIGN KEY(actor_id) REFERENCES users(id)
);
CREATE INDEX IF NOT EXISTS idx_ppf_audit_tenant_rfq ON ppf_audit_logs(tenant_id, rfq_id);
CREATE INDEX IF NOT EXISTS idx_ppf_audit_action ON ppf_audit_logs(action);
