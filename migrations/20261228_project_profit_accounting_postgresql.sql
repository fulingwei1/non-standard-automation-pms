-- 项目毛利润/净利润统一财务口径 + 质保预计负债台账（PostgreSQL）

CREATE TABLE IF NOT EXISTS warranty_provision_rate_configs (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	project_type VARCHAR(50),
	provision_rate NUMERIC(8, 4) NOT NULL DEFAULT 2.0,
	is_active BOOLEAN NOT NULL DEFAULT TRUE,
	remark VARCHAR(500),
	created_by INTEGER,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_warranty_provision_rate_tenant_type UNIQUE (tenant_id, project_type),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_warranty_provision_rate_tenant
	ON warranty_provision_rate_configs (tenant_id);

CREATE TABLE IF NOT EXISTS project_post_acceptance_expenses (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	project_id INTEGER NOT NULL,
	expense_type VARCHAR(50) NOT NULL,
	expense_category VARCHAR(50),
	accounting_treatment VARCHAR(40) NOT NULL DEFAULT 'SELLING_EXPENSE',
	amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	tax_amount NUMERIC(12, 2) DEFAULT 0,
	expense_date DATE NOT NULL,
	cutoff_date DATE,
	source_module VARCHAR(50),
	source_type VARCHAR(50),
	source_id INTEGER,
	source_no VARCHAR(100),
	description TEXT,
	provision_offset_amount NUMERIC(14, 2) DEFAULT 0,
	excess_selling_amount NUMERIC(14, 2) DEFAULT 0,
	created_by INTEGER,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(project_id) REFERENCES projects (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_post_acceptance_project
	ON project_post_acceptance_expenses (tenant_id, project_id);
CREATE INDEX IF NOT EXISTS ix_post_acceptance_date
	ON project_post_acceptance_expenses (expense_date);
CREATE INDEX IF NOT EXISTS ix_post_acceptance_source
	ON project_post_acceptance_expenses (source_type, source_id);

CREATE TABLE IF NOT EXISTS warranty_provision_ledgers (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	project_id INTEGER NOT NULL,
	entry_type VARCHAR(20) NOT NULL,
	entry_date DATE NOT NULL,
	amount NUMERIC(14, 2) NOT NULL,
	balance_after NUMERIC(14, 2) NOT NULL DEFAULT 0,
	provision_rate NUMERIC(8, 4),
	revenue_base NUMERIC(14, 2),
	source_type VARCHAR(50),
	source_id INTEGER,
	source_no VARCHAR(100),
	expense_id INTEGER,
	remark TEXT,
	created_by INTEGER,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(project_id) REFERENCES projects (id),
	FOREIGN KEY(expense_id) REFERENCES project_post_acceptance_expenses (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_warranty_provision_project
	ON warranty_provision_ledgers (tenant_id, project_id);
CREATE INDEX IF NOT EXISTS ix_warranty_provision_type
	ON warranty_provision_ledgers (entry_type);
CREATE INDEX IF NOT EXISTS ix_warranty_provision_date
	ON warranty_provision_ledgers (entry_date);

CREATE TABLE IF NOT EXISTS project_period_expense_allocations (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	project_id INTEGER NOT NULL,
	expense_class VARCHAR(30) NOT NULL,
	allocation_method VARCHAR(30) NOT NULL DEFAULT 'MANUAL',
	amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	allocation_period VARCHAR(7),
	description TEXT,
	created_by INTEGER,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(project_id) REFERENCES projects (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_period_alloc_project
	ON project_period_expense_allocations (tenant_id, project_id);
CREATE INDEX IF NOT EXISTS ix_period_alloc_class
	ON project_period_expense_allocations (expense_class);

CREATE TABLE IF NOT EXISTS project_profit_snapshots (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	project_id INTEGER NOT NULL,
	snapshot_date DATE NOT NULL,
	revenue_ex_tax NUMERIC(14, 2) NOT NULL DEFAULT 0,
	revenue_basis VARCHAR(40),
	tax_rate NUMERIC(8, 4),
	cutoff_date DATE,
	cogs_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	gross_profit NUMERIC(14, 2) NOT NULL DEFAULT 0,
	gross_margin_rate NUMERIC(10, 4) NOT NULL DEFAULT 0,
	post_acceptance_expense NUMERIC(14, 2) NOT NULL DEFAULT 0,
	warranty_provision_net NUMERIC(14, 2) NOT NULL DEFAULT 0,
	selling_expense NUMERIC(14, 2) NOT NULL DEFAULT 0,
	allocated_period_expense NUMERIC(14, 2) NOT NULL DEFAULT 0,
	tax_surcharge NUMERIC(14, 2) NOT NULL DEFAULT 0,
	net_profit NUMERIC(14, 2) NOT NULL DEFAULT 0,
	net_margin_rate NUMERIC(10, 4) NOT NULL DEFAULT 0,
	detail_json TEXT,
	created_by INTEGER,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(project_id) REFERENCES projects (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_profit_snapshot_project
	ON project_profit_snapshots (tenant_id, project_id);
CREATE INDEX IF NOT EXISTS ix_profit_snapshot_date
	ON project_profit_snapshots (snapshot_date);
