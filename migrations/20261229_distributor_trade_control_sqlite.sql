-- IPO 内控模块 4：经销商穿透 + 零配件/贸易收入确认（SQLite）
-- ZG-069 / ZG-075 / ZG-076 / ZG-084

CREATE TABLE IF NOT EXISTS distributors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER,
    code VARCHAR(50) NOT NULL,
    name VARCHAR(200) NOT NULL,
    region VARCHAR(100),
    mode VARCHAR(20) NOT NULL DEFAULT 'BUYOUT',
    credit_level VARCHAR(20),
    credit_limit NUMERIC(14, 2) DEFAULT 0,
    annual_target_amount NUMERIC(14, 2) DEFAULT 0,
    rebate_rate NUMERIC(8, 4) DEFAULT 0,
    return_policy TEXT,
    is_related_party BOOLEAN NOT NULL DEFAULT 0,
    is_active BOOLEAN NOT NULL DEFAULT 1,
    remark TEXT,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    FOREIGN KEY (tenant_id) REFERENCES tenants(id)
);

CREATE INDEX IF NOT EXISTS idx_distributors_tenant_code ON distributors(tenant_id, code);
CREATE INDEX IF NOT EXISTS idx_distributors_tenant_active ON distributors(tenant_id, is_active);

CREATE TABLE IF NOT EXISTS distributor_sellthrough_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER,
    distributor_id INTEGER NOT NULL,
    period_year INTEGER NOT NULL,
    period_month INTEGER NOT NULL,
    ship_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
    terminal_customer_name VARCHAR(200),
    terminal_receipt_date DATE,
    terminal_sales_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
    ending_inventory_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
    return_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
    sellthrough_rate NUMERIC(8, 4),
    inventory_ratio NUMERIC(8, 4),
    is_quarter_end_push BOOLEAN NOT NULL DEFAULT 0,
    is_year_end_push BOOLEAN NOT NULL DEFAULT 0,
    alert_level VARCHAR(20) NOT NULL DEFAULT 'NONE',
    alert_reasons JSON,
    remark TEXT,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    FOREIGN KEY (tenant_id) REFERENCES tenants(id),
    FOREIGN KEY (distributor_id) REFERENCES distributors(id)
);

CREATE INDEX IF NOT EXISTS idx_dst_tenant_distributor ON distributor_sellthrough_reports(tenant_id, distributor_id);
CREATE INDEX IF NOT EXISTS idx_dst_tenant_period ON distributor_sellthrough_reports(tenant_id, period_year, period_month);

CREATE TABLE IF NOT EXISTS distributor_rebates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER,
    distributor_id INTEGER NOT NULL,
    period_year INTEGER NOT NULL,
    period_month INTEGER NOT NULL,
    base_sales_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
    rebate_rate NUMERIC(8, 4) NOT NULL DEFAULT 0,
    rebate_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
    reduces_revenue BOOLEAN NOT NULL DEFAULT 1,
    status VARCHAR(20) NOT NULL DEFAULT 'ACCRUED',
    remark TEXT,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    FOREIGN KEY (tenant_id) REFERENCES tenants(id),
    FOREIGN KEY (distributor_id) REFERENCES distributors(id)
);

CREATE INDEX IF NOT EXISTS idx_dr_tenant_distributor ON distributor_rebates(tenant_id, distributor_id);
CREATE INDEX IF NOT EXISTS idx_dr_tenant_period ON distributor_rebates(tenant_id, period_year, period_month);

CREATE TABLE IF NOT EXISTS spare_part_sales_orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER,
    order_no VARCHAR(50) NOT NULL,
    customer_name VARCHAR(200) NOT NULL,
    order_date DATE NOT NULL,
    amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
    sale_type VARCHAR(30) NOT NULL DEFAULT 'PAID',
    revenue_category VARCHAR(50),
    expense_category VARCHAR(50),
    outbound_no VARCHAR(50),
    logistics_receipt_no VARCHAR(50),
    customer_confirm_no VARCHAR(50),
    has_logistics_receipt_attachment BOOLEAN NOT NULL DEFAULT 0,
    has_customer_receipt_attachment BOOLEAN NOT NULL DEFAULT 0,
    invoice_no VARCHAR(50),
    revenue_status VARCHAR(30) NOT NULL DEFAULT 'DRAFT',
    block_reason TEXT,
    remark TEXT,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    FOREIGN KEY (tenant_id) REFERENCES tenants(id)
);

CREATE INDEX IF NOT EXISTS idx_spso_tenant_order ON spare_part_sales_orders(tenant_id, order_no);
CREATE INDEX IF NOT EXISTS idx_spso_tenant_status ON spare_part_sales_orders(tenant_id, revenue_status);

CREATE TABLE IF NOT EXISTS trade_business_transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER,
    sales_order_no VARCHAR(50) NOT NULL,
    customer_name VARCHAR(200) NOT NULL,
    sales_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
    purchase_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
    linked_po_ids JSON,
    linked_receipt_nos JSON,
    has_logistics_receipt BOOLEAN NOT NULL DEFAULT 0,
    gross_margin_rate NUMERIC(8, 4),
    bears_inventory_risk BOOLEAN,
    has_pricing_power BOOLEAN,
    bears_primary_obligation BOOLEAN,
    recommended_method VARCHAR(20),
    finance_review_method VARCHAR(20),
    finance_review_conclusion TEXT,
    is_same_control BOOLEAN NOT NULL DEFAULT 0,
    is_circular_trade BOOLEAN NOT NULL DEFAULT 0,
    alert_level VARCHAR(20) NOT NULL DEFAULT 'NONE',
    alert_reasons JSON,
    revenue_status VARCHAR(30) NOT NULL DEFAULT 'DRAFT',
    block_reason TEXT,
    remark TEXT,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    FOREIGN KEY (tenant_id) REFERENCES tenants(id)
);

CREATE INDEX IF NOT EXISTS idx_tbt_tenant_so ON trade_business_transactions(tenant_id, sales_order_no);
CREATE INDEX IF NOT EXISTS idx_tbt_tenant_status ON trade_business_transactions(tenant_id, revenue_status);
