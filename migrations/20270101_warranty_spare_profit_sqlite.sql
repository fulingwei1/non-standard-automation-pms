-- 设备质保台账 / 有偿售后备件报价 / 易损件复购提醒（SQLite）
-- 对齐 ORM：warranty_spare_profit.py；权限：warranty_spare:*

CREATE TABLE IF NOT EXISTS equipment_warranty_ledgers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL REFERENCES tenants(id),
    project_id INTEGER NOT NULL REFERENCES projects(id),
    machine_id INTEGER NOT NULL REFERENCES machines(id),
    customer_id INTEGER REFERENCES customers(id),
    final_acceptance_date DATE,
    warranty_months INTEGER NOT NULL DEFAULT 12,
    warranty_start DATE NOT NULL,
    warranty_end DATE NOT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'IN_WARRANTY',
    days_to_expiry INTEGER,
    source VARCHAR(50),
    is_active BOOLEAN NOT NULL DEFAULT 1,
    last_evaluated_at DATETIME,
    remark TEXT,
    created_at DATETIME,
    updated_at DATETIME,
    CONSTRAINT uq_eq_warranty_tenant_machine UNIQUE (tenant_id, machine_id)
);
CREATE INDEX IF NOT EXISTS ix_eq_warranty_tenant_status ON equipment_warranty_ledgers (tenant_id, status);
CREATE INDEX IF NOT EXISTS ix_eq_warranty_tenant_end ON equipment_warranty_ledgers (tenant_id, warranty_end);
CREATE INDEX IF NOT EXISTS ix_eq_warranty_project ON equipment_warranty_ledgers (tenant_id, project_id);

CREATE TABLE IF NOT EXISTS after_sales_paid_quotes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL REFERENCES tenants(id),
    quote_no VARCHAR(50) NOT NULL,
    project_id INTEGER NOT NULL REFERENCES projects(id),
    machine_id INTEGER REFERENCES machines(id),
    customer_id INTEGER REFERENCES customers(id),
    ticket_id INTEGER REFERENCES service_tickets(id),
    field_service_id INTEGER REFERENCES after_sales_field_services(id),
    charge_boundary VARCHAR(40) NOT NULL,
    title VARCHAR(200) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'DRAFT',
    payment_status VARCHAR(20) NOT NULL DEFAULT 'UNPAID',
    service_days_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
    travel_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
    spare_parts_sale_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
    spare_parts_cost_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
    total_sale_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
    total_cost_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
    gross_profit NUMERIC(14, 2) NOT NULL DEFAULT 0,
    gross_margin_pct NUMERIC(8, 4) NOT NULL DEFAULT 0,
    customer_confirmed_at DATETIME,
    fulfilled_at DATETIME,
    paid_at DATETIME,
    paid_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
    created_by INTEGER REFERENCES users(id),
    remark TEXT,
    is_active BOOLEAN NOT NULL DEFAULT 1,
    created_at DATETIME,
    updated_at DATETIME,
    CONSTRAINT uq_as_paid_quote_no UNIQUE (tenant_id, quote_no)
);
CREATE INDEX IF NOT EXISTS ix_as_paid_quote_tenant_status ON after_sales_paid_quotes (tenant_id, status);
CREATE INDEX IF NOT EXISTS ix_as_paid_quote_project ON after_sales_paid_quotes (tenant_id, project_id);
CREATE INDEX IF NOT EXISTS ix_as_paid_quote_customer ON after_sales_paid_quotes (tenant_id, customer_id);

CREATE TABLE IF NOT EXISTS after_sales_paid_quote_lines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL REFERENCES tenants(id),
    quote_id INTEGER NOT NULL REFERENCES after_sales_paid_quotes(id),
    line_type VARCHAR(30) NOT NULL,
    item_code VARCHAR(50),
    item_name VARCHAR(200) NOT NULL,
    quantity NUMERIC(14, 4) NOT NULL DEFAULT 1,
    unit VARCHAR(20) DEFAULT 'EA',
    unit_sale_price NUMERIC(14, 2) NOT NULL DEFAULT 0,
    unit_cost NUMERIC(14, 2) NOT NULL DEFAULT 0,
    sale_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
    cost_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
    spare_part_id INTEGER REFERENCES after_sales_spare_parts(id),
    remark VARCHAR(500),
    created_at DATETIME,
    updated_at DATETIME
);
CREATE INDEX IF NOT EXISTS ix_as_paid_quote_line_quote ON after_sales_paid_quote_lines (tenant_id, quote_id);

CREATE TABLE IF NOT EXISTS machine_wear_parts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL REFERENCES tenants(id),
    project_id INTEGER NOT NULL REFERENCES projects(id),
    machine_id INTEGER NOT NULL REFERENCES machines(id),
    customer_id INTEGER REFERENCES customers(id),
    part_code VARCHAR(50) NOT NULL,
    part_name VARCHAR(200) NOT NULL,
    part_category VARCHAR(50),
    spec VARCHAR(200),
    quantity_per_machine INTEGER NOT NULL DEFAULT 1,
    replace_cycle_days INTEGER NOT NULL,
    last_replaced_at DATE,
    next_due_date DATE NOT NULL,
    unit_sale_price NUMERIC(14, 2) NOT NULL DEFAULT 0,
    unit_cost NUMERIC(14, 2) NOT NULL DEFAULT 0,
    is_active BOOLEAN NOT NULL DEFAULT 1,
    remark TEXT,
    created_at DATETIME,
    updated_at DATETIME,
    CONSTRAINT uq_machine_wear_part_code UNIQUE (tenant_id, machine_id, part_code)
);
CREATE INDEX IF NOT EXISTS ix_machine_wear_due ON machine_wear_parts (tenant_id, next_due_date);
CREATE INDEX IF NOT EXISTS ix_machine_wear_machine ON machine_wear_parts (tenant_id, machine_id);

CREATE TABLE IF NOT EXISTS wear_part_repurchase_reminders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL REFERENCES tenants(id),
    wear_part_id INTEGER NOT NULL REFERENCES machine_wear_parts(id),
    project_id INTEGER NOT NULL REFERENCES projects(id),
    machine_id INTEGER NOT NULL REFERENCES machines(id),
    customer_id INTEGER REFERENCES customers(id),
    due_date DATE NOT NULL,
    remind_date DATE NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'OPEN',
    assigned_to INTEGER REFERENCES users(id),
    followed_at DATETIME,
    converted_quote_id INTEGER REFERENCES after_sales_paid_quotes(id),
    note TEXT,
    created_at DATETIME,
    updated_at DATETIME,
    CONSTRAINT uq_wear_reminder_part_due UNIQUE (tenant_id, wear_part_id, due_date)
);
CREATE INDEX IF NOT EXISTS ix_wear_reminder_status ON wear_part_repurchase_reminders (tenant_id, status);
CREATE INDEX IF NOT EXISTS ix_wear_reminder_remind ON wear_part_repurchase_reminders (tenant_id, remind_date);

-- RBAC
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'warranty_spare:read','查看质保台账与售后备件工作台','WARRANTY_SPARE','VIEW',1,0,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='warranty_spare:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'warranty_spare:write','维护设备质保与易损件清单','WARRANTY_SPARE','EDIT',1,0,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='warranty_spare:write');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'warranty_spare:quote','有偿售后/备件报价与收款','WARRANTY_SPARE','CREATE',1,0,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='warranty_spare:quote');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'warranty_spare:dashboard','查看售后盈亏与质保看板','WARRANTY_SPARE','VIEW',1,0,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='warranty_spare:dashboard');

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE r.role_code IN ('admin','gm','service_mgr','ADMIN','GM','CUSTOMER_SERVICE_MGR','customer_service_mgr')
  AND p.perm_code IN ('warranty_spare:read','warranty_spare:write','warranty_spare:quote','warranty_spare:dashboard')
  AND NOT EXISTS(SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id);

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE r.role_code IN ('service','customer_service','CUSTOMER_SERVICE','SALES','sales')
  AND p.perm_code IN ('warranty_spare:read','warranty_spare:dashboard')
  AND NOT EXISTS(SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id);

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE r.role_code IN ('finance_mgr','FINANCE','finance','CFO')
  AND p.perm_code IN ('warranty_spare:read','warranty_spare:dashboard')
  AND NOT EXISTS(SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id);
