-- 研发立项结题、知识产权与加计扣除辅助账（rd_tax_ledger）SQLite

CREATE TABLE IF NOT EXISTS rd_tax_configs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL,
    full_time_ratio_threshold NUMERIC(5, 2) NOT NULL DEFAULT 50,
    other_expense_cap_ratio NUMERIC(5, 2) NOT NULL DEFAULT 10,
    is_active BOOLEAN DEFAULT 1,
    remark VARCHAR(500),
    created_at DATETIME,
    updated_at DATETIME,
    CONSTRAINT uq_rd_tax_config_tenant UNIQUE (tenant_id),
    FOREIGN KEY (tenant_id) REFERENCES tenants (id)
);

CREATE TABLE IF NOT EXISTS rd_tax_projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL,
    initiation_no VARCHAR(50) NOT NULL,
    project_name VARCHAR(200) NOT NULL,
    research_goal TEXT,
    research_content TEXT,
    budget_amount NUMERIC(14, 2) DEFAULT 0,
    planned_start_date DATE NOT NULL,
    planned_end_date DATE NOT NULL,
    actual_start_date DATE,
    actual_end_date DATE,
    project_manager_id INTEGER,
    project_manager_name VARCHAR(50),
    approval_status VARCHAR(20) DEFAULT 'PENDING',
    approval_comment TEXT,
    approved_at DATETIME,
    status VARCHAR(20) DEFAULT 'DRAFT',
    closure_result TEXT,
    closure_failure_reason TEXT,
    closed_at DATETIME,
    is_active BOOLEAN DEFAULT 1,
    created_at DATETIME,
    updated_at DATETIME,
    CONSTRAINT uq_rd_tax_project_no UNIQUE (tenant_id, initiation_no),
    FOREIGN KEY (tenant_id) REFERENCES tenants (id),
    FOREIGN KEY (project_manager_id) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS idx_rd_tax_project_tenant ON rd_tax_projects (tenant_id);
CREATE INDEX IF NOT EXISTS idx_rd_tax_project_status ON rd_tax_projects (tenant_id, status);

CREATE TABLE IF NOT EXISTS rd_tax_milestone_reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL,
    project_id INTEGER NOT NULL,
    review_type VARCHAR(20) NOT NULL,
    review_date DATE NOT NULL,
    conclusion VARCHAR(20) NOT NULL,
    summary TEXT,
    attachment_list JSON,
    reviewer_name VARCHAR(100),
    created_at DATETIME,
    updated_at DATETIME,
    FOREIGN KEY (tenant_id) REFERENCES tenants (id),
    FOREIGN KEY (project_id) REFERENCES rd_tax_projects (id)
);

CREATE INDEX IF NOT EXISTS idx_rd_tax_milestone_project ON rd_tax_milestone_reviews (tenant_id, project_id);

CREATE TABLE IF NOT EXISTS rd_tax_personnel_hours (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    employee_name VARCHAR(50) NOT NULL,
    year INTEGER NOT NULL,
    month INTEGER NOT NULL DEFAULT 0,
    rd_hours NUMERIC(10, 2) NOT NULL DEFAULT 0,
    total_hours NUMERIC(10, 2) NOT NULL DEFAULT 0,
    rd_ratio NUMERIC(5, 2) NOT NULL DEFAULT 0,
    is_full_time BOOLEAN DEFAULT 0,
    mix_warning BOOLEAN DEFAULT 0,
    warning_reason VARCHAR(500),
    created_at DATETIME,
    updated_at DATETIME,
    CONSTRAINT uq_rd_tax_personnel_period UNIQUE (tenant_id, user_id, year, month),
    FOREIGN KEY (tenant_id) REFERENCES tenants (id),
    FOREIGN KEY (user_id) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS idx_rd_tax_personnel_tenant_year ON rd_tax_personnel_hours (tenant_id, year);
CREATE INDEX IF NOT EXISTS idx_rd_tax_personnel_full_time ON rd_tax_personnel_hours (tenant_id, is_full_time);

CREATE TABLE IF NOT EXISTS rd_tax_ip_assets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL,
    ip_type VARCHAR(20) NOT NULL,
    title VARCHAR(200) NOT NULL,
    application_no VARCHAR(100),
    grant_no VARCHAR(100),
    application_date DATE,
    grant_date DATE,
    inventors VARCHAR(500),
    legal_status VARCHAR(30) DEFAULT 'PENDING',
    project_id INTEGER,
    linked_product VARCHAR(200),
    linked_contract_no VARCHAR(100),
    core_tech_revenue NUMERIC(14, 2) DEFAULT 0,
    is_core_technology BOOLEAN DEFAULT 0,
    remark TEXT,
    is_active BOOLEAN DEFAULT 1,
    created_at DATETIME,
    updated_at DATETIME,
    FOREIGN KEY (tenant_id) REFERENCES tenants (id),
    FOREIGN KEY (project_id) REFERENCES rd_tax_projects (id)
);

CREATE INDEX IF NOT EXISTS idx_rd_tax_ip_tenant ON rd_tax_ip_assets (tenant_id);
CREATE INDEX IF NOT EXISTS idx_rd_tax_ip_type ON rd_tax_ip_assets (tenant_id, ip_type);
CREATE INDEX IF NOT EXISTS idx_rd_tax_ip_project ON rd_tax_ip_assets (tenant_id, project_id);

CREATE TABLE IF NOT EXISTS rd_tax_expense_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL,
    project_id INTEGER NOT NULL,
    fiscal_year INTEGER NOT NULL,
    expense_date DATE NOT NULL,
    category VARCHAR(30) NOT NULL,
    amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
    deductible_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
    description VARCHAR(500),
    voucher_no VARCHAR(100),
    is_active BOOLEAN DEFAULT 1,
    created_at DATETIME,
    updated_at DATETIME,
    FOREIGN KEY (tenant_id) REFERENCES tenants (id),
    FOREIGN KEY (project_id) REFERENCES rd_tax_projects (id)
);

CREATE INDEX IF NOT EXISTS idx_rd_tax_expense_project ON rd_tax_expense_entries (tenant_id, project_id);
CREATE INDEX IF NOT EXISTS idx_rd_tax_expense_year ON rd_tax_expense_entries (tenant_id, fiscal_year);
CREATE INDEX IF NOT EXISTS idx_rd_tax_expense_category ON rd_tax_expense_entries (tenant_id, category);

-- 权限种子（幂等）
INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'rd_tax_ledger:read','查看研发税务辅助账','RD_TAX_LEDGER','VIEW','API',1,1,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='rd_tax_ledger:read');
INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'rd_tax_ledger:write','编辑研发税务辅助账','RD_TAX_LEDGER','EDIT','API',1,1,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='rd_tax_ledger:write');
INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'rd_tax_ledger:export','导出研发税务辅助账','RD_TAX_LEDGER','EXPORT','API',1,1,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='rd_tax_ledger:export');
INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'rd_tax_ledger:approve','审批研发立项','RD_TAX_LEDGER','APPROVE','API',1,1,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='rd_tax_ledger:approve');
INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE r.role_code IN ('admin','gm') AND p.perm_code LIKE 'rd_tax_ledger:%'
AND NOT EXISTS(SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id);
