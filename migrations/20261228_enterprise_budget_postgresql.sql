-- 公司级全面预算管理（Enterprise Budgeting）— PostgreSQL

CREATE TABLE IF NOT EXISTS enterprise_budget_plans (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	plan_no VARCHAR(40) NOT NULL,
	fiscal_year INTEGER NOT NULL,
	scope_level VARCHAR(20) NOT NULL,
	department_id INTEGER,
	department_name VARCHAR(100),
	version_label VARCHAR(20) NOT NULL DEFAULT 'V1',
	version_no INTEGER NOT NULL DEFAULT 1,
	status VARCHAR(30) NOT NULL DEFAULT 'DRAFT',
	title VARCHAR(200) NOT NULL,
	remark TEXT,
	created_by INTEGER NOT NULL,
	submitted_by INTEGER,
	submitted_at TIMESTAMP WITHOUT TIME ZONE,
	approved_by INTEGER,
	approved_at TIMESTAMP WITHOUT TIME ZONE,
	approval_note TEXT,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_eb_plan_no UNIQUE (tenant_id, plan_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(department_id) REFERENCES departments (id),
	FOREIGN KEY(created_by) REFERENCES users (id),
	FOREIGN KEY(submitted_by) REFERENCES users (id),
	FOREIGN KEY(approved_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_eb_plan_tenant_year ON enterprise_budget_plans (tenant_id, fiscal_year);
CREATE INDEX IF NOT EXISTS ix_eb_plan_status ON enterprise_budget_plans (tenant_id, status);

CREATE TABLE IF NOT EXISTS enterprise_budget_lines (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	plan_id INTEGER NOT NULL,
	account_pool VARCHAR(30) NOT NULL,
	period_type VARCHAR(10) NOT NULL,
	period_key VARCHAR(20) NOT NULL,
	budget_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	reserved_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	actual_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	remark VARCHAR(500),
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_eb_line_period UNIQUE (plan_id, account_pool, period_type, period_key),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(plan_id) REFERENCES enterprise_budget_plans (id)
);

CREATE INDEX IF NOT EXISTS ix_eb_line_tenant_pool ON enterprise_budget_lines (tenant_id, account_pool);

CREATE TABLE IF NOT EXISTS enterprise_budget_thresholds (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	yellow_pct NUMERIC(5, 2) NOT NULL DEFAULT 80,
	red_pct NUMERIC(5, 2) NOT NULL DEFAULT 100,
	hard_block BOOLEAN NOT NULL DEFAULT TRUE,
	is_active BOOLEAN NOT NULL DEFAULT TRUE,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_eb_threshold_tenant UNIQUE (tenant_id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id)
);

CREATE TABLE IF NOT EXISTS enterprise_budget_reservations (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	line_id INTEGER NOT NULL,
	amount NUMERIC(14, 2) NOT NULL,
	status VARCHAR(20) NOT NULL DEFAULT 'RESERVED',
	ref_type VARCHAR(50) NOT NULL,
	ref_id VARCHAR(64) NOT NULL,
	remark VARCHAR(500),
	created_by INTEGER NOT NULL,
	posted_at TIMESTAMP WITHOUT TIME ZONE,
	released_at TIMESTAMP WITHOUT TIME ZONE,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(line_id) REFERENCES enterprise_budget_lines (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_eb_res_tenant_line ON enterprise_budget_reservations (tenant_id, line_id);
CREATE INDEX IF NOT EXISTS ix_eb_res_ref ON enterprise_budget_reservations (tenant_id, ref_type, ref_id);

CREATE TABLE IF NOT EXISTS enterprise_budget_adjustments (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	adjustment_no VARCHAR(40) NOT NULL,
	adjustment_type VARCHAR(30) NOT NULL,
	fiscal_year INTEGER NOT NULL,
	from_line_id INTEGER,
	to_line_id INTEGER NOT NULL,
	amount NUMERIC(14, 2) NOT NULL,
	status VARCHAR(30) NOT NULL DEFAULT 'DRAFT',
	reason TEXT NOT NULL,
	created_by INTEGER NOT NULL,
	submitted_at TIMESTAMP WITHOUT TIME ZONE,
	approved_by INTEGER,
	approved_at TIMESTAMP WITHOUT TIME ZONE,
	approval_note TEXT,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_eb_adj_no UNIQUE (tenant_id, adjustment_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(from_line_id) REFERENCES enterprise_budget_lines (id),
	FOREIGN KEY(to_line_id) REFERENCES enterprise_budget_lines (id),
	FOREIGN KEY(created_by) REFERENCES users (id),
	FOREIGN KEY(approved_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_eb_adj_status ON enterprise_budget_adjustments (tenant_id, status);

CREATE TABLE IF NOT EXISTS enterprise_budget_audit_logs (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	action VARCHAR(50) NOT NULL,
	entity_type VARCHAR(50) NOT NULL,
	entity_id INTEGER NOT NULL,
	actor_id INTEGER NOT NULL,
	detail TEXT,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_eb_audit_tenant_entity ON enterprise_budget_audit_logs (tenant_id, entity_type, entity_id);
CREATE INDEX IF NOT EXISTS ix_eb_audit_created ON enterprise_budget_audit_logs (tenant_id, created_at);

INSERT INTO api_permissions (tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system, created_at, updated_at)
SELECT NULL, 'enterprise_budget:read', '全面预算查看', 'ENTERPRISE_BUDGET', 'VIEW', 'API', TRUE, TRUE, NOW(), NOW()
WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'enterprise_budget:read');

INSERT INTO api_permissions (tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system, created_at, updated_at)
SELECT NULL, 'enterprise_budget:create', '全面预算编制', 'ENTERPRISE_BUDGET', 'CREATE', 'API', TRUE, TRUE, NOW(), NOW()
WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'enterprise_budget:create');

INSERT INTO api_permissions (tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system, created_at, updated_at)
SELECT NULL, 'enterprise_budget:update', '全面预算更新', 'ENTERPRISE_BUDGET', 'UPDATE', 'API', TRUE, TRUE, NOW(), NOW()
WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'enterprise_budget:update');

INSERT INTO api_permissions (tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system, created_at, updated_at)
SELECT NULL, 'enterprise_budget:approve', '全面预算审批', 'ENTERPRISE_BUDGET', 'APPROVE', 'API', TRUE, TRUE, NOW(), NOW()
WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'enterprise_budget:approve');
