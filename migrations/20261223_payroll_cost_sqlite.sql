-- 人工核算账期、版本、事件、分录、原单唯一约束。请先备份并在维护窗口执行。

CREATE TABLE IF NOT EXISTS labor_periods (
	id INTEGER NOT NULL,
	tenant_id INTEGER NOT NULL,
	period VARCHAR(7) NOT NULL,
	revision INTEGER NOT NULL DEFAULT 0,
	current_id INTEGER,
	status VARCHAR(24) NOT NULL DEFAULT 'OPEN',
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_labor_month UNIQUE (tenant_id, period),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id)
);

CREATE TABLE IF NOT EXISTS labor_runs (
	id INTEGER NOT NULL,
	tenant_id INTEGER NOT NULL,
	period_id INTEGER NOT NULL,
	version INTEGER NOT NULL,
	status VARCHAR(24) NOT NULL DEFAULT 'DRAFT',
	maker_id INTEGER NOT NULL,
	reviewer_id INTEGER,
	approval_id INTEGER,
	source VARCHAR(24) NOT NULL,
	fingerprint VARCHAR(64) NOT NULL,
	data TEXT NOT NULL,
	closed_at DATETIME,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_labor_version UNIQUE (period_id, version),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(period_id) REFERENCES labor_periods (id),
	FOREIGN KEY(maker_id) REFERENCES users (id),
	FOREIGN KEY(reviewer_id) REFERENCES users (id),
	FOREIGN KEY(approval_id) REFERENCES approval_instances (id)
);

CREATE TABLE IF NOT EXISTS labor_events (
	id INTEGER NOT NULL,
	tenant_id INTEGER NOT NULL,
	period_id INTEGER NOT NULL,
	run_id INTEGER NOT NULL,
	revision INTEGER NOT NULL,
	actor_id INTEGER NOT NULL,
	action VARCHAR(24) NOT NULL,
	request_id VARCHAR(36) NOT NULL,
	digest VARCHAR(64) NOT NULL,
	note VARCHAR(600) NOT NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_labor_event UNIQUE (period_id, revision),
	CONSTRAINT uq_labor_request UNIQUE (tenant_id, request_id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(period_id) REFERENCES labor_periods (id),
	FOREIGN KEY(run_id) REFERENCES labor_runs (id),
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE IF NOT EXISTS labor_postings (
	id INTEGER NOT NULL,
	tenant_id INTEGER NOT NULL,
	run_id INTEGER NOT NULL,
	destination VARCHAR(80) NOT NULL,
	kind VARCHAR(16) NOT NULL,
	amount NUMERIC(14, 2) NOT NULL,
	project_cost_id INTEGER,
	rd_cost_id INTEGER,
	original_id INTEGER,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_labor_posting UNIQUE (run_id, destination, kind),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(run_id) REFERENCES labor_runs (id),
	FOREIGN KEY(project_cost_id) REFERENCES project_costs (id),
	FOREIGN KEY(rd_cost_id) REFERENCES rd_cost (id),
	FOREIGN KEY(original_id) REFERENCES labor_postings (id)
);

CREATE TABLE IF NOT EXISTS cost_origins (
	id INTEGER NOT NULL,
	tenant_id INTEGER NOT NULL,
	origin VARCHAR(96) NOT NULL,
	fingerprint VARCHAR(64) NOT NULL,
	actor_id INTEGER,
	record_id INTEGER,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_cost_origin UNIQUE (tenant_id, origin),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id)
);

CREATE INDEX IF NOT EXISTS ix_cost_origin_record ON cost_origins (tenant_id, record_id);

CREATE TABLE IF NOT EXISTS labor_access (
	id INTEGER NOT NULL,
	tenant_id INTEGER NOT NULL,
	actor_id INTEGER NOT NULL,
	period VARCHAR(7) NOT NULL,
	run_id INTEGER,
	purpose VARCHAR(24) NOT NULL,
	accessed_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(actor_id) REFERENCES users (id),
	FOREIGN KEY(run_id) REFERENCES labor_runs (id)
);

CREATE INDEX IF NOT EXISTS ix_labor_access_month ON labor_access (tenant_id, period, accessed_at);

CREATE TABLE IF NOT EXISTS labor_time_links (
	id INTEGER NOT NULL,
	tenant_id INTEGER NOT NULL,
	timesheet_id INTEGER NOT NULL,
	machine_id INTEGER,
	work_order_id INTEGER,
	start_at VARCHAR(5),
	end_at VARCHAR(5),
	reference VARCHAR(100),
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	UNIQUE (timesheet_id),
	FOREIGN KEY(timesheet_id) REFERENCES timesheet (id) ON DELETE CASCADE,
	FOREIGN KEY(machine_id) REFERENCES machines (id),
	FOREIGN KEY(work_order_id) REFERENCES work_order (id)
);

CREATE INDEX IF NOT EXISTS ix_labor_order ON labor_time_links (tenant_id, work_order_id);

CREATE TABLE IF NOT EXISTS cost_documents (
	id INTEGER NOT NULL,
	tenant_id INTEGER NOT NULL,
	actor_id INTEGER NOT NULL,
	project_id INTEGER,
	kind VARCHAR(28) NOT NULL,
	reference VARCHAR(96) NOT NULL,
	fingerprint VARCHAR(64) NOT NULL,
	data TEXT NOT NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_cost_document UNIQUE (tenant_id, kind, reference),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(actor_id) REFERENCES users (id),
	FOREIGN KEY(project_id) REFERENCES projects (id)
);

CREATE INDEX IF NOT EXISTS ix_cost_document_scope ON cost_documents (tenant_id, kind, project_id);

-- SQLite 的 NUMERIC 列不强制小数位，无需重建原表。由 ORM 按四位 Decimal 读取。
-- 两个只读检查确保部署时列名存在，旧值不做任何改写。
SELECT unit_price FROM presale_solution_cost LIMIT 0;
SELECT cost FROM quote_items LIMIT 0;
