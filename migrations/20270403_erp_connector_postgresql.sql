-- ERP 只读连接器 / 主数据映射 / 清洗流水线（PostgreSQL）

CREATE TABLE IF NOT EXISTS erp_connector_configs (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL,
	connector_code VARCHAR(64) NOT NULL,
	connector_name VARCHAR(120) NOT NULL,
	connector_type VARCHAR(32) NOT NULL,
	base_url VARCHAR(500),
	app_key VARCHAR(200),
	username VARCHAR(100),
	app_secret TEXT,
	access_token TEXT,
	acct_id VARCHAR(100),
	connection_mode VARCHAR(20) NOT NULL DEFAULT 'OFFLINE',
	enabled BOOLEAN NOT NULL DEFAULT TRUE,
	last_tested_at TIMESTAMP,
	last_test_ok BOOLEAN,
	last_test_message VARCHAR(500),
	remark VARCHAR(500),
	updated_by INTEGER,
	created_at TIMESTAMP NOT NULL,
	updated_at TIMESTAMP NOT NULL,
	CONSTRAINT uq_erp_connector_tenant_code UNIQUE (tenant_id, connector_code),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(updated_by) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS ix_erp_connector_configs_tenant ON erp_connector_configs (tenant_id);
CREATE INDEX IF NOT EXISTS ix_erp_connector_configs_type ON erp_connector_configs (tenant_id, connector_type);

CREATE TABLE IF NOT EXISTS erp_master_mappings (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL,
	mapping_type VARCHAR(32) NOT NULL,
	erp_code VARCHAR(100) NOT NULL,
	erp_name VARCHAR(200),
	pms_code VARCHAR(100) NOT NULL,
	pms_name VARCHAR(200),
	is_active BOOLEAN NOT NULL DEFAULT TRUE,
	remark VARCHAR(500),
	updated_by INTEGER,
	created_at TIMESTAMP NOT NULL,
	updated_at TIMESTAMP NOT NULL,
	CONSTRAINT uq_erp_master_mapping_code UNIQUE (tenant_id, mapping_type, erp_code),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(updated_by) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS ix_erp_master_mappings_tenant ON erp_master_mappings (tenant_id);
CREATE INDEX IF NOT EXISTS ix_erp_master_mappings_type ON erp_master_mappings (tenant_id, mapping_type, is_active);

CREATE TABLE IF NOT EXISTS erp_sync_batches (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL,
	batch_no VARCHAR(40) NOT NULL,
	parent_batch_id INTEGER,
	connector_id INTEGER,
	connector_type VARCHAR(32) NOT NULL,
	source_key VARCHAR(200) NOT NULL,
	default_entity_code VARCHAR(100),
	document_type VARCHAR(32) NOT NULL,
	source_mode VARCHAR(20) NOT NULL DEFAULT 'MANUAL_IMPORT',
	accounting_period VARCHAR(7),
	status VARCHAR(20) NOT NULL DEFAULT 'RUNNING',
	total_count INTEGER NOT NULL DEFAULT 0,
	cleaned_count INTEGER NOT NULL DEFAULT 0,
	error_count INTEGER NOT NULL DEFAULT 0,
	duplicate_count INTEGER NOT NULL DEFAULT 0,
	pass_rate NUMERIC(7, 4) NOT NULL DEFAULT 0,
	started_at TIMESTAMP,
	finished_at TIMESTAMP,
	error_summary TEXT,
	created_by INTEGER,
	created_at TIMESTAMP NOT NULL,
	updated_at TIMESTAMP NOT NULL,
	CONSTRAINT uq_erp_sync_batch_no UNIQUE (tenant_id, batch_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(connector_id) REFERENCES erp_connector_configs (id) ON DELETE SET NULL,
	FOREIGN KEY(created_by) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS ix_erp_sync_batches_tenant ON erp_sync_batches (tenant_id);
CREATE INDEX IF NOT EXISTS ix_erp_sync_batches_created ON erp_sync_batches (tenant_id, created_at);
CREATE INDEX IF NOT EXISTS ix_erp_sync_batches_status ON erp_sync_batches (tenant_id, status);

CREATE TABLE IF NOT EXISTS erp_cleaned_records (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL,
	batch_id INTEGER NOT NULL,
	connector_type VARCHAR(32) NOT NULL,
	source_key VARCHAR(200) NOT NULL,
	document_type VARCHAR(32) NOT NULL,
	document_no VARCHAR(100) NOT NULL,
	line_no VARCHAR(64),
	document_date DATE NOT NULL,
	accounting_period VARCHAR(7),
	entity_code VARCHAR(100),
	entity_name VARCHAR(200),
	counterparty_type VARCHAR(32),
	counterparty_code VARCHAR(100),
	counterparty_name VARCHAR(200),
	pms_counterparty_code VARCHAR(100),
	account_code VARCHAR(100),
	account_name VARCHAR(200),
	pms_account_code VARCHAR(100),
	project_code VARCHAR(100),
	pms_project_code VARCHAR(100),
	material_code VARCHAR(100),
	pms_material_code VARCHAR(100),
	currency VARCHAR(10) NOT NULL DEFAULT 'CNY',
	direction VARCHAR(16),
	amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	debit_amount NUMERIC(14, 2),
	credit_amount NUMERIC(14, 2),
	quantity NUMERIC(14, 4),
	summary VARCHAR(500),
	source_hash VARCHAR(64) NOT NULL,
	raw_payload_json TEXT,
	normalized_json TEXT,
	created_at TIMESTAMP NOT NULL,
	updated_at TIMESTAMP NOT NULL,
	CONSTRAINT uq_erp_cleaned_source_hash UNIQUE (tenant_id, source_hash),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(batch_id) REFERENCES erp_sync_batches (id)
);
CREATE INDEX IF NOT EXISTS ix_erp_cleaned_records_tenant ON erp_cleaned_records (tenant_id);
CREATE INDEX IF NOT EXISTS ix_erp_cleaned_records_batch ON erp_cleaned_records (tenant_id, batch_id);
CREATE INDEX IF NOT EXISTS ix_erp_cleaned_records_doc ON erp_cleaned_records (tenant_id, document_type, document_no);

CREATE TABLE IF NOT EXISTS erp_cleaning_errors (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL,
	batch_id INTEGER NOT NULL,
	row_no INTEGER NOT NULL DEFAULT 0,
	document_type VARCHAR(32),
	document_no VARCHAR(100),
	error_code VARCHAR(40) NOT NULL,
	error_message VARCHAR(500) NOT NULL,
	field_name VARCHAR(64),
	unmapped_json TEXT,
	raw_payload_json TEXT,
	resolved BOOLEAN NOT NULL DEFAULT FALSE,
	resolved_at TIMESTAMP,
	resolved_by INTEGER,
	created_at TIMESTAMP NOT NULL,
	updated_at TIMESTAMP NOT NULL,
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(batch_id) REFERENCES erp_sync_batches (id),
	FOREIGN KEY(resolved_by) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS ix_erp_cleaning_errors_tenant ON erp_cleaning_errors (tenant_id);
CREATE INDEX IF NOT EXISTS ix_erp_cleaning_errors_batch ON erp_cleaning_errors (tenant_id, batch_id);
CREATE INDEX IF NOT EXISTS ix_erp_cleaning_errors_code ON erp_cleaning_errors (tenant_id, error_code);

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'finance:erp_connector:read','查看ERP数据接口与清洗','FINANCE','VIEW','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='finance:erp_connector:read');
INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'finance:erp_connector:write','配置ERP连接器与主数据映射','FINANCE','EDIT','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='finance:erp_connector:write');
INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'finance:erp_connector:sync','执行ERP同步与清洗重跑','FINANCE','EXECUTE','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='finance:erp_connector:sync');

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r, api_permissions p
WHERE r.role_code IN ('admin','gm','finance_mgr','FINANCE','FINANCE_MANAGER','ADMIN','GM')
  AND p.perm_code IN (
    'finance:erp_connector:read',
    'finance:erp_connector:write',
    'finance:erp_connector:sync'
  )
  AND NOT EXISTS(
    SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id
  );
