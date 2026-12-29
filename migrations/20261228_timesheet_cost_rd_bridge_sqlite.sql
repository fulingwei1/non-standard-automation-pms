-- 工时审批 ↔ 项目人工成本 ↔ 研发费用归集联动（SQLite）

CREATE TABLE IF NOT EXISTS labor_burden_rates (
	id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
	tenant_id INTEGER NOT NULL,
	scope_type VARCHAR(20) NOT NULL,
	user_id INTEGER,
	position_id INTEGER,
	job_level_id INTEGER,
	base_hourly_rate NUMERIC(14, 2) NOT NULL,
	burden_factor NUMERIC(8, 4) NOT NULL DEFAULT 1,
	effective_from DATE NOT NULL,
	effective_to DATE,
	is_active BOOLEAN NOT NULL DEFAULT 1,
	remark TEXT,
	created_by INTEGER,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(user_id) REFERENCES users (id),
	FOREIGN KEY(position_id) REFERENCES positions (id),
	FOREIGN KEY(job_level_id) REFERENCES job_levels (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_lbr_tenant_scope ON labor_burden_rates (tenant_id, scope_type);
CREATE INDEX IF NOT EXISTS ix_lbr_tenant_user ON labor_burden_rates (tenant_id, user_id);
CREATE INDEX IF NOT EXISTS ix_lbr_tenant_position ON labor_burden_rates (tenant_id, position_id);
CREATE INDEX IF NOT EXISTS ix_lbr_tenant_level ON labor_burden_rates (tenant_id, job_level_id);
CREATE INDEX IF NOT EXISTS ix_lbr_effective ON labor_burden_rates (tenant_id, effective_from, effective_to);

CREATE TABLE IF NOT EXISTS timesheet_cost_ledger (
	id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
	tenant_id INTEGER NOT NULL,
	timesheet_id INTEGER NOT NULL,
	generation INTEGER NOT NULL DEFAULT 1,
	entry_kind VARCHAR(16) NOT NULL,
	destination VARCHAR(16) NOT NULL,
	project_id INTEGER,
	rd_project_id INTEGER,
	user_id INTEGER NOT NULL,
	work_date DATE NOT NULL,
	hours NUMERIC(5, 2) NOT NULL,
	overtime_type VARCHAR(20) NOT NULL DEFAULT 'NORMAL',
	base_hourly_rate NUMERIC(14, 2) NOT NULL,
	burden_factor NUMERIC(8, 4) NOT NULL,
	amount NUMERIC(14, 2) NOT NULL,
	rate_source VARCHAR(40),
	project_cost_id INTEGER,
	rd_cost_id INTEGER,
	reverses_entry_id INTEGER,
	status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
	fingerprint VARCHAR(64) NOT NULL,
	remark TEXT,
	created_by INTEGER,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	CONSTRAINT uq_tcrb_ledger_idempotent UNIQUE (tenant_id, timesheet_id, entry_kind, generation),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(timesheet_id) REFERENCES timesheet (id),
	FOREIGN KEY(project_id) REFERENCES projects (id),
	FOREIGN KEY(rd_project_id) REFERENCES rd_project (id),
	FOREIGN KEY(user_id) REFERENCES users (id),
	FOREIGN KEY(project_cost_id) REFERENCES project_costs (id),
	FOREIGN KEY(rd_cost_id) REFERENCES rd_cost (id),
	FOREIGN KEY(reverses_entry_id) REFERENCES timesheet_cost_ledger (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_tcl_tenant_date ON timesheet_cost_ledger (tenant_id, work_date);
CREATE INDEX IF NOT EXISTS ix_tcl_tenant_ts ON timesheet_cost_ledger (tenant_id, timesheet_id);
CREATE INDEX IF NOT EXISTS ix_tcl_tenant_user_date ON timesheet_cost_ledger (tenant_id, user_id, work_date);
CREATE INDEX IF NOT EXISTS ix_tcl_tenant_status ON timesheet_cost_ledger (tenant_id, status);
