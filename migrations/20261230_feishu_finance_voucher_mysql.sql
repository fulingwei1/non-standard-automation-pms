-- 飞书消息通知 + 标准财务凭证导出（MySQL）

CREATE TABLE IF NOT EXISTS feishu_tenant_settings (
	id INT NOT NULL AUTO_INCREMENT,
	tenant_id INT NOT NULL COMMENT '租户ID',
	enabled TINYINT(1) NOT NULL DEFAULT 0 COMMENT '总开关',
	approval_todo_enabled TINYINT(1) NOT NULL DEFAULT 0 COMMENT '审批待办',
	project_overdue_enabled TINYINT(1) NOT NULL DEFAULT 0 COMMENT '项目超期预警',
	acceptance_payment_enabled TINYINT(1) NOT NULL DEFAULT 0 COMMENT '终验/尾款催办',
	ipo_control_enabled TINYINT(1) NOT NULL DEFAULT 0 COMMENT 'IPO内控拦截',
	connection_mode VARCHAR(20) NOT NULL DEFAULT 'webhook' COMMENT 'webhook/app',
	webhook_url VARCHAR(500) NULL COMMENT 'Webhook URL',
	webhook_secret VARCHAR(200) NULL COMMENT '加签Secret',
	app_id VARCHAR(100) NULL COMMENT 'App ID',
	app_secret VARCHAR(200) NULL COMMENT 'App Secret',
	default_receive_id VARCHAR(100) NULL COMMENT '默认接收人',
	default_receive_id_type VARCHAR(30) NULL DEFAULT 'chat_id',
	link_base_url VARCHAR(300) NULL COMMENT '跳转基址',
	updated_by INT NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	UNIQUE KEY uq_feishu_tenant_settings (tenant_id),
	KEY ix_feishu_tenant_settings_tenant (tenant_id),
	CONSTRAINT fk_feishu_settings_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id)
) COMMENT='飞书消息通知租户配置';

CREATE TABLE IF NOT EXISTS feishu_send_logs (
	id INT NOT NULL AUTO_INCREMENT,
	tenant_id INT NOT NULL,
	scenario VARCHAR(40) NOT NULL,
	channel VARCHAR(20) NOT NULL DEFAULT 'webhook',
	dry_run TINYINT(1) NOT NULL DEFAULT 0,
	success TINYINT(1) NOT NULL DEFAULT 0,
	http_status INT NULL,
	response_code VARCHAR(40) NULL,
	error_message VARCHAR(500) NULL,
	title VARCHAR(200) NULL,
	payload_preview TEXT NULL,
	target_masked VARCHAR(200) NULL,
	retry_count INT NOT NULL DEFAULT 0,
	duration_ms INT NULL,
	triggered_by INT NULL,
	source_type VARCHAR(50) NULL,
	source_id VARCHAR(64) NULL,
	sent_at DATETIME NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	KEY ix_feishu_send_logs_tenant_created (tenant_id, created_at),
	KEY ix_feishu_send_logs_scenario (tenant_id, scenario),
	CONSTRAINT fk_feishu_logs_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id)
) COMMENT='飞书消息发送日志';

CREATE TABLE IF NOT EXISTS finance_voucher_export_settings (
	id INT NOT NULL AUTO_INCREMENT,
	tenant_id INT NOT NULL,
	enabled TINYINT(1) NOT NULL DEFAULT 0,
	default_format VARCHAR(20) NOT NULL DEFAULT 'generic',
	updated_by INT NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	UNIQUE KEY uq_finance_voucher_export_settings (tenant_id),
	CONSTRAINT fk_fve_settings_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id)
) COMMENT='财务凭证导出启停';

CREATE TABLE IF NOT EXISTS finance_account_mappings (
	id INT NOT NULL AUTO_INCREMENT,
	tenant_id INT NOT NULL,
	mapping_key VARCHAR(64) NOT NULL,
	account_code VARCHAR(32) NOT NULL,
	account_name VARCHAR(100) NOT NULL,
	account_side VARCHAR(10) NOT NULL DEFAULT 'both',
	category VARCHAR(40) NOT NULL DEFAULT 'project',
	is_post_acceptance TINYINT(1) NOT NULL DEFAULT 0,
	description VARCHAR(300) NULL,
	is_active TINYINT(1) NOT NULL DEFAULT 1,
	updated_by INT NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	UNIQUE KEY uq_finance_account_mapping_key (tenant_id, mapping_key),
	KEY ix_finance_account_mappings_tenant (tenant_id),
	CONSTRAINT fk_fam_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id)
) COMMENT='财务凭证科目映射';

CREATE TABLE IF NOT EXISTS finance_voucher_export_batches (
	id INT NOT NULL AUTO_INCREMENT,
	tenant_id INT NOT NULL,
	batch_no VARCHAR(40) NOT NULL,
	period VARCHAR(7) NOT NULL,
	project_id INT NULL,
	allocation_scheme VARCHAR(40) NULL,
	export_format VARCHAR(20) NOT NULL,
	file_name VARCHAR(200) NULL,
	voucher_count INT NOT NULL DEFAULT 0,
	line_count INT NOT NULL DEFAULT 0,
	total_debit DECIMAL(14,2) NOT NULL DEFAULT 0,
	total_credit DECIMAL(14,2) NOT NULL DEFAULT 0,
	is_balanced TINYINT(1) NOT NULL DEFAULT 1,
	status VARCHAR(20) NOT NULL DEFAULT 'SUCCESS',
	error_detail TEXT NULL,
	created_by INT NULL,
	exported_at DATETIME NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	KEY ix_fve_batches_tenant_period (tenant_id, period),
	CONSTRAINT fk_fve_batch_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id)
) COMMENT='财务凭证导出批次审计';

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'feishu:config','配置飞书消息通知','INTEGRATION','EDIT',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='feishu:config');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'finance_voucher:read','查看财务凭证导出','FINANCE','VIEW',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='finance_voucher:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'finance_voucher:config','配置财务凭证科目映射','FINANCE','EDIT',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='finance_voucher:config');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'finance_voucher:export','导出财务凭证','FINANCE','EXPORT',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='finance_voucher:export');

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r, api_permissions p
WHERE r.role_code IN ('admin','gm','finance_mgr','ADMIN','GM','FINANCE','FINANCE_MANAGER')
  AND p.perm_code IN ('feishu:config','finance_voucher:read','finance_voucher:config','finance_voucher:export')
  AND NOT EXISTS(
    SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id
  );
