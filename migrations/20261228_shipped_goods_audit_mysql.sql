-- 发出商品台账与存货盘点/函证闭环（MySQL）

CREATE TABLE IF NOT EXISTS sga_shipped_goods_ledgers (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	ledger_no VARCHAR(40) NOT NULL COMMENT '台账编号',
	project_id INTEGER,
	machine_id INTEGER,
	customer_id INTEGER,
	delivery_order_id INTEGER,
	project_code VARCHAR(40),
	machine_code VARCHAR(40),
	equipment_name VARCHAR(200) NOT NULL COMMENT '设备名称',
	customer_name VARCHAR(200) NOT NULL COMMENT '客户名称',
	book_amount NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '账面金额',
	status VARCHAR(32) NOT NULL DEFAULT 'SHIPPED' COMMENT '状态',
	ship_date DATE NOT NULL COMMENT '出厂发货日',
	receive_date DATE,
	site_address VARCHAR(500),
	site_keeper VARCHAR(100),
	site_days INTEGER DEFAULT 0,
	is_demo_loan TINYINT(1) NOT NULL DEFAULT 0 COMMENT '是否借机/Demo',
	demo_due_date DATE,
	demo_reminder_status VARCHAR(32) DEFAULT 'NONE',
	overdue_level VARCHAR(16) NOT NULL DEFAULT 'NONE',
	final_accept_date DATE,
	write_off_amount NUMERIC(14, 2),
	notes LONGTEXT,
	created_by INTEGER,
	is_active TINYINT(1) NOT NULL DEFAULT 1,
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_sga_ledger_no UNIQUE (tenant_id, ledger_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(project_id) REFERENCES projects (id),
	FOREIGN KEY(machine_id) REFERENCES machines (id),
	FOREIGN KEY(customer_id) REFERENCES customers (id),
	FOREIGN KEY(delivery_order_id) REFERENCES delivery_orders (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_sga_ledger_status ON sga_shipped_goods_ledgers (tenant_id, status);
CREATE INDEX ix_sga_ledger_overdue ON sga_shipped_goods_ledgers (tenant_id, overdue_level);
CREATE INDEX ix_sga_ledger_customer ON sga_shipped_goods_ledgers (tenant_id, customer_id);

CREATE TABLE IF NOT EXISTS sga_confirmation_campaigns (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	campaign_no VARCHAR(40) NOT NULL COMMENT '活动编号',
	title VARCHAR(200) NOT NULL COMMENT '活动标题',
	balance_sheet_date DATE NOT NULL COMMENT '资产负债表日',
	status VARCHAR(24) NOT NULL DEFAULT 'DRAFT',
	notes LONGTEXT,
	created_by INTEGER,
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_sga_campaign_no UNIQUE (tenant_id, campaign_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_sga_campaign_bs_date ON sga_confirmation_campaigns (tenant_id, balance_sheet_date);

CREATE TABLE IF NOT EXISTS sga_confirmation_letters (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	campaign_id INTEGER NOT NULL,
	ledger_id INTEGER,
	customer_id INTEGER,
	customer_name VARCHAR(200) NOT NULL,
	letter_no VARCHAR(40) NOT NULL COMMENT '函证编号',
	send_date DATE,
	reply_status VARCHAR(24) NOT NULL DEFAULT 'PENDING',
	reply_date DATE,
	book_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	confirmed_amount NUMERIC(14, 2),
	alternative_evidence LONGTEXT,
	mismatch_note LONGTEXT,
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_sga_letter_no UNIQUE (tenant_id, letter_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(campaign_id) REFERENCES sga_confirmation_campaigns (id),
	FOREIGN KEY(ledger_id) REFERENCES sga_shipped_goods_ledgers (id),
	FOREIGN KEY(customer_id) REFERENCES customers (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_sga_letter_reply ON sga_confirmation_letters (tenant_id, reply_status);
CREATE INDEX ix_sga_letter_campaign ON sga_confirmation_letters (tenant_id, campaign_id);

CREATE TABLE IF NOT EXISTS sga_stock_count_tasks (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	task_no VARCHAR(40) NOT NULL,
	title VARCHAR(200) NOT NULL,
	count_type VARCHAR(24) NOT NULL DEFAULT 'FULL',
	count_date DATE NOT NULL,
	warehouse_name VARCHAR(200),
	status VARCHAR(24) NOT NULL DEFAULT 'DRAFT',
	notes LONGTEXT,
	created_by INTEGER,
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_sga_count_task_no UNIQUE (tenant_id, task_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_sga_count_task_status ON sga_stock_count_tasks (tenant_id, status);

CREATE TABLE IF NOT EXISTS sga_stock_count_lines (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	task_id INTEGER NOT NULL,
	material_code VARCHAR(64),
	material_name VARCHAR(200) NOT NULL,
	location VARCHAR(200),
	book_qty NUMERIC(14, 4) NOT NULL DEFAULT 0,
	counted_qty NUMERIC(14, 4) NOT NULL DEFAULT 0,
	unit_cost NUMERIC(14, 2) NOT NULL DEFAULT 0,
	diff_qty NUMERIC(14, 4) NOT NULL DEFAULT 0,
	diff_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	remark VARCHAR(500),
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(task_id) REFERENCES sga_stock_count_tasks (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_sga_count_line_task ON sga_stock_count_lines (tenant_id, task_id);

CREATE TABLE IF NOT EXISTS sga_stock_count_variances (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	task_id INTEGER NOT NULL,
	variance_no VARCHAR(40) NOT NULL,
	total_diff_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	status VARCHAR(32) NOT NULL DEFAULT 'DRAFT',
	warehouse_reviewer_id INTEGER,
	finance_approver_id INTEGER,
	warehouse_reviewed_at DATETIME,
	finance_approved_at DATETIME,
	reject_reason LONGTEXT,
	created_by INTEGER,
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_sga_variance_no UNIQUE (tenant_id, variance_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(task_id) REFERENCES sga_stock_count_tasks (id),
	FOREIGN KEY(warehouse_reviewer_id) REFERENCES users (id),
	FOREIGN KEY(finance_approver_id) REFERENCES users (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_sga_variance_status ON sga_stock_count_variances (tenant_id, status);

CREATE TABLE IF NOT EXISTS sga_stock_count_approval_logs (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	variance_id INTEGER NOT NULL,
	actor_id INTEGER NOT NULL,
	action VARCHAR(32) NOT NULL,
	from_status VARCHAR(32),
	to_status VARCHAR(32) NOT NULL,
	note VARCHAR(600),
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(variance_id) REFERENCES sga_stock_count_variances (id),
	FOREIGN KEY(actor_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_sga_approval_log_variance ON sga_stock_count_approval_logs (tenant_id, variance_id);
