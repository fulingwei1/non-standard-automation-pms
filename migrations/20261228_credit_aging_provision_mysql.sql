-- 客户信用额度与应收账龄/坏账准备。请先备份并在维护窗口执行。

CREATE TABLE IF NOT EXISTS cap_credit_profiles (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	customer_id INTEGER NOT NULL,
	credit_grade VARCHAR(20) NOT NULL DEFAULT 'B' COMMENT '信用等级',
	credit_limit NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '授信总额度',
	account_period_days INTEGER NOT NULL DEFAULT 30 COMMENT '账期天数',
	is_blacklisted TINYINT(1) NOT NULL DEFAULT 0 COMMENT '是否黑名单',
	remark VARCHAR(500) NOT NULL DEFAULT '' COMMENT '备注',
	updated_by INTEGER,
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_cap_credit_profile UNIQUE (tenant_id, customer_id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(customer_id) REFERENCES customers (id),
	FOREIGN KEY(updated_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_cap_credit_tenant_grade ON cap_credit_profiles (tenant_id, credit_grade);

CREATE TABLE IF NOT EXISTS cap_override_requests (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	customer_id INTEGER NOT NULL,
	request_no VARCHAR(40) NOT NULL COMMENT '特批单号',
	reason_codes VARCHAR(200) NOT NULL COMMENT '拦截原因码',
	proposed_amount NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '拟新增占用金额',
	business_type VARCHAR(40) NOT NULL DEFAULT 'CONTRACT',
	business_ref VARCHAR(100) NOT NULL DEFAULT '',
	justification VARCHAR(1000) NOT NULL DEFAULT '',
	status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
	requester_id INTEGER NOT NULL,
	reviewer_id INTEGER,
	reviewed_at DATETIME,
	review_note VARCHAR(1000) NOT NULL DEFAULT '',
	snapshot_json LONGTEXT NOT NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(customer_id) REFERENCES customers (id),
	FOREIGN KEY(requester_id) REFERENCES users (id),
	FOREIGN KEY(reviewer_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_cap_override_tenant_status ON cap_override_requests (tenant_id, status);

CREATE TABLE IF NOT EXISTS cap_audit_logs (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	actor_id INTEGER NOT NULL,
	action VARCHAR(40) NOT NULL,
	entity_type VARCHAR(40) NOT NULL,
	entity_id INTEGER,
	customer_id INTEGER,
	detail LONGTEXT NOT NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(actor_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_cap_audit_tenant_action ON cap_audit_logs (tenant_id, action);

CREATE TABLE IF NOT EXISTS cap_provision_rates (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	aging_bucket VARCHAR(20) NOT NULL,
	rate_pct NUMERIC(8, 4) NOT NULL DEFAULT 0,
	updated_by INTEGER,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_cap_provision_rate_bucket UNIQUE (tenant_id, aging_bucket),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(updated_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS cap_individual_provisions (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	customer_id INTEGER NOT NULL,
	invoice_id INTEGER,
	reason VARCHAR(40) NOT NULL,
	provision_pct NUMERIC(8, 4) NOT NULL DEFAULT 100,
	provision_amount NUMERIC(14, 2),
	is_active TINYINT(1) NOT NULL DEFAULT 1,
	note VARCHAR(500) NOT NULL DEFAULT '',
	created_by INTEGER NOT NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(customer_id) REFERENCES customers (id),
	FOREIGN KEY(invoice_id) REFERENCES invoices (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_cap_indiv_tenant_customer ON cap_individual_provisions (tenant_id, customer_id);
CREATE INDEX ix_cap_indiv_tenant_active ON cap_individual_provisions (tenant_id, is_active);

CREATE TABLE IF NOT EXISTS cap_provision_worksheets (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	period VARCHAR(7) NOT NULL,
	version INTEGER NOT NULL DEFAULT 1,
	as_of_date DATE NOT NULL,
	aging_basis VARCHAR(20) NOT NULL DEFAULT 'ISSUE_DATE',
	status VARCHAR(20) NOT NULL DEFAULT 'DRAFT',
	total_ar NUMERIC(14, 2) NOT NULL DEFAULT 0,
	total_provision NUMERIC(14, 2) NOT NULL DEFAULT 0,
	created_by INTEGER NOT NULL,
	note VARCHAR(500) NOT NULL DEFAULT '',
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_cap_worksheet_period_ver UNIQUE (tenant_id, period, version),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_cap_worksheet_tenant_period ON cap_provision_worksheets (tenant_id, period);

CREATE TABLE IF NOT EXISTS cap_provision_worksheet_lines (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	worksheet_id INTEGER NOT NULL,
	customer_id INTEGER NOT NULL,
	invoice_id INTEGER,
	invoice_code VARCHAR(30) NOT NULL DEFAULT '',
	aging_bucket VARCHAR(20) NOT NULL,
	unpaid_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	portfolio_rate_pct NUMERIC(8, 4) NOT NULL DEFAULT 0,
	portfolio_provision NUMERIC(14, 2) NOT NULL DEFAULT 0,
	individual_provision NUMERIC(14, 2) NOT NULL DEFAULT 0,
	final_provision NUMERIC(14, 2) NOT NULL DEFAULT 0,
	provision_source VARCHAR(20) NOT NULL DEFAULT 'PORTFOLIO',
	basis_date DATE,
	aging_days INTEGER NOT NULL DEFAULT 0,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(worksheet_id) REFERENCES cap_provision_worksheets (id),
	FOREIGN KEY(customer_id) REFERENCES customers (id),
	FOREIGN KEY(invoice_id) REFERENCES invoices (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_cap_ws_line_worksheet ON cap_provision_worksheet_lines (worksheet_id);

CREATE TABLE IF NOT EXISTS cap_collection_records (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	customer_id INTEGER NOT NULL,
	invoice_id INTEGER,
	action_type VARCHAR(30) NOT NULL,
	action_date DATE NOT NULL,
	channel VARCHAR(30) NOT NULL DEFAULT 'LETTER',
	content LONGTEXT NOT NULL,
	overdue_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	follow_up_date DATE,
	result VARCHAR(40) NOT NULL DEFAULT 'PENDING',
	created_by INTEGER NOT NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(customer_id) REFERENCES customers (id),
	FOREIGN KEY(invoice_id) REFERENCES invoices (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_cap_collection_tenant_customer ON cap_collection_records (tenant_id, customer_id);
CREATE INDEX ix_cap_collection_tenant_date ON cap_collection_records (tenant_id, action_date);
