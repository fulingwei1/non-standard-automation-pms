-- 质检隔离 / MRB / 供应商索赔联动表。请先备份并在维护窗口执行。

CREATE TABLE IF NOT EXISTS quality_ncrs (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	ncr_no VARCHAR(40) NOT NULL,
	source_type VARCHAR(20) NOT NULL,
	source_inspection_id INTEGER NOT NULL,
	material_id INTEGER,
	batch_no VARCHAR(80),
	project_id INTEGER,
	purchase_order_id INTEGER,
	vendor_id INTEGER,
	defect_qty NUMERIC(14, 4) NOT NULL DEFAULT 0,
	defect_type VARCHAR(80),
	defect_description TEXT,
	evidence_links TEXT,
	status VARCHAR(24) NOT NULL DEFAULT 'OPEN',
	created_by INTEGER,
	request_id VARCHAR(64),
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_quality_ncr_no UNIQUE (tenant_id, ncr_no),
	CONSTRAINT uq_quality_ncr_inspection UNIQUE (tenant_id, source_inspection_id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS quality_isolation_lots (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	lot_no VARCHAR(40) NOT NULL,
	ncr_id INTEGER NOT NULL,
	material_id INTEGER,
	batch_no VARCHAR(80),
	qty NUMERIC(14, 4) NOT NULL DEFAULT 0,
	status VARCHAR(24) NOT NULL DEFAULT 'ISOLATED',
	location_code VARCHAR(80) DEFAULT 'Q-HOLD',
	locked TINYINT(1) NOT NULL DEFAULT 1,
	released_at DATETIME,
	released_by INTEGER,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_quality_isolation_lot_no UNIQUE (tenant_id, lot_no),
	CONSTRAINT uq_quality_isolation_ncr UNIQUE (tenant_id, ncr_id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(ncr_id) REFERENCES quality_ncrs (id),
	FOREIGN KEY(released_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS quality_mrb_decisions (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	decision_no VARCHAR(40) NOT NULL,
	ncr_id INTEGER NOT NULL,
	isolation_lot_id INTEGER,
	disposition VARCHAR(24) NOT NULL,
	quality_vote VARCHAR(20),
	engineering_vote VARCHAR(20),
	purchasing_vote VARCHAR(20),
	production_vote VARCHAR(20),
	risk_assessment TEXT,
	approver_id INTEGER,
	approver_sign VARCHAR(120),
	decided_by INTEGER NOT NULL,
	decided_at DATETIME NOT NULL,
	remark TEXT,
	request_id VARCHAR(64),
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_quality_mrb_decision_no UNIQUE (tenant_id, decision_no),
	CONSTRAINT uq_quality_mrb_ncr UNIQUE (tenant_id, ncr_id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(ncr_id) REFERENCES quality_ncrs (id),
	FOREIGN KEY(isolation_lot_id) REFERENCES quality_isolation_lots (id),
	FOREIGN KEY(approver_id) REFERENCES users (id),
	FOREIGN KEY(decided_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS quality_downstream_docs (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	doc_no VARCHAR(40) NOT NULL,
	doc_type VARCHAR(32) NOT NULL,
	ncr_id INTEGER NOT NULL,
	mrb_decision_id INTEGER NOT NULL,
	project_id INTEGER,
	purchase_order_id INTEGER,
	purchase_request_id INTEGER,
	rework_order_id INTEGER,
	qty NUMERIC(14, 4) NOT NULL DEFAULT 0,
	amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	status VARCHAR(24) NOT NULL DEFAULT 'OPEN',
	payload_json TEXT,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_quality_downstream_doc_no UNIQUE (tenant_id, doc_no),
	CONSTRAINT uq_quality_downstream_type UNIQUE (tenant_id, mrb_decision_id, doc_type),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(ncr_id) REFERENCES quality_ncrs (id),
	FOREIGN KEY(mrb_decision_id) REFERENCES quality_mrb_decisions (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS supplier_quality_claims (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	claim_no VARCHAR(40) NOT NULL,
	ncr_id INTEGER NOT NULL,
	mrb_decision_id INTEGER,
	vendor_id INTEGER NOT NULL,
	project_id INTEGER,
	claim_type VARCHAR(32) NOT NULL,
	amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	evidence_links TEXT,
	vendor_confirm_status VARCHAR(24) NOT NULL DEFAULT 'PENDING',
	settlement_deducted TINYINT(1) NOT NULL DEFAULT 0,
	status VARCHAR(24) NOT NULL DEFAULT 'OPEN',
	created_by INTEGER,
	request_id VARCHAR(64),
	remark TEXT,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_supplier_quality_claim_no UNIQUE (tenant_id, claim_no),
	CONSTRAINT uq_supplier_quality_claim_ncr UNIQUE (tenant_id, ncr_id, claim_type),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(ncr_id) REFERENCES quality_ncrs (id),
	FOREIGN KEY(mrb_decision_id) REFERENCES quality_mrb_decisions (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS quality_cost_entries (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	entry_no VARCHAR(40) NOT NULL,
	ncr_id INTEGER NOT NULL,
	project_id INTEGER,
	cost_category VARCHAR(32) NOT NULL,
	amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	labor_hours NUMERIC(12, 2) NOT NULL DEFAULT 0,
	source_doc_type VARCHAR(32),
	source_doc_id INTEGER,
	remark TEXT,
	created_by INTEGER,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_quality_cost_entry_no UNIQUE (tenant_id, entry_no),
	CONSTRAINT uq_quality_cost_source UNIQUE (tenant_id, ncr_id, cost_category, source_doc_type, source_doc_id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(ncr_id) REFERENCES quality_ncrs (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX IF NOT EXISTS idx_quality_ncr_status ON quality_ncrs (tenant_id, status);
CREATE INDEX IF NOT EXISTS idx_quality_isolation_status ON quality_isolation_lots (tenant_id, status);
CREATE INDEX IF NOT EXISTS idx_quality_isolation_batch ON quality_isolation_lots (tenant_id, batch_no, material_id);
CREATE INDEX IF NOT EXISTS idx_quality_mrb_disposition ON quality_mrb_decisions (tenant_id, disposition);
CREATE INDEX IF NOT EXISTS idx_quality_downstream_ncr ON quality_downstream_docs (tenant_id, ncr_id);
CREATE INDEX IF NOT EXISTS idx_supplier_quality_claim_vendor ON supplier_quality_claims (tenant_id, vendor_id);
CREATE INDEX IF NOT EXISTS idx_supplier_quality_claim_status ON supplier_quality_claims (tenant_id, status);
CREATE INDEX IF NOT EXISTS idx_quality_cost_project ON quality_cost_entries (tenant_id, project_id);
