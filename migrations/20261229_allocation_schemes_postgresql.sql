-- 三费分摊双口径配置、审计与公共费用池（PostgreSQL）

CREATE TABLE IF NOT EXISTS allocation_scheme_settings (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	fiscal_year INTEGER NOT NULL,
	default_scheme VARCHAR(40) NOT NULL DEFAULT 'STANDARD_SCIENTIFIC',
	updated_by INTEGER,
	remark VARCHAR(500),
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_allocation_scheme_tenant_year UNIQUE (tenant_id, fiscal_year),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(updated_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_allocation_scheme_tenant
	ON allocation_scheme_settings (tenant_id);

CREATE TABLE IF NOT EXISTS allocation_scheme_audit_logs (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	fiscal_year INTEGER NOT NULL,
	old_scheme VARCHAR(40),
	new_scheme VARCHAR(40) NOT NULL,
	change_reason TEXT NOT NULL,
	changed_by INTEGER NOT NULL,
	changed_at DATE NOT NULL,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(changed_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_allocation_scheme_audit_tenant
	ON allocation_scheme_audit_logs (tenant_id, fiscal_year);

CREATE TABLE IF NOT EXISTS common_period_expense_pools (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	period VARCHAR(7) NOT NULL,
	expense_class VARCHAR(30) NOT NULL,
	amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	description TEXT,
	created_by INTEGER,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_common_expense_pool UNIQUE (tenant_id, period, expense_class),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_common_expense_pool_tenant
	ON common_period_expense_pools (tenant_id, period);
