-- 合同多部门会签、用印申请与 SHA-256 防篡改存证（PostgreSQL）

CREATE TABLE IF NOT EXISTS csg_seal_assets (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	seal_code VARCHAR(40) NOT NULL,
	seal_name VARCHAR(100) NOT NULL,
	seal_type VARCHAR(32) NOT NULL,
	custodian_user_id INTEGER,
	status VARCHAR(24) NOT NULL DEFAULT 'IN_VAULT',
	location VARCHAR(200),
	remark VARCHAR(500),
	is_active BOOLEAN NOT NULL DEFAULT TRUE,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_csg_seal_code UNIQUE (tenant_id, seal_code),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(custodian_user_id) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_csg_seal_tenant_status ON csg_seal_assets (tenant_id, status);

CREATE TABLE IF NOT EXISTS csg_contract_cases (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	case_no VARCHAR(40) NOT NULL,
	contract_ref VARCHAR(80) NOT NULL,
	contract_title VARCHAR(200) NOT NULL,
	amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	gross_margin_pct NUMERIC(8, 4),
	is_non_standard BOOLEAN NOT NULL DEFAULT FALSE,
	version_no INTEGER NOT NULL DEFAULT 1,
	status VARCHAR(32) NOT NULL DEFAULT 'DRAFT',
	countersign_required BOOLEAN NOT NULL DEFAULT TRUE,
	countersign_passed_at TIMESTAMP WITHOUT TIME ZONE,
	approved_at TIMESTAMP WITHOUT TIME ZONE,
	signed_date DATE,
	backdate_risk BOOLEAN NOT NULL DEFAULT FALSE,
	dual_sign_due_at TIMESTAMP WITHOUT TIME ZONE,
	dual_sign_overdue BOOLEAN NOT NULL DEFAULT FALSE,
	archive_no VARCHAR(80),
	archive_location VARCHAR(200),
	created_by INTEGER NOT NULL,
	remark TEXT,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_csg_case_no UNIQUE (tenant_id, case_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_csg_case_tenant_status ON csg_contract_cases (tenant_id, status);

CREATE TABLE IF NOT EXISTS csg_countersign_nodes (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	case_id INTEGER NOT NULL,
	node_type VARCHAR(40) NOT NULL,
	sequence INTEGER NOT NULL DEFAULT 1,
	required BOOLEAN NOT NULL DEFAULT TRUE,
	auto_upgraded BOOLEAN NOT NULL DEFAULT FALSE,
	version_no INTEGER NOT NULL DEFAULT 1,
	assignee_user_id INTEGER,
	status VARCHAR(24) NOT NULL DEFAULT 'PENDING',
	decision VARCHAR(24),
	comment TEXT,
	decided_at TIMESTAMP WITHOUT TIME ZONE,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_csg_node_version UNIQUE (tenant_id, case_id, node_type, version_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(case_id) REFERENCES csg_contract_cases (id),
	FOREIGN KEY(assignee_user_id) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_csg_node_case ON csg_countersign_nodes (tenant_id, case_id, status);

CREATE TABLE IF NOT EXISTS csg_seal_applications (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	application_no VARCHAR(40) NOT NULL,
	case_id INTEGER NOT NULL,
	seal_asset_id INTEGER NOT NULL,
	seal_type VARCHAR(32) NOT NULL,
	copies INTEGER NOT NULL DEFAULT 1,
	purpose VARCHAR(500) NOT NULL,
	take_out BOOLEAN NOT NULL DEFAULT FALSE,
	take_out_destination VARCHAR(200),
	status VARCHAR(24) NOT NULL DEFAULT 'PENDING',
	applicant_user_id INTEGER NOT NULL,
	approved_by INTEGER,
	approved_at TIMESTAMP WITHOUT TIME ZONE,
	reject_reason VARCHAR(500),
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_csg_seal_app_no UNIQUE (tenant_id, application_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(case_id) REFERENCES csg_contract_cases (id),
	FOREIGN KEY(seal_asset_id) REFERENCES csg_seal_assets (id),
	FOREIGN KEY(applicant_user_id) REFERENCES users (id),
	FOREIGN KEY(approved_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_csg_seal_app_status ON csg_seal_applications (tenant_id, status);

CREATE TABLE IF NOT EXISTS csg_seal_usage_logs (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	application_id INTEGER NOT NULL,
	seal_asset_id INTEGER NOT NULL,
	used_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	used_by_user_id INTEGER NOT NULL,
	custodian_user_id INTEGER NOT NULL,
	anti_fake_serial VARCHAR(64) NOT NULL,
	copies_used INTEGER NOT NULL DEFAULT 1,
	remark VARCHAR(500),
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_csg_anti_fake UNIQUE (tenant_id, anti_fake_serial),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(application_id) REFERENCES csg_seal_applications (id),
	FOREIGN KEY(seal_asset_id) REFERENCES csg_seal_assets (id),
	FOREIGN KEY(used_by_user_id) REFERENCES users (id),
	FOREIGN KEY(custodian_user_id) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_csg_usage_app ON csg_seal_usage_logs (tenant_id, application_id);

CREATE TABLE IF NOT EXISTS csg_evidence_files (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	case_id INTEGER NOT NULL,
	file_type VARCHAR(32) NOT NULL,
	file_name VARCHAR(255) NOT NULL,
	sha256_hex VARCHAR(64) NOT NULL,
	content_size INTEGER NOT NULL DEFAULT 0,
	sealed_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	version_no INTEGER NOT NULL DEFAULT 1,
	uploaded_by INTEGER NOT NULL,
	tampered BOOLEAN NOT NULL DEFAULT FALSE,
	remark VARCHAR(500),
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_csg_evidence_ver UNIQUE (tenant_id, case_id, file_type, version_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(case_id) REFERENCES csg_contract_cases (id),
	FOREIGN KEY(uploaded_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_csg_evidence_hash ON csg_evidence_files (tenant_id, sha256_hex);

CREATE TABLE IF NOT EXISTS csg_audit_events (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	case_id INTEGER,
	event_type VARCHAR(48) NOT NULL,
	actor_user_id INTEGER,
	severity VARCHAR(16) NOT NULL DEFAULT 'INFO',
	summary VARCHAR(500) NOT NULL,
	detail_json TEXT,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(case_id) REFERENCES csg_contract_cases (id),
	FOREIGN KEY(actor_user_id) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_csg_audit_tenant_case ON csg_audit_events (tenant_id, case_id, created_at);
