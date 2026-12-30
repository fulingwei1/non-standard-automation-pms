-- IPO 收入确认规则引擎 + 先备货后签合同治理 + 六单穿行底稿（北交所财务核查）

CREATE TABLE IF NOT EXISTS revenue_recognition_rules (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	rule_no VARCHAR(40) NOT NULL,
	contract_id INTEGER,
	project_id INTEGER,
	business_type VARCHAR(40) NOT NULL DEFAULT 'NON_STANDARD_EQUIPMENT',
	recognition_mode VARCHAR(40) NOT NULL DEFAULT 'FINAL_ACCEPTANCE',
	milestone_splits_json TEXT,
	over_time_basis VARCHAR(40) DEFAULT 'PROJECT_PROGRESS',
	amount_variance_threshold NUMERIC(8, 4) NOT NULL DEFAULT 1.0,
	is_active BOOLEAN NOT NULL DEFAULT TRUE,
	remark VARCHAR(500),
	created_by INTEGER,
	updated_by INTEGER,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_rrr_tenant_rule_no UNIQUE (tenant_id, rule_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id)
);

CREATE INDEX IF NOT EXISTS ix_rrr_tenant_contract ON revenue_recognition_rules (tenant_id, contract_id);
CREATE INDEX IF NOT EXISTS ix_rrr_tenant_mode ON revenue_recognition_rules (tenant_id, recognition_mode);
CREATE INDEX IF NOT EXISTS ix_rrr_tenant_active ON revenue_recognition_rules (tenant_id, is_active);

CREATE TABLE IF NOT EXISTS revenue_recognition_records (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	record_no VARCHAR(40) NOT NULL,
	rule_id INTEGER,
	contract_id INTEGER NOT NULL,
	project_id INTEGER,
	recognition_mode VARCHAR(40) NOT NULL,
	recognized_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	recognized_amount_tax NUMERIC(14, 2) NOT NULL DEFAULT 0,
	recognized_amount_gross NUMERIC(14, 2) NOT NULL DEFAULT 0,
	recognized_date DATE NOT NULL,
	recognition_basis VARCHAR(200),
	milestone_name VARCHAR(100),
	progress_pct NUMERIC(8, 4),
	status VARCHAR(20) NOT NULL DEFAULT 'DRAFT',
	precondition_passed BOOLEAN NOT NULL DEFAULT FALSE,
	precondition_detail TEXT,
	cutoff_risk_flag VARCHAR(40),
	block_reason VARCHAR(500),
	voucher_batch_no VARCHAR(40),
	created_by INTEGER,
	confirmed_by INTEGER,
	confirmed_at TIMESTAMP WITHOUT TIME ZONE,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_rrrec_tenant_record_no UNIQUE (tenant_id, record_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id)
);

CREATE INDEX IF NOT EXISTS ix_rrrec_tenant_contract ON revenue_recognition_records (tenant_id, contract_id);
CREATE INDEX IF NOT EXISTS ix_rrrec_tenant_project ON revenue_recognition_records (tenant_id, project_id);
CREATE INDEX IF NOT EXISTS ix_rrrec_tenant_status ON revenue_recognition_records (tenant_id, status);
CREATE INDEX IF NOT EXISTS ix_rrrec_tenant_recog_date ON revenue_recognition_records (tenant_id, recognized_date);
CREATE INDEX IF NOT EXISTS ix_rrrec_tenant_cutoff ON revenue_recognition_records (tenant_id, cutoff_risk_flag);

CREATE TABLE IF NOT EXISTS pre_contract_stocking_records (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	stocking_no VARCHAR(40) NOT NULL,
	project_id INTEGER,
	opportunity_id INTEGER,
	contract_id INTEGER,
	trigger_type VARCHAR(40) NOT NULL DEFAULT 'STOCKING',
	trigger_ref VARCHAR(100),
	first_action_date DATE NOT NULL,
	estimated_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	special_reason TEXT NOT NULL,
	applicant_id INTEGER NOT NULL,
	approver_id INTEGER NOT NULL,
	approved_at TIMESTAMP WITHOUT TIME ZONE,
	expected_contract_date DATE NOT NULL,
	actual_contract_date DATE,
	days_to_contract INTEGER,
	status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
	is_overdue BOOLEAN NOT NULL DEFAULT FALSE,
	revenue_blocked BOOLEAN NOT NULL DEFAULT TRUE,
	remark VARCHAR(500),
	created_by INTEGER,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_pcs_tenant_stocking_no UNIQUE (tenant_id, stocking_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id)
);

CREATE INDEX IF NOT EXISTS ix_pcs_tenant_project ON pre_contract_stocking_records (tenant_id, project_id);
CREATE INDEX IF NOT EXISTS ix_pcs_tenant_status ON pre_contract_stocking_records (tenant_id, status);
CREATE INDEX IF NOT EXISTS ix_pcs_tenant_due ON pre_contract_stocking_records (tenant_id, expected_contract_date);
CREATE INDEX IF NOT EXISTS ix_pcs_tenant_overdue ON pre_contract_stocking_records (tenant_id, is_overdue);
