-- 飞书消息通知 + 标准财务凭证导出（SQLite）

CREATE TABLE IF NOT EXISTS feishu_tenant_settings (
	id INTEGER NOT NULL,
	tenant_id INTEGER NOT NULL,
	enabled BOOLEAN NOT NULL DEFAULT 0,
	approval_todo_enabled BOOLEAN NOT NULL DEFAULT 0,
	project_overdue_enabled BOOLEAN NOT NULL DEFAULT 0,
	acceptance_payment_enabled BOOLEAN NOT NULL DEFAULT 0,
	ipo_control_enabled BOOLEAN NOT NULL DEFAULT 0,
	connection_mode VARCHAR(20) NOT NULL DEFAULT 'webhook',
	webhook_url VARCHAR(500),
	webhook_secret VARCHAR(200),
	app_id VARCHAR(100),
	app_secret VARCHAR(200),
	default_receive_id VARCHAR(100),
	default_receive_id_type VARCHAR(30) DEFAULT 'chat_id',
	link_base_url VARCHAR(300),
	updated_by INTEGER,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_feishu_tenant_settings UNIQUE (tenant_id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(updated_by) REFERENCES users (id)
);

CREATE TABLE IF NOT EXISTS feishu_send_logs (
	id INTEGER NOT NULL,
	tenant_id INTEGER NOT NULL,
	scenario VARCHAR(40) NOT NULL,
	channel VARCHAR(20) NOT NULL DEFAULT 'webhook',
	dry_run BOOLEAN NOT NULL DEFAULT 0,
	success BOOLEAN NOT NULL DEFAULT 0,
	http_status INTEGER,
	response_code VARCHAR(40),
	error_message VARCHAR(500),
	title VARCHAR(200),
	payload_preview TEXT,
	target_masked VARCHAR(200),
	retry_count INTEGER NOT NULL DEFAULT 0,
	duration_ms INTEGER,
	triggered_by INTEGER,
	source_type VARCHAR(50),
	source_id VARCHAR(64),
	sent_at DATETIME,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(triggered_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_feishu_send_logs_tenant_created
	ON feishu_send_logs (tenant_id, created_at);
CREATE INDEX IF NOT EXISTS ix_feishu_send_logs_scenario
	ON feishu_send_logs (tenant_id, scenario);

CREATE TABLE IF NOT EXISTS finance_voucher_export_settings (
	id INTEGER NOT NULL,
	tenant_id INTEGER NOT NULL,
	enabled BOOLEAN NOT NULL DEFAULT 0,
	default_format VARCHAR(20) NOT NULL DEFAULT 'generic',
	updated_by INTEGER,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_finance_voucher_export_settings UNIQUE (tenant_id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(updated_by) REFERENCES users (id)
);

CREATE TABLE IF NOT EXISTS finance_account_mappings (
	id INTEGER NOT NULL,
	tenant_id INTEGER NOT NULL,
	mapping_key VARCHAR(64) NOT NULL,
	account_code VARCHAR(32) NOT NULL,
	account_name VARCHAR(100) NOT NULL,
	account_side VARCHAR(10) NOT NULL DEFAULT 'both',
	category VARCHAR(40) NOT NULL DEFAULT 'project',
	is_post_acceptance BOOLEAN NOT NULL DEFAULT 0,
	description VARCHAR(300),
	is_active BOOLEAN NOT NULL DEFAULT 1,
	updated_by INTEGER,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_finance_account_mapping_key UNIQUE (tenant_id, mapping_key),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(updated_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_finance_account_mappings_tenant
	ON finance_account_mappings (tenant_id);

CREATE TABLE IF NOT EXISTS finance_voucher_export_batches (
	id INTEGER NOT NULL,
	tenant_id INTEGER NOT NULL,
	batch_no VARCHAR(40) NOT NULL,
	period VARCHAR(7) NOT NULL,
	project_id INTEGER,
	allocation_scheme VARCHAR(40),
	export_format VARCHAR(20) NOT NULL,
	file_name VARCHAR(200),
	voucher_count INTEGER NOT NULL DEFAULT 0,
	line_count INTEGER NOT NULL DEFAULT 0,
	total_debit NUMERIC(14, 2) NOT NULL DEFAULT 0,
	total_credit NUMERIC(14, 2) NOT NULL DEFAULT 0,
	is_balanced BOOLEAN NOT NULL DEFAULT 1,
	status VARCHAR(20) NOT NULL DEFAULT 'SUCCESS',
	error_detail TEXT,
	created_by INTEGER,
	exported_at DATETIME,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_fve_batches_tenant_period
	ON finance_voucher_export_batches (tenant_id, period);

-- 权限（幂等）
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'feishu:config','配置飞书消息通知','INTEGRATION','EDIT',1,0,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='feishu:config');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'finance_voucher:read','查看财务凭证导出','FINANCE','VIEW',1,0,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='finance_voucher:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'finance_voucher:config','配置财务凭证科目映射','FINANCE','EDIT',1,0,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='finance_voucher:config');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'finance_voucher:export','导出财务凭证','FINANCE','EXPORT',1,0,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='finance_voucher:export');

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r, api_permissions p
WHERE r.role_code IN ('admin','gm','finance_mgr','ADMIN','GM','FINANCE','FINANCE_MANAGER')
  AND p.perm_code IN ('feishu:config','finance_voucher:read','finance_voucher:config','finance_voucher:export')
  AND NOT EXISTS(
    SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id
  );
