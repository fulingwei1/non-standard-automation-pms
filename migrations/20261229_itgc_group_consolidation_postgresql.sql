-- PostgreSQL variant
-- ITGC 运维审计 + 集团合并抵消工作底稿 (ZG-047/089/099~113/130~137)

CREATE TABLE IF NOT EXISTS itgc_change_requests (
	id INTEGER NOT NULL,
	tenant_id INTEGER NOT NULL,
	change_no VARCHAR(32) NOT NULL,
	title VARCHAR(200) NOT NULL,
	requester_id INTEGER NOT NULL,
	developer_id INTEGER NOT NULL,
	tester_id INTEGER,
	deployer_id INTEGER,
	status VARCHAR(24) NOT NULL DEFAULT 'DRAFT',
	requested_at DATETIME,
	deployed_at DATETIME,
	rollback_plan TEXT,
	test_evidence_path VARCHAR(500),
	test_evidence_summary VARCHAR(600),
	remark VARCHAR(600),
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_itgc_change_no UNIQUE (tenant_id, change_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(requester_id) REFERENCES users (id),
	FOREIGN KEY(developer_id) REFERENCES users (id),
	FOREIGN KEY(tester_id) REFERENCES users (id),
	FOREIGN KEY(deployer_id) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS ix_itgc_change_tenant_status ON itgc_change_requests (tenant_id, status);

CREATE TABLE IF NOT EXISTS itgc_backup_drills (
	id INTEGER NOT NULL,
	tenant_id INTEGER NOT NULL,
	backup_object VARCHAR(120) NOT NULL,
	backup_cycle VARCHAR(32) NOT NULL DEFAULT 'DAILY',
	last_backup_status VARCHAR(24) NOT NULL DEFAULT 'UNKNOWN',
	last_backup_at DATETIME,
	last_drill_at DATE,
	next_drill_due DATE,
	rto_hours NUMERIC(10, 2),
	rpo_hours NUMERIC(10, 2),
	evidence_path VARCHAR(500),
	signer_id INTEGER,
	alert_status VARCHAR(16) NOT NULL DEFAULT 'GREEN',
	remark VARCHAR(600),
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(signer_id) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS ix_itgc_backup_tenant_obj ON itgc_backup_drills (tenant_id, backup_object);

CREATE TABLE IF NOT EXISTS itgc_privileged_ops (
	id INTEGER NOT NULL,
	tenant_id INTEGER NOT NULL,
	ticket_no VARCHAR(32) NOT NULL,
	target_system VARCHAR(120) NOT NULL,
	operation_summary VARCHAR(600) NOT NULL,
	requester_id INTEGER NOT NULL,
	approver_id INTEGER,
	reviewer_id INTEGER,
	status VARCHAR(24) NOT NULL DEFAULT 'PENDING',
	before_snapshot TEXT,
	after_snapshot TEXT,
	approved_at DATETIME,
	executed_at DATETIME,
	reviewed_at DATETIME,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_itgc_priv_ticket UNIQUE (tenant_id, ticket_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(requester_id) REFERENCES users (id),
	FOREIGN KEY(approver_id) REFERENCES users (id),
	FOREIGN KEY(reviewer_id) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS ix_itgc_priv_tenant_status ON itgc_privileged_ops (tenant_id, status);

CREATE TABLE IF NOT EXISTS itgc_control_assessments (
	id INTEGER NOT NULL,
	tenant_id INTEGER NOT NULL,
	period VARCHAR(7) NOT NULL,
	control_code VARCHAR(8) NOT NULL,
	control_name VARCHAR(200) NOT NULL,
	effectiveness VARCHAR(24) NOT NULL DEFAULT 'NOT_TESTED',
	defect_no VARCHAR(32),
	remediation_status VARCHAR(24) NOT NULL DEFAULT 'N_A',
	assessed_by INTEGER,
	assessed_at DATETIME,
	evidence_path VARCHAR(500),
	remark VARCHAR(600),
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_itgc_control_period UNIQUE (tenant_id, period, control_code),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(assessed_by) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS ix_itgc_control_tenant_period ON itgc_control_assessments (tenant_id, period);

CREATE TABLE IF NOT EXISTS inventory_gl_reconciliations (
	id INTEGER NOT NULL,
	tenant_id INTEGER NOT NULL,
	period VARCHAR(7) NOT NULL,
	entity_code VARCHAR(32) NOT NULL,
	entity_name VARCHAR(120) NOT NULL,
	pms_balance NUMERIC(14, 2) NOT NULL DEFAULT 0,
	gl_1403 NUMERIC(14, 2) NOT NULL DEFAULT 0,
	gl_1405 NUMERIC(14, 2) NOT NULL DEFAULT 0,
	gl_1406 NUMERIC(14, 2) NOT NULL DEFAULT 0,
	gl_total NUMERIC(14, 2) NOT NULL DEFAULT 0,
	difference_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	diff_provisional NUMERIC(14, 2) NOT NULL DEFAULT 0,
	diff_in_transit NUMERIC(14, 2) NOT NULL DEFAULT 0,
	diff_goods_issued NUMERIC(14, 2) NOT NULL DEFAULT 0,
	diff_stocktake_loss NUMERIC(14, 2) NOT NULL DEFAULT 0,
	diff_other NUMERIC(14, 2) NOT NULL DEFAULT 0,
	status VARCHAR(24) NOT NULL DEFAULT 'OPEN',
	prepared_by INTEGER,
	reviewed_by INTEGER,
	remark VARCHAR(600),
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_inv_gl_recon_period_entity UNIQUE (tenant_id, period, entity_code),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(prepared_by) REFERENCES users (id),
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS ix_inv_gl_recon_tenant_period ON inventory_gl_reconciliations (tenant_id, period);

CREATE TABLE IF NOT EXISTS fx_bank_reconciliations (
	id INTEGER NOT NULL,
	tenant_id INTEGER NOT NULL,
	period VARCHAR(7) NOT NULL,
	entity_code VARCHAR(32) NOT NULL,
	entity_name VARCHAR(120) NOT NULL,
	currency VARCHAR(8) NOT NULL,
	bank_account VARCHAR(64) NOT NULL,
	book_fx_balance NUMERIC(14, 2) NOT NULL DEFAULT 0,
	closing_rate NUMERIC(18, 8) NOT NULL DEFAULT 0,
	expected_cny NUMERIC(14, 2) NOT NULL DEFAULT 0,
	book_cny NUMERIC(14, 2) NOT NULL DEFAULT 0,
	fx_gain_loss_adj NUMERIC(14, 2) NOT NULL DEFAULT 0,
	bank_confirm_balance NUMERIC(14, 2) NOT NULL DEFAULT 0,
	bank_diff NUMERIC(14, 2) NOT NULL DEFAULT 0,
	adjust_status VARCHAR(24) NOT NULL DEFAULT 'OPEN',
	prepared_by INTEGER,
	reviewed_by INTEGER,
	remark VARCHAR(600),
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_fx_bank_recon UNIQUE (tenant_id, period, entity_code, currency, bank_account),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(prepared_by) REFERENCES users (id),
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS ix_fx_bank_recon_tenant_period ON fx_bank_reconciliations (tenant_id, period);

CREATE TABLE IF NOT EXISTS group_consolidation_eliminations (
	id INTEGER NOT NULL,
	tenant_id INTEGER NOT NULL,
	period VARCHAR(7) NOT NULL,
	elim_no VARCHAR(32) NOT NULL,
	elim_type VARCHAR(48) NOT NULL,
	description VARCHAR(400) NOT NULL DEFAULT '',
	debit_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	credit_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	is_balanced BOOLEAN NOT NULL DEFAULT 0,
	status VARCHAR(24) NOT NULL DEFAULT 'DRAFT',
	lines_json TEXT,
	prepared_by INTEGER,
	posted_by INTEGER,
	posted_at DATETIME,
	locked_at DATETIME,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_group_elim_no UNIQUE (tenant_id, period, elim_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(prepared_by) REFERENCES users (id),
	FOREIGN KEY(posted_by) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS ix_group_elim_tenant_period ON group_consolidation_eliminations (tenant_id, period);

CREATE TABLE IF NOT EXISTS financial_report_checklists (
	id INTEGER NOT NULL,
	tenant_id INTEGER NOT NULL,
	period VARCHAR(7) NOT NULL,
	item_code VARCHAR(8) NOT NULL,
	item_name VARCHAR(200) NOT NULL,
	status VARCHAR(24) NOT NULL DEFAULT 'OPEN',
	preparer_id INTEGER,
	preparer_signed_at DATETIME,
	finance_manager_id INTEGER,
	manager_signed_at DATETIME,
	cfo_id INTEGER,
	cfo_signed_at DATETIME,
	evidence_path VARCHAR(500),
	remark VARCHAR(600),
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_fin_report_checklist UNIQUE (tenant_id, period, item_code),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(preparer_id) REFERENCES users (id),
	FOREIGN KEY(finance_manager_id) REFERENCES users (id),
	FOREIGN KEY(cfo_id) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS ix_fin_report_checklist_period ON financial_report_checklists (tenant_id, period);
