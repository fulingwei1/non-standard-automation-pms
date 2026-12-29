-- 跨项目借料/调拨与余料退库桥接表（MySQL）

CREATE TABLE IF NOT EXISTS cpt_project_material_holdings (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	project_id INTEGER NOT NULL,
	material_id INTEGER NOT NULL,
	material_code VARCHAR(50) NOT NULL,
	material_name VARCHAR(200) NOT NULL,
	batch_number VARCHAR(100) NOT NULL DEFAULT '',
	location VARCHAR(100) NOT NULL DEFAULT '',
	issued_qty DECIMAL(14, 4) NOT NULL DEFAULT 0,
	reserved_qty DECIMAL(14, 4) NOT NULL DEFAULT 0,
	unit_price DECIMAL(12, 4) NOT NULL DEFAULT 0,
	isolation_flag VARCHAR(20) NOT NULL DEFAULT 'NORMAL',
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_cpt_holding_key UNIQUE (tenant_id, project_id, material_id, batch_number, location),
	CONSTRAINT fk_cpt_holding_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_cpt_holding_project FOREIGN KEY (project_id) REFERENCES projects (id),
	CONSTRAINT fk_cpt_holding_material FOREIGN KEY (material_id) REFERENCES materials (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX idx_cpt_holding_project ON cpt_project_material_holdings (tenant_id, project_id);
CREATE INDEX idx_cpt_holding_material ON cpt_project_material_holdings (tenant_id, material_id);

CREATE TABLE IF NOT EXISTS cpt_transfer_orders (
	id INTEGER NOT NULL AUTO_INCREMENT,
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
	quantity DECIMAL(14, 4) NOT NULL,
	unit_price DECIMAL(12, 4) NOT NULL DEFAULT 0,
	amount DECIMAL(14, 2) NOT NULL DEFAULT 0,
	transfer_reason TEXT NOT NULL,
	require_return TINYINT(1) NOT NULL DEFAULT 0,
	status VARCHAR(20) NOT NULL DEFAULT 'DRAFT',
	impact_level VARCHAR(20) NULL,
	impact_message TEXT NULL,
	approver_id INTEGER NULL,
	approved_at DATETIME NULL,
	approval_note TEXT NULL,
	executed_at DATETIME NULL,
	executed_by INTEGER NULL,
	source_cost_id INTEGER NULL,
	target_cost_id INTEGER NULL,
	out_tx_id INTEGER NULL,
	in_tx_id INTEGER NULL,
	created_by INTEGER NOT NULL,
	remark TEXT NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_cpt_transfer_no UNIQUE (tenant_id, transfer_no),
	CONSTRAINT uq_cpt_transfer_idem UNIQUE (tenant_id, idempotency_key),
	CONSTRAINT fk_cpt_tr_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_cpt_tr_from FOREIGN KEY (from_project_id) REFERENCES projects (id),
	CONSTRAINT fk_cpt_tr_to FOREIGN KEY (to_project_id) REFERENCES projects (id),
	CONSTRAINT fk_cpt_tr_material FOREIGN KEY (material_id) REFERENCES materials (id),
	CONSTRAINT fk_cpt_tr_approver FOREIGN KEY (approver_id) REFERENCES users (id),
	CONSTRAINT fk_cpt_tr_executor FOREIGN KEY (executed_by) REFERENCES users (id),
	CONSTRAINT fk_cpt_tr_src_cost FOREIGN KEY (source_cost_id) REFERENCES project_costs (id),
	CONSTRAINT fk_cpt_tr_tgt_cost FOREIGN KEY (target_cost_id) REFERENCES project_costs (id),
	CONSTRAINT fk_cpt_tr_creator FOREIGN KEY (created_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX idx_cpt_transfer_status ON cpt_transfer_orders (tenant_id, status);
CREATE INDEX idx_cpt_transfer_from ON cpt_transfer_orders (tenant_id, from_project_id);
CREATE INDEX idx_cpt_transfer_to ON cpt_transfer_orders (tenant_id, to_project_id);

CREATE TABLE IF NOT EXISTS cpt_return_orders (
	id INTEGER NOT NULL AUTO_INCREMENT,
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
	quantity DECIMAL(14, 4) NOT NULL,
	unit_price DECIMAL(12, 4) NOT NULL DEFAULT 0,
	amount DECIMAL(14, 2) NOT NULL DEFAULT 0,
	return_type VARCHAR(20) NOT NULL DEFAULT 'GOOD',
	status VARCHAR(20) NOT NULL DEFAULT 'EXECUTED',
	cost_id INTEGER NULL,
	tx_id INTEGER NULL,
	created_by INTEGER NOT NULL,
	remark TEXT NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_cpt_return_no UNIQUE (tenant_id, return_no),
	CONSTRAINT uq_cpt_return_idem UNIQUE (tenant_id, idempotency_key),
	CONSTRAINT fk_cpt_ret_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_cpt_ret_project FOREIGN KEY (project_id) REFERENCES projects (id),
	CONSTRAINT fk_cpt_ret_material FOREIGN KEY (material_id) REFERENCES materials (id),
	CONSTRAINT fk_cpt_ret_cost FOREIGN KEY (cost_id) REFERENCES project_costs (id),
	CONSTRAINT fk_cpt_ret_creator FOREIGN KEY (created_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX idx_cpt_return_project ON cpt_return_orders (tenant_id, project_id);
CREATE INDEX idx_cpt_return_status ON cpt_return_orders (tenant_id, status);

CREATE TABLE IF NOT EXISTS cpt_transfer_audits (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	action VARCHAR(40) NOT NULL,
	ref_type VARCHAR(40) NOT NULL,
	ref_id INTEGER NOT NULL,
	request_id VARCHAR(64) NOT NULL,
	actor_id INTEGER NOT NULL,
	detail TEXT NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_cpt_audit_idem UNIQUE (tenant_id, action, ref_type, ref_id, request_id),
	CONSTRAINT fk_cpt_audit_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_cpt_audit_actor FOREIGN KEY (actor_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX idx_cpt_audit_ref ON cpt_transfer_audits (tenant_id, ref_type, ref_id);
