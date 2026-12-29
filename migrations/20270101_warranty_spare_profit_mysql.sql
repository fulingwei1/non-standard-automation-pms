-- 设备质保台账 / 有偿售后备件报价 / 易损件复购提醒（MySQL）

CREATE TABLE IF NOT EXISTS equipment_warranty_ledgers (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NOT NULL,
    project_id INT NOT NULL,
    machine_id INT NOT NULL,
    customer_id INT NULL,
    final_acceptance_date DATE NULL,
    warranty_months INT NOT NULL DEFAULT 12,
    warranty_start DATE NOT NULL,
    warranty_end DATE NOT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'IN_WARRANTY',
    days_to_expiry INT NULL,
    source VARCHAR(50) NULL,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    last_evaluated_at DATETIME NULL,
    remark TEXT NULL,
    created_at DATETIME NULL,
    updated_at DATETIME NULL,
    UNIQUE KEY uq_eq_warranty_tenant_machine (tenant_id, machine_id),
    KEY ix_eq_warranty_tenant_status (tenant_id, status),
    KEY ix_eq_warranty_tenant_end (tenant_id, warranty_end),
    KEY ix_eq_warranty_project (tenant_id, project_id),
    CONSTRAINT fk_eq_warranty_tenant FOREIGN KEY (tenant_id) REFERENCES tenants(id),
    CONSTRAINT fk_eq_warranty_project FOREIGN KEY (project_id) REFERENCES projects(id),
    CONSTRAINT fk_eq_warranty_machine FOREIGN KEY (machine_id) REFERENCES machines(id)
) COMMENT='设备质保台账';

CREATE TABLE IF NOT EXISTS after_sales_paid_quotes (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NOT NULL,
    quote_no VARCHAR(50) NOT NULL,
    project_id INT NOT NULL,
    machine_id INT NULL,
    customer_id INT NULL,
    ticket_id INT NULL,
    field_service_id INT NULL,
    charge_boundary VARCHAR(40) NOT NULL,
    title VARCHAR(200) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'DRAFT',
    payment_status VARCHAR(20) NOT NULL DEFAULT 'UNPAID',
    service_days_amount DECIMAL(14,2) NOT NULL DEFAULT 0,
    travel_amount DECIMAL(14,2) NOT NULL DEFAULT 0,
    spare_parts_sale_amount DECIMAL(14,2) NOT NULL DEFAULT 0,
    spare_parts_cost_amount DECIMAL(14,2) NOT NULL DEFAULT 0,
    total_sale_amount DECIMAL(14,2) NOT NULL DEFAULT 0,
    total_cost_amount DECIMAL(14,2) NOT NULL DEFAULT 0,
    gross_profit DECIMAL(14,2) NOT NULL DEFAULT 0,
    gross_margin_pct DECIMAL(8,4) NOT NULL DEFAULT 0,
    customer_confirmed_at DATETIME NULL,
    fulfilled_at DATETIME NULL,
    paid_at DATETIME NULL,
    paid_amount DECIMAL(14,2) NOT NULL DEFAULT 0,
    created_by INT NULL,
    remark TEXT NULL,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    created_at DATETIME NULL,
    updated_at DATETIME NULL,
    UNIQUE KEY uq_as_paid_quote_no (tenant_id, quote_no),
    KEY ix_as_paid_quote_tenant_status (tenant_id, status),
    KEY ix_as_paid_quote_project (tenant_id, project_id),
    KEY ix_as_paid_quote_customer (tenant_id, customer_id),
    CONSTRAINT fk_as_paid_quote_tenant FOREIGN KEY (tenant_id) REFERENCES tenants(id),
    CONSTRAINT fk_as_paid_quote_project FOREIGN KEY (project_id) REFERENCES projects(id)
) COMMENT='有偿售后备件报价单';

CREATE TABLE IF NOT EXISTS after_sales_paid_quote_lines (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NOT NULL,
    quote_id INT NOT NULL,
    line_type VARCHAR(30) NOT NULL,
    item_code VARCHAR(50) NULL,
    item_name VARCHAR(200) NOT NULL,
    quantity DECIMAL(14,4) NOT NULL DEFAULT 1,
    unit VARCHAR(20) DEFAULT 'EA',
    unit_sale_price DECIMAL(14,2) NOT NULL DEFAULT 0,
    unit_cost DECIMAL(14,2) NOT NULL DEFAULT 0,
    sale_amount DECIMAL(14,2) NOT NULL DEFAULT 0,
    cost_amount DECIMAL(14,2) NOT NULL DEFAULT 0,
    spare_part_id INT NULL,
    remark VARCHAR(500) NULL,
    created_at DATETIME NULL,
    updated_at DATETIME NULL,
    KEY ix_as_paid_quote_line_quote (tenant_id, quote_id),
    CONSTRAINT fk_as_paid_quote_line_tenant FOREIGN KEY (tenant_id) REFERENCES tenants(id),
    CONSTRAINT fk_as_paid_quote_line_quote FOREIGN KEY (quote_id) REFERENCES after_sales_paid_quotes(id)
) COMMENT='有偿售后报价明细';

CREATE TABLE IF NOT EXISTS machine_wear_parts (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NOT NULL,
    project_id INT NOT NULL,
    machine_id INT NOT NULL,
    customer_id INT NULL,
    part_code VARCHAR(50) NOT NULL,
    part_name VARCHAR(200) NOT NULL,
    part_category VARCHAR(50) NULL,
    spec VARCHAR(200) NULL,
    quantity_per_machine INT NOT NULL DEFAULT 1,
    replace_cycle_days INT NOT NULL,
    last_replaced_at DATE NULL,
    next_due_date DATE NOT NULL,
    unit_sale_price DECIMAL(14,2) NOT NULL DEFAULT 0,
    unit_cost DECIMAL(14,2) NOT NULL DEFAULT 0,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    remark TEXT NULL,
    created_at DATETIME NULL,
    updated_at DATETIME NULL,
    UNIQUE KEY uq_machine_wear_part_code (tenant_id, machine_id, part_code),
    KEY ix_machine_wear_due (tenant_id, next_due_date),
    KEY ix_machine_wear_machine (tenant_id, machine_id),
    CONSTRAINT fk_machine_wear_tenant FOREIGN KEY (tenant_id) REFERENCES tenants(id),
    CONSTRAINT fk_machine_wear_project FOREIGN KEY (project_id) REFERENCES projects(id),
    CONSTRAINT fk_machine_wear_machine FOREIGN KEY (machine_id) REFERENCES machines(id)
) COMMENT='设备易损件清单';

CREATE TABLE IF NOT EXISTS wear_part_repurchase_reminders (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NOT NULL,
    wear_part_id INT NOT NULL,
    project_id INT NOT NULL,
    machine_id INT NOT NULL,
    customer_id INT NULL,
    due_date DATE NOT NULL,
    remind_date DATE NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'OPEN',
    assigned_to INT NULL,
    followed_at DATETIME NULL,
    converted_quote_id INT NULL,
    note TEXT NULL,
    created_at DATETIME NULL,
    updated_at DATETIME NULL,
    UNIQUE KEY uq_wear_reminder_part_due (tenant_id, wear_part_id, due_date),
    KEY ix_wear_reminder_status (tenant_id, status),
    KEY ix_wear_reminder_remind (tenant_id, remind_date),
    CONSTRAINT fk_wear_reminder_tenant FOREIGN KEY (tenant_id) REFERENCES tenants(id),
    CONSTRAINT fk_wear_reminder_part FOREIGN KEY (wear_part_id) REFERENCES machine_wear_parts(id)
) COMMENT='易损件复购提醒';

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'warranty_spare:read','查看质保台账与售后备件工作台','WARRANTY_SPARE','VIEW',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='warranty_spare:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'warranty_spare:write','维护设备质保与易损件清单','WARRANTY_SPARE','EDIT',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='warranty_spare:write');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'warranty_spare:quote','有偿售后/备件报价与收款','WARRANTY_SPARE','CREATE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='warranty_spare:quote');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'warranty_spare:dashboard','查看售后盈亏与质保看板','WARRANTY_SPARE','VIEW',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='warranty_spare:dashboard');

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
