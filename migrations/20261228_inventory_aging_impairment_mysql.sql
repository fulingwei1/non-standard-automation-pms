-- 存货库龄分析与呆滞料跌价准备。请先备份并在维护窗口执行。

CREATE TABLE IF NOT EXISTS inv_aging_policy (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	inventory_class VARCHAR(32) NOT NULL COMMENT '存货类别',
	aging_bucket VARCHAR(16) NOT NULL COMMENT '库龄段',
	rate NUMERIC(8, 4) NOT NULL DEFAULT 0 COMMENT '计提比例',
	method VARCHAR(16) NOT NULL DEFAULT 'MAX' COMMENT 'RATE/NRV/MAX',
	is_active TINYINT(1) NOT NULL DEFAULT 1,
	remark VARCHAR(200) NOT NULL DEFAULT '',
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_inv_aging_policy UNIQUE (tenant_id, inventory_class, aging_bucket),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_inv_aging_policy_tenant ON inv_aging_policy (tenant_id);

CREATE TABLE IF NOT EXISTS inv_aging_worksheet (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	period VARCHAR(7) NOT NULL COMMENT '会计期间 YYYY-MM',
	version INTEGER NOT NULL DEFAULT 1,
	as_of_date DATE NOT NULL COMMENT '库龄截止日',
	status VARCHAR(24) NOT NULL DEFAULT 'DRAFT',
	maker_id INTEGER NOT NULL,
	reviewer_id INTEGER,
	fingerprint VARCHAR(64) NOT NULL COMMENT '底稿内容摘要',
	total_book_cost NUMERIC(14, 2) NOT NULL DEFAULT 0,
	total_provision NUMERIC(14, 2) NOT NULL DEFAULT 0,
	total_net NUMERIC(14, 2) NOT NULL DEFAULT 0,
	line_count INTEGER NOT NULL DEFAULT 0,
	stale_count INTEGER NOT NULL DEFAULT 0,
	confirmed_at DATETIME,
	note VARCHAR(600) NOT NULL DEFAULT '',
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_inv_aging_worksheet_ver UNIQUE (tenant_id, period, version),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(maker_id) REFERENCES users (id),
	FOREIGN KEY(reviewer_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_inv_aging_ws_tenant_period ON inv_aging_worksheet (tenant_id, period);

CREATE TABLE IF NOT EXISTS inv_aging_line (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	worksheet_id INTEGER NOT NULL,
	material_id INTEGER,
	material_code VARCHAR(50) NOT NULL,
	material_name VARCHAR(200) NOT NULL,
	inventory_class VARCHAR(32) NOT NULL,
	location VARCHAR(100) NOT NULL DEFAULT '',
	batch_number VARCHAR(100) NOT NULL DEFAULT '',
	quantity NUMERIC(14, 4) NOT NULL DEFAULT 0,
	unit_cost NUMERIC(12, 4) NOT NULL DEFAULT 0,
	book_cost NUMERIC(14, 2) NOT NULL DEFAULT 0,
	nrv NUMERIC(14, 2) COMMENT '可变现净值',
	inbound_date DATE,
	last_issue_date DATE,
	aging_days INTEGER NOT NULL DEFAULT 0,
	aging_bucket VARCHAR(16) NOT NULL,
	rate NUMERIC(8, 4) NOT NULL DEFAULT 0,
	method VARCHAR(16) NOT NULL DEFAULT 'MAX',
	provision NUMERIC(14, 2) NOT NULL DEFAULT 0,
	net_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	is_stale TINYINT(1) NOT NULL DEFAULT 0,
	stale_reason VARCHAR(32) NOT NULL DEFAULT '',
	disposal_advice VARCHAR(32) NOT NULL DEFAULT '',
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(worksheet_id) REFERENCES inv_aging_worksheet (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_inv_aging_line_ws ON inv_aging_line (worksheet_id);
CREATE INDEX ix_inv_aging_line_tenant ON inv_aging_line (tenant_id, material_code);

CREATE TABLE IF NOT EXISTS inv_stale_item (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	period VARCHAR(7) NOT NULL,
	worksheet_id INTEGER,
	material_id INTEGER,
	material_code VARCHAR(50) NOT NULL,
	material_name VARCHAR(200) NOT NULL,
	inventory_class VARCHAR(32) NOT NULL,
	location VARCHAR(100) NOT NULL DEFAULT '',
	batch_number VARCHAR(100) NOT NULL DEFAULT '',
	quantity NUMERIC(14, 4) NOT NULL DEFAULT 0,
	book_cost NUMERIC(14, 2) NOT NULL DEFAULT 0,
	aging_days INTEGER NOT NULL DEFAULT 0,
	aging_bucket VARCHAR(16) NOT NULL,
	stale_reason VARCHAR(32) NOT NULL COMMENT 'ECN_LEFTOVER/PROJECT_CANCELLED/OVER_PURCHASE/QUALITY_HOLD',
	disposal_advice VARCHAR(32) NOT NULL COMMENT 'TRANSFER_REUSE/RETURN_SUPPLIER/DISCOUNT_SALE/SCRAP',
	status VARCHAR(24) NOT NULL DEFAULT 'OPEN',
	owner_id INTEGER,
	note VARCHAR(600) NOT NULL DEFAULT '',
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_inv_stale_item UNIQUE (tenant_id, material_code, location, batch_number, period),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(worksheet_id) REFERENCES inv_aging_worksheet (id),
	FOREIGN KEY(owner_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_inv_stale_tenant_status ON inv_stale_item (tenant_id, status);

CREATE TABLE IF NOT EXISTS inv_aging_audit_log (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	actor_id INTEGER NOT NULL,
	action VARCHAR(32) NOT NULL,
	target_type VARCHAR(32) NOT NULL DEFAULT '',
	target_id INTEGER,
	request_id VARCHAR(36) NOT NULL,
	digest VARCHAR(64) NOT NULL DEFAULT '',
	detail LONGTEXT NOT NULL,
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_inv_aging_audit_req UNIQUE (tenant_id, request_id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(actor_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_inv_aging_audit_tenant ON inv_aging_audit_log (tenant_id, created_at);
