-- 验收防倒签存证与带条件验收尾款管控（北交所 IPO 收入截止性）

CREATE TABLE IF NOT EXISTS acceptance_compliance_evidences (
	id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
	tenant_id INTEGER NOT NULL,
	acceptance_order_id INTEGER NOT NULL,
	project_id INTEGER,
	order_no VARCHAR(50),
	shipped_at DATE,
	logistics_signed_at DATE,
	sat_completed_at DATE,
	customer_accepted_at DATE,
	uploaded_at DATETIME NOT NULL,
	document_sha256 VARCHAR(64),
	original_filename VARCHAR(255),
	file_size_bytes INTEGER,
	storage_path VARCHAR(500),
	risk_flag VARCHAR(40),
	cutoff_delay_days INTEGER,
	finance_review_note TEXT,
	timeline_valid BOOLEAN NOT NULL DEFAULT 1,
	created_by INTEGER,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	CONSTRAINT uq_ace_tenant_order UNIQUE (tenant_id, acceptance_order_id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id)
);

CREATE INDEX IF NOT EXISTS ix_ace_tenant_uploaded ON acceptance_compliance_evidences (tenant_id, uploaded_at);
CREATE INDEX IF NOT EXISTS ix_ace_tenant_risk ON acceptance_compliance_evidences (tenant_id, risk_flag);

CREATE TABLE IF NOT EXISTS conditional_acceptance_releases (
	id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
	tenant_id INTEGER NOT NULL,
	acceptance_order_id INTEGER NOT NULL,
	project_id INTEGER,
	acceptance_mode VARCHAR(32) NOT NULL DEFAULT 'UNCONDITIONAL',
	withheld_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	withheld_ratio NUMERIC(8, 4),
	planned_release_date DATE,
	release_status VARCHAR(32) NOT NULL DEFAULT 'WITHHELD',
	unlock_note TEXT,
	unlocked_at DATETIME,
	created_by INTEGER,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	CONSTRAINT uq_car_tenant_order UNIQUE (tenant_id, acceptance_order_id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id)
);

CREATE INDEX IF NOT EXISTS ix_car_tenant_status ON conditional_acceptance_releases (tenant_id, release_status);

CREATE TABLE IF NOT EXISTS conditional_acceptance_items (
	id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
	tenant_id INTEGER NOT NULL,
	release_id INTEGER NOT NULL,
	title VARCHAR(200) NOT NULL,
	description TEXT,
	owner_user_id INTEGER,
	owner_name VARCHAR(100),
	due_date DATE,
	is_blocking BOOLEAN NOT NULL DEFAULT 1,
	status VARCHAR(32) NOT NULL DEFAULT 'OPEN',
	customer_confirm_sha256 VARCHAR(64),
	customer_confirm_filename VARCHAR(255),
	closed_at DATETIME,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(release_id) REFERENCES conditional_acceptance_releases (id)
);

CREATE INDEX IF NOT EXISTS ix_cai_tenant_release ON conditional_acceptance_items (tenant_id, release_id);
CREATE INDEX IF NOT EXISTS ix_cai_status ON conditional_acceptance_items (tenant_id, status);

CREATE TABLE IF NOT EXISTS acceptance_compliance_audit_logs (
	id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
	tenant_id INTEGER NOT NULL,
	acceptance_order_id INTEGER,
	release_id INTEGER,
	actor_id INTEGER,
	event_type VARCHAR(64) NOT NULL,
	severity VARCHAR(16) NOT NULL DEFAULT 'INFO',
	message TEXT NOT NULL,
	detail_json TEXT,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	FOREIGN KEY(tenant_id) REFERENCES tenants (id)
);

CREATE INDEX IF NOT EXISTS ix_acal_tenant_created ON acceptance_compliance_audit_logs (tenant_id, created_at);
