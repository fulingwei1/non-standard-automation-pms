-- 跨项目借料/调拨与余料退库桥接表（PostgreSQL）

CREATE TABLE IF NOT EXISTS cpt_project_material_holdings (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL REFERENCES tenants (id),
	project_id INTEGER NOT NULL REFERENCES projects (id),
	material_id INTEGER NOT NULL REFERENCES materials (id),
	material_code VARCHAR(50) NOT NULL,
	material_name VARCHAR(200) NOT NULL,
	batch_number VARCHAR(100) NOT NULL DEFAULT '',
	location VARCHAR(100) NOT NULL DEFAULT '',
	issued_qty NUMERIC(14, 4) NOT NULL DEFAULT 0,
	reserved_qty NUMERIC(14, 4) NOT NULL DEFAULT 0,
	unit_price NUMERIC(12, 4) NOT NULL DEFAULT 0,
	isolation_flag VARCHAR(20) NOT NULL DEFAULT 'NORMAL',
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	CONSTRAINT uq_cpt_holding_key UNIQUE (tenant_id, project_id, material_id, batch_number, location)
);

CREATE INDEX IF NOT EXISTS idx_cpt_holding_project ON cpt_project_material_holdings (tenant_id, project_id);
CREATE INDEX IF NOT EXISTS idx_cpt_holding_material ON cpt_project_material_holdings (tenant_id, material_id);

CREATE TABLE IF NOT EXISTS cpt_transfer_orders (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL REFERENCES tenants (id),
	transfer_no VARCHAR(50) NOT NULL,
	idempotency_key VARCHAR(64) NOT NULL,
	from_project_id INTEGER NOT NULL REFERENCES projects (id),
	to_project_id INTEGER NOT NULL REFERENCES projects (id),
	material_id INTEGER NOT NULL REFERENCES materials (id),
	material_code VARCHAR(50) NOT NULL,
	material_name VARCHAR(200) NOT NULL,
	batch_number VARCHAR(100) NOT NULL DEFAULT '',
	from_location VARCHAR(100) NOT NULL,
	to_location VARCHAR(100) NOT NULL,
	quantity NUMERIC(14, 4) NOT NULL,
	unit_price NUMERIC(12, 4) NOT NULL DEFAULT 0,
	amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	transfer_reason TEXT NOT NULL,
	require_return BOOLEAN NOT NULL DEFAULT FALSE,
	status VARCHAR(20) NOT NULL DEFAULT 'DRAFT',
	impact_level VARCHAR(20),
	impact_message TEXT,
	approver_id INTEGER REFERENCES users (id),
	approved_at TIMESTAMP WITHOUT TIME ZONE,
	approval_note TEXT,
	executed_at TIMESTAMP WITHOUT TIME ZONE,
	executed_by INTEGER REFERENCES users (id),
	source_cost_id INTEGER REFERENCES project_costs (id),
	target_cost_id INTEGER REFERENCES project_costs (id),
	out_tx_id INTEGER,
	in_tx_id INTEGER,
	created_by INTEGER NOT NULL REFERENCES users (id),
	remark TEXT,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	CONSTRAINT uq_cpt_transfer_no UNIQUE (tenant_id, transfer_no),
	CONSTRAINT uq_cpt_transfer_idem UNIQUE (tenant_id, idempotency_key)
);

CREATE INDEX IF NOT EXISTS idx_cpt_transfer_status ON cpt_transfer_orders (tenant_id, status);
CREATE INDEX IF NOT EXISTS idx_cpt_transfer_from ON cpt_transfer_orders (tenant_id, from_project_id);
CREATE INDEX IF NOT EXISTS idx_cpt_transfer_to ON cpt_transfer_orders (tenant_id, to_project_id);

CREATE TABLE IF NOT EXISTS cpt_return_orders (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL REFERENCES tenants (id),
	return_no VARCHAR(50) NOT NULL,
	idempotency_key VARCHAR(64) NOT NULL,
	project_id INTEGER NOT NULL REFERENCES projects (id),
	material_id INTEGER NOT NULL REFERENCES materials (id),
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
	cost_id INTEGER REFERENCES project_costs (id),
	tx_id INTEGER,
	created_by INTEGER NOT NULL REFERENCES users (id),
	remark TEXT,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	CONSTRAINT uq_cpt_return_no UNIQUE (tenant_id, return_no),
	CONSTRAINT uq_cpt_return_idem UNIQUE (tenant_id, idempotency_key)
);

CREATE INDEX IF NOT EXISTS idx_cpt_return_project ON cpt_return_orders (tenant_id, project_id);
CREATE INDEX IF NOT EXISTS idx_cpt_return_status ON cpt_return_orders (tenant_id, status);

CREATE TABLE IF NOT EXISTS cpt_transfer_audits (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL REFERENCES tenants (id),
	action VARCHAR(40) NOT NULL,
	ref_type VARCHAR(40) NOT NULL,
	ref_id INTEGER NOT NULL,
	request_id VARCHAR(64) NOT NULL,
	actor_id INTEGER NOT NULL REFERENCES users (id),
	detail TEXT,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	CONSTRAINT uq_cpt_audit_idem UNIQUE (tenant_id, action, ref_type, ref_id, request_id)
);

CREATE INDEX IF NOT EXISTS idx_cpt_audit_ref ON cpt_transfer_audits (tenant_id, ref_type, ref_id);
