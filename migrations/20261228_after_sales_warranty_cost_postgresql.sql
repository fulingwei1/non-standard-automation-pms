-- 售后质保成本台账 / 备件领用台账（PostgreSQL）
CREATE TABLE IF NOT EXISTS after_sales_spare_issues (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NULL,
    project_id INTEGER NOT NULL,
    spare_part_id INTEGER NOT NULL,
    field_service_id INTEGER NULL,
    ticket_id INTEGER NULL,
    part_no VARCHAR(50) NULL,
    part_name VARCHAR(200) NULL,
    quantity INTEGER NOT NULL DEFAULT 1,
    unit_price NUMERIC(14, 2) DEFAULT 0,
    total_amount NUMERIC(14, 2) DEFAULT 0,
    is_warranty BOOLEAN DEFAULT TRUE,
    cost_bucket VARCHAR(30) DEFAULT 'WARRANTY_PARTS',
    issued_by INTEGER NULL,
    issued_at TIMESTAMP NULL,
    created_at TIMESTAMP NULL,
    updated_at TIMESTAMP NULL
);

CREATE INDEX IF NOT EXISTS idx_assi_project ON after_sales_spare_issues(project_id);
CREATE INDEX IF NOT EXISTS idx_assi_part ON after_sales_spare_issues(spare_part_id);
CREATE INDEX IF NOT EXISTS idx_assi_warranty ON after_sales_spare_issues(is_warranty);

CREATE TABLE IF NOT EXISTS after_sales_cost_entries (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NULL,
    project_id INTEGER NOT NULL,
    field_service_id INTEGER NULL,
    ticket_id INTEGER NULL,
    entry_type VARCHAR(20) NOT NULL DEFAULT 'EXPENSE',
    expense_category VARCHAR(40) NOT NULL DEFAULT 'WARRANTY_EXPENSE',
    cost_type VARCHAR(30) NOT NULL,
    cost_category VARCHAR(50) NOT NULL,
    amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
    is_warranty BOOLEAN DEFAULT TRUE,
    source_type VARCHAR(50) NULL,
    source_id INTEGER NULL,
    source_no VARCHAR(100) NULL,
    cost_date DATE NULL,
    description TEXT NULL,
    created_by INTEGER NULL,
    created_at TIMESTAMP NULL,
    updated_at TIMESTAMP NULL
);

CREATE INDEX IF NOT EXISTS idx_asce_project ON after_sales_cost_entries(project_id);
CREATE INDEX IF NOT EXISTS idx_asce_type ON after_sales_cost_entries(cost_type);
CREATE INDEX IF NOT EXISTS idx_asce_entry_type ON after_sales_cost_entries(entry_type);
CREATE INDEX IF NOT EXISTS idx_asce_expense_category ON after_sales_cost_entries(expense_category);
CREATE INDEX IF NOT EXISTS idx_asce_category ON after_sales_cost_entries(cost_category);
CREATE INDEX IF NOT EXISTS idx_asce_source ON after_sales_cost_entries(source_type, source_id);
