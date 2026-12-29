-- 呆滞料优先领用预留台账与跳过复用留痕。依赖 inventory_aging_impairment 基表。

CREATE TABLE IF NOT EXISTS inv_stale_reuse_reservation (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	reuse_no VARCHAR(40) NOT NULL COMMENT '复用单号',
	material_id INTEGER NOT NULL,
	material_code VARCHAR(50) NOT NULL,
	material_name VARCHAR(200) NOT NULL DEFAULT '',
	stock_id INTEGER,
	location VARCHAR(100) NOT NULL DEFAULT '',
	batch_number VARCHAR(100) NOT NULL DEFAULT '',
	quantity NUMERIC(14, 4) NOT NULL,
	unit_cost NUMERIC(12, 4) NOT NULL DEFAULT 0,
	saved_amount NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '预估节支',
	aging_days INTEGER NOT NULL DEFAULT 0,
	aging_bucket VARCHAR(16) NOT NULL DEFAULT '',
	match_type VARCHAR(16) NOT NULL DEFAULT 'EXACT' COMMENT 'EXACT/SPEC_ALT',
	suggested_action VARCHAR(24) NOT NULL DEFAULT 'PREFER_ISSUE',
	source_type VARCHAR(32) NOT NULL COMMENT 'bom/purchase_request/purchase_order',
	source_id INTEGER,
	source_ref VARCHAR(80) NOT NULL DEFAULT '',
	project_id INTEGER,
	inventory_reservation_id INTEGER,
	status VARCHAR(24) NOT NULL DEFAULT 'ACTIVE',
	actor_id INTEGER NOT NULL,
	request_id VARCHAR(36) NOT NULL,
	note VARCHAR(600) NOT NULL DEFAULT '',
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_inv_stale_reuse_req UNIQUE (tenant_id, request_id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(stock_id) REFERENCES material_stock (id),
	FOREIGN KEY(project_id) REFERENCES projects (id),
	FOREIGN KEY(inventory_reservation_id) REFERENCES material_reservation (id),
	FOREIGN KEY(actor_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_inv_stale_reuse_tenant ON inv_stale_reuse_reservation (tenant_id, status);
CREATE INDEX ix_inv_stale_reuse_source ON inv_stale_reuse_reservation (tenant_id, source_type, source_id);

CREATE TABLE IF NOT EXISTS inv_stale_skip_justification (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	material_id INTEGER,
	material_code VARCHAR(50) NOT NULL,
	material_name VARCHAR(200) NOT NULL DEFAULT '',
	candidate_stock_id INTEGER,
	candidate_qty NUMERIC(14, 4) NOT NULL DEFAULT 0,
	candidate_saved_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	reason_code VARCHAR(32) NOT NULL COMMENT 'SPEC_MISMATCH/WARRANTY/CUSTOMER_BRAND/QUALITY_RISK/OTHER',
	reason_note VARCHAR(600) NOT NULL,
	source_type VARCHAR(32) NOT NULL,
	source_id INTEGER,
	source_ref VARCHAR(80) NOT NULL DEFAULT '',
	project_id INTEGER,
	actor_id INTEGER NOT NULL,
	request_id VARCHAR(36) NOT NULL,
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_inv_stale_skip_req UNIQUE (tenant_id, request_id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(project_id) REFERENCES projects (id),
	FOREIGN KEY(actor_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_inv_stale_skip_tenant ON inv_stale_skip_justification (tenant_id, created_at);
CREATE INDEX ix_inv_stale_skip_source ON inv_stale_skip_justification (tenant_id, source_type, source_id);
