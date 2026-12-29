-- 工时审批 ↔ 项目人工成本 ↔ 研发费用归集联动（PostgreSQL）

CREATE TABLE IF NOT EXISTS labor_burden_rates (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL REFERENCES tenants (id),
	scope_type VARCHAR(20) NOT NULL,
	user_id INTEGER REFERENCES users (id),
	position_id INTEGER REFERENCES positions (id),
	job_level_id INTEGER REFERENCES job_levels (id),
	base_hourly_rate NUMERIC(14, 2) NOT NULL,
	burden_factor NUMERIC(8, 4) NOT NULL DEFAULT 1,
	effective_from DATE NOT NULL,
	effective_to DATE,
	is_active BOOLEAN NOT NULL DEFAULT TRUE,
	remark TEXT,
	created_by INTEGER REFERENCES users (id),
	created_at TIMESTAMP NOT NULL DEFAULT NOW(),
	updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_lbr_tenant_scope ON labor_burden_rates (tenant_id, scope_type);
CREATE INDEX IF NOT EXISTS ix_lbr_tenant_user ON labor_burden_rates (tenant_id, user_id);
CREATE INDEX IF NOT EXISTS ix_lbr_tenant_position ON labor_burden_rates (tenant_id, position_id);
CREATE INDEX IF NOT EXISTS ix_lbr_tenant_level ON labor_burden_rates (tenant_id, job_level_id);
CREATE INDEX IF NOT EXISTS ix_lbr_effective ON labor_burden_rates (tenant_id, effective_from, effective_to);

CREATE TABLE IF NOT EXISTS timesheet_cost_ledger (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL REFERENCES tenants (id),
	timesheet_id INTEGER NOT NULL REFERENCES timesheet (id),
	generation INTEGER NOT NULL DEFAULT 1,
	entry_kind VARCHAR(16) NOT NULL,
	destination VARCHAR(16) NOT NULL,
	project_id INTEGER REFERENCES projects (id),
	rd_project_id INTEGER REFERENCES rd_project (id),
	user_id INTEGER NOT NULL REFERENCES users (id),
	work_date DATE NOT NULL,
	hours NUMERIC(5, 2) NOT NULL,
	overtime_type VARCHAR(20) NOT NULL DEFAULT 'NORMAL',
	base_hourly_rate NUMERIC(14, 2) NOT NULL,
	burden_factor NUMERIC(8, 4) NOT NULL,
	amount NUMERIC(14, 2) NOT NULL,
	rate_source VARCHAR(40),
	project_cost_id INTEGER REFERENCES project_costs (id),
	rd_cost_id INTEGER REFERENCES rd_cost (id),
	reverses_entry_id INTEGER REFERENCES timesheet_cost_ledger (id),
	status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
	fingerprint VARCHAR(64) NOT NULL,
	remark TEXT,
	created_by INTEGER REFERENCES users (id),
	created_at TIMESTAMP NOT NULL DEFAULT NOW(),
	updated_at TIMESTAMP NOT NULL DEFAULT NOW(),
	CONSTRAINT uq_tcrb_ledger_idempotent UNIQUE (tenant_id, timesheet_id, entry_kind, generation)
);

CREATE INDEX IF NOT EXISTS ix_tcl_tenant_date ON timesheet_cost_ledger (tenant_id, work_date);
CREATE INDEX IF NOT EXISTS ix_tcl_tenant_ts ON timesheet_cost_ledger (tenant_id, timesheet_id);
CREATE INDEX IF NOT EXISTS ix_tcl_tenant_user_date ON timesheet_cost_ledger (tenant_id, user_id, work_date);
CREATE INDEX IF NOT EXISTS ix_tcl_tenant_status ON timesheet_cost_ledger (tenant_id, status);
