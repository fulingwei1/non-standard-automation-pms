-- IPO 存货账实核查（PostgreSQL）
-- 2027-01-04

CREATE TABLE IF NOT EXISTS ipo_inventory_tenant_configs (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL,
	overdue_days_threshold INTEGER NOT NULL DEFAULT 180,
	over_bom_pct_threshold NUMERIC(8, 4) NOT NULL DEFAULT 0.15,
	stale_days_180 INTEGER NOT NULL DEFAULT 180,
	stale_days_365 INTEGER NOT NULL DEFAULT 365,
	is_active BOOLEAN NOT NULL DEFAULT TRUE,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	CONSTRAINT uq_ipo_inv_cfg_tenant UNIQUE (tenant_id),
	CONSTRAINT fk_ipo_inv_cfg_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id)
);

CREATE TABLE IF NOT EXISTS ipo_inventory_audit_snapshots (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL,
	snapshot_no VARCHAR(40) NOT NULL,
	as_of_date DATE NOT NULL,
	status VARCHAR(24) NOT NULL DEFAULT 'READY',
	shipped_balance NUMERIC(14, 2) NOT NULL DEFAULT 0,
	overdue_count INTEGER NOT NULL DEFAULT 0,
	stale_ratio NUMERIC(8, 4) NOT NULL DEFAULT 0,
	variance_count INTEGER NOT NULL DEFAULT 0,
	consumption_alert_count INTEGER NOT NULL DEFAULT 0,
	finding_count INTEGER NOT NULL DEFAULT 0,
	notes TEXT,
	created_by INTEGER,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	CONSTRAINT uq_ipo_inv_snap_no UNIQUE (tenant_id, snapshot_no),
	CONSTRAINT fk_ipo_inv_snap_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_ipo_inv_snap_creator FOREIGN KEY (created_by) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS ix_ipo_inv_snap_as_of ON ipo_inventory_audit_snapshots (tenant_id, as_of_date);
CREATE INDEX IF NOT EXISTS ix_ipo_inv_snap_status ON ipo_inventory_audit_snapshots (tenant_id, status);

CREATE TABLE IF NOT EXISTS ipo_inventory_audit_findings (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL,
	snapshot_id INTEGER NOT NULL,
	category VARCHAR(40) NOT NULL,
	aging_bucket VARCHAR(16),
	project_id INTEGER,
	customer_id INTEGER,
	material_id INTEGER,
	ref_type VARCHAR(40),
	ref_id INTEGER,
	ref_no VARCHAR(80),
	title VARCHAR(300) NOT NULL,
	project_code VARCHAR(40),
	customer_name VARCHAR(200),
	material_code VARCHAR(50),
	material_name VARCHAR(200),
	qty NUMERIC(14, 4),
	amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	aging_days INTEGER,
	is_red_flag BOOLEAN NOT NULL DEFAULT FALSE,
	impairment_hint NUMERIC(14, 2),
	detail TEXT,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	CONSTRAINT fk_ipo_inv_find_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_ipo_inv_find_snap FOREIGN KEY (snapshot_id) REFERENCES ipo_inventory_audit_snapshots (id),
	CONSTRAINT fk_ipo_inv_find_project FOREIGN KEY (project_id) REFERENCES projects (id),
	CONSTRAINT fk_ipo_inv_find_customer FOREIGN KEY (customer_id) REFERENCES customers (id),
	CONSTRAINT fk_ipo_inv_find_material FOREIGN KEY (material_id) REFERENCES materials (id)
);
CREATE INDEX IF NOT EXISTS ix_ipo_inv_find_snap ON ipo_inventory_audit_findings (tenant_id, snapshot_id);
CREATE INDEX IF NOT EXISTS ix_ipo_inv_find_cat ON ipo_inventory_audit_findings (tenant_id, category);
CREATE INDEX IF NOT EXISTS ix_ipo_inv_find_red ON ipo_inventory_audit_findings (tenant_id, is_red_flag);

CREATE TABLE IF NOT EXISTS ipo_stocktake_variances (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL,
	variance_no VARCHAR(40) NOT NULL,
	snapshot_id INTEGER,
	material_id INTEGER,
	material_code VARCHAR(50) NOT NULL,
	material_name VARCHAR(200) NOT NULL,
	location VARCHAR(100),
	book_qty NUMERIC(14, 4) NOT NULL DEFAULT 0,
	count_qty NUMERIC(14, 4) NOT NULL DEFAULT 0,
	diff_qty NUMERIC(14, 4) NOT NULL DEFAULT 0,
	unit_price NUMERIC(12, 4) NOT NULL DEFAULT 0,
	diff_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	reason TEXT,
	status VARCHAR(24) NOT NULL DEFAULT 'OPEN',
	count_date DATE,
	closed_at TIMESTAMP WITHOUT TIME ZONE,
	created_by INTEGER,
	notes TEXT,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	CONSTRAINT uq_ipo_stk_var_no UNIQUE (tenant_id, variance_no),
	CONSTRAINT fk_ipo_stk_var_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_ipo_stk_var_snap FOREIGN KEY (snapshot_id) REFERENCES ipo_inventory_audit_snapshots (id),
	CONSTRAINT fk_ipo_stk_var_material FOREIGN KEY (material_id) REFERENCES materials (id),
	CONSTRAINT fk_ipo_stk_var_creator FOREIGN KEY (created_by) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS ix_ipo_stk_var_status ON ipo_stocktake_variances (tenant_id, status);
CREATE INDEX IF NOT EXISTS ix_ipo_stk_var_material ON ipo_stocktake_variances (tenant_id, material_id);

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'finance:inventory_compliance:read','查看IPO存货账实核查','FINANCE','VIEW','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='finance:inventory_compliance:read');
INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'finance:inventory_compliance:write','维护IPO存货账实核查','FINANCE','UPDATE','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='finance:inventory_compliance:write');

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE lower(r.role_code) IN ('admin','gm','finance','finance_manager','fi','cfo','accounting')
  AND p.perm_code IN (
    'finance:inventory_compliance:read','finance:inventory_compliance:write'
  )
  AND NOT EXISTS(
    SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id
  );
