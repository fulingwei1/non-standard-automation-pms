-- 跨项目借料/调拨与余料退库桥接表（SQLite）

CREATE TABLE IF NOT EXISTS cpt_project_material_holdings (
	id INTEGER NOT NULL PRIMARY KEY,
	tenant_id INTEGER NOT NULL,
	project_id INTEGER NOT NULL,
	material_id INTEGER NOT NULL,
	material_code VARCHAR(50) NOT NULL,
	material_name VARCHAR(200) NOT NULL,
	batch_number VARCHAR(100) NOT NULL DEFAULT '',
	location VARCHAR(100) NOT NULL DEFAULT '',
	issued_qty NUMERIC(14, 4) NOT NULL DEFAULT 0,
	reserved_qty NUMERIC(14, 4) NOT NULL DEFAULT 0,
	unit_price NUMERIC(12, 4) NOT NULL DEFAULT 0,
	isolation_flag VARCHAR(20) NOT NULL DEFAULT 'NORMAL',
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	CONSTRAINT uq_cpt_holding_key UNIQUE (tenant_id, project_id, material_id, batch_number, location),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(project_id) REFERENCES projects (id),
	FOREIGN KEY(material_id) REFERENCES materials (id)
);

CREATE INDEX IF NOT EXISTS idx_cpt_holding_project ON cpt_project_material_holdings (tenant_id, project_id);
CREATE INDEX IF NOT EXISTS idx_cpt_holding_material ON cpt_project_material_holdings (tenant_id, material_id);

CREATE TABLE IF NOT EXISTS cpt_transfer_orders (
	id INTEGER NOT NULL PRIMARY KEY,
	tenant_id INTEGER NOT NULL,
	transfer_no VARCHAR(50) NOT NULL,
	idempotency_key VARCHAR(64) NOT NULL,
	from_project_id INTEGER NOT NULL,
	to_project_id INTEGER NOT NULL,
	material_id INTEGER NOT NULL,
	material_code VARCHAR(50) NOT NULL,
	material_name VARCHAR(200) NOT NULL,
	batch_number VARCHAR(100) NOT NULL DEFAULT '',
	from_location VARCHAR(100) NOT NULL,
	to_location VARCHAR(100) NOT NULL,
	quantity NUMERIC(14, 4) NOT NULL,
	unit_price NUMERIC(12, 4) NOT NULL DEFAULT 0,
	amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	transfer_reason TEXT NOT NULL,
	require_return BOOLEAN NOT NULL DEFAULT 0,
	status VARCHAR(20) NOT NULL DEFAULT 'DRAFT',
	impact_level VARCHAR(20),
	impact_message TEXT,
	approver_id INTEGER,
	approved_at DATETIME,
	approval_note TEXT,
	executed_at DATETIME,
	executed_by INTEGER,
	source_cost_id INTEGER,
	target_cost_id INTEGER,
	out_tx_id INTEGER,
	in_tx_id INTEGER,
	created_by INTEGER NOT NULL,
	remark TEXT,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	CONSTRAINT uq_cpt_transfer_no UNIQUE (tenant_id, transfer_no),
	CONSTRAINT uq_cpt_transfer_idem UNIQUE (tenant_id, idempotency_key),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(from_project_id) REFERENCES projects (id),
	FOREIGN KEY(to_project_id) REFERENCES projects (id),
	FOREIGN KEY(material_id) REFERENCES materials (id),
	FOREIGN KEY(approver_id) REFERENCES users (id),
	FOREIGN KEY(executed_by) REFERENCES users (id),
	FOREIGN KEY(source_cost_id) REFERENCES project_costs (id),
	FOREIGN KEY(target_cost_id) REFERENCES project_costs (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS idx_cpt_transfer_status ON cpt_transfer_orders (tenant_id, status);
CREATE INDEX IF NOT EXISTS idx_cpt_transfer_from ON cpt_transfer_orders (tenant_id, from_project_id);
CREATE INDEX IF NOT EXISTS idx_cpt_transfer_to ON cpt_transfer_orders (tenant_id, to_project_id);

CREATE TABLE IF NOT EXISTS cpt_return_orders (
	id INTEGER NOT NULL PRIMARY KEY,
	tenant_id INTEGER NOT NULL,
	return_no VARCHAR(50) NOT NULL,
	idempotency_key VARCHAR(64) NOT NULL,
	project_id INTEGER NOT NULL,
	material_id INTEGER NOT NULL,
	material_code VARCHAR(50) NOT NULL,
	material_name VARCHAR(200) NOT NULL,
	batch_number VARCHAR(100) NOT NULL DEFAULT '',
	from_location VARCHAR(100) NOT NULL,
	to_location VARCHAR(100) NOT NULL,
	quantity NUMERIC(14, 4) NOT NULL,
	unit_price NUMERIC(12, 4) NOT NULL DEFAULT 0,
	amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	return_type VARCHAR(20) NOT NULL DEFAULT 'GOOD',
	status VARCHAR(20) NOT NULL DEFAULT 'EXECUTED',
	cost_id INTEGER,
	tx_id INTEGER,
	created_by INTEGER NOT NULL,
	remark TEXT,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	CONSTRAINT uq_cpt_return_no UNIQUE (tenant_id, return_no),
	CONSTRAINT uq_cpt_return_idem UNIQUE (tenant_id, idempotency_key),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(project_id) REFERENCES projects (id),
	FOREIGN KEY(material_id) REFERENCES materials (id),
	FOREIGN KEY(cost_id) REFERENCES project_costs (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS idx_cpt_return_project ON cpt_return_orders (tenant_id, project_id);
CREATE INDEX IF NOT EXISTS idx_cpt_return_status ON cpt_return_orders (tenant_id, status);

CREATE TABLE IF NOT EXISTS cpt_transfer_audits (
	id INTEGER NOT NULL PRIMARY KEY,
	tenant_id INTEGER NOT NULL,
	action VARCHAR(40) NOT NULL,
	ref_type VARCHAR(40) NOT NULL,
	ref_id INTEGER NOT NULL,
	request_id VARCHAR(64) NOT NULL,
	actor_id INTEGER NOT NULL,
	detail TEXT,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	CONSTRAINT uq_cpt_audit_idem UNIQUE (tenant_id, action, ref_type, ref_id, request_id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS idx_cpt_audit_ref ON cpt_transfer_audits (tenant_id, ref_type, ref_id);
