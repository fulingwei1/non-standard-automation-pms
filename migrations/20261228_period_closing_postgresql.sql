-- 月度财务关账：会计期间、自检清单、审计日志、总账凭证、跨期红冲（PostgreSQL）

CREATE TABLE IF NOT EXISTS accounting_periods (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL REFERENCES tenants (id),
	period VARCHAR(7) NOT NULL,
	status VARCHAR(24) NOT NULL DEFAULT 'OPEN',
	start_date DATE NOT NULL,
	end_date DATE NOT NULL,
	closed_at TIMESTAMP WITHOUT TIME ZONE,
	closed_by INTEGER REFERENCES users (id),
	reopen_reason VARCHAR(600),
	reopen_approver_id INTEGER REFERENCES users (id),
	reopen_approved_at TIMESTAMP WITHOUT TIME ZONE,
	force_close_note VARCHAR(600),
	revision INTEGER NOT NULL DEFAULT 0,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	CONSTRAINT uq_accounting_period UNIQUE (tenant_id, period)
);

CREATE INDEX IF NOT EXISTS ix_accounting_periods_tenant_status
	ON accounting_periods (tenant_id, status);

CREATE TABLE IF NOT EXISTS period_closing_checklist_items (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL REFERENCES tenants (id),
	period_id INTEGER NOT NULL REFERENCES accounting_periods (id),
	category VARCHAR(64) NOT NULL,
	title VARCHAR(200) NOT NULL,
	severity VARCHAR(16) NOT NULL DEFAULT 'WARNING',
	status VARCHAR(16) NOT NULL DEFAULT 'OPEN',
	ref_type VARCHAR(64),
	ref_id INTEGER,
	ref_no VARCHAR(64),
	detail TEXT,
	count INTEGER NOT NULL DEFAULT 0,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_pc_checklist_period
	ON period_closing_checklist_items (tenant_id, period_id);

CREATE TABLE IF NOT EXISTS period_closing_audit_logs (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL REFERENCES tenants (id),
	period_id INTEGER NOT NULL REFERENCES accounting_periods (id),
	actor_id INTEGER NOT NULL REFERENCES users (id),
	action VARCHAR(48) NOT NULL,
	from_status VARCHAR(24),
	to_status VARCHAR(24),
	reason VARCHAR(600) NOT NULL DEFAULT '',
	request_id VARCHAR(36) NOT NULL,
	payload_digest VARCHAR(64) NOT NULL DEFAULT '',
	approver_id INTEGER REFERENCES users (id),
	approved_at TIMESTAMP WITHOUT TIME ZONE,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	CONSTRAINT uq_pc_audit_request UNIQUE (tenant_id, request_id)
);

CREATE INDEX IF NOT EXISTS ix_pc_audit_period
	ON period_closing_audit_logs (tenant_id, period_id, created_at);

CREATE TABLE IF NOT EXISTS gl_vouchers (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL REFERENCES tenants (id),
	period_id INTEGER NOT NULL REFERENCES accounting_periods (id),
	voucher_no VARCHAR(32) NOT NULL,
	voucher_date DATE NOT NULL,
	source_type VARCHAR(48) NOT NULL,
	summary VARCHAR(200) NOT NULL DEFAULT '',
	total_debit NUMERIC(14, 2) NOT NULL DEFAULT 0,
	total_credit NUMERIC(14, 2) NOT NULL DEFAULT 0,
	is_balanced BOOLEAN NOT NULL DEFAULT TRUE,
	is_adjustment BOOLEAN NOT NULL DEFAULT FALSE,
	export_format VARCHAR(24),
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	CONSTRAINT uq_gl_voucher_no UNIQUE (tenant_id, voucher_no)
);

CREATE INDEX IF NOT EXISTS ix_gl_vouchers_period
	ON gl_vouchers (tenant_id, period_id);

CREATE TABLE IF NOT EXISTS gl_voucher_lines (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL REFERENCES tenants (id),
	voucher_id INTEGER NOT NULL REFERENCES gl_vouchers (id),
	line_no INTEGER NOT NULL,
	account_code VARCHAR(32) NOT NULL,
	account_name VARCHAR(100) NOT NULL,
	summary VARCHAR(200) NOT NULL DEFAULT '',
	debit NUMERIC(14, 2) NOT NULL DEFAULT 0,
	credit NUMERIC(14, 2) NOT NULL DEFAULT 0,
	project_code VARCHAR(32),
	customer_name VARCHAR(100),
	supplier_name VARCHAR(100),
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_gl_voucher_lines_voucher
	ON gl_voucher_lines (voucher_id);

CREATE TABLE IF NOT EXISTS period_adjustment_entries (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL REFERENCES tenants (id),
	closed_period_id INTEGER NOT NULL REFERENCES accounting_periods (id),
	open_period_id INTEGER NOT NULL REFERENCES accounting_periods (id),
	voucher_id INTEGER REFERENCES gl_vouchers (id),
	adjustment_type VARCHAR(32) NOT NULL DEFAULT 'RED_REVERSAL',
	reason VARCHAR(600) NOT NULL,
	created_by INTEGER NOT NULL REFERENCES users (id),
	detail TEXT,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_pc_adj_tenant_period
	ON period_adjustment_entries (tenant_id, open_period_id);

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'period_closing:read','财务关账查看','period_closing','READ','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='period_closing:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'period_closing:close','财务关账执行','period_closing','EXECUTE','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='period_closing:close');

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'period_closing:reopen','财务反关账审批','period_closing','APPROVE','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='period_closing:reopen');

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE r.role_code IN ('admin','gm','finance_mgr') AND p.perm_code='period_closing:read'
AND NOT EXISTS(SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id);

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE r.role_code IN ('admin','gm','finance_mgr') AND p.perm_code='period_closing:close'
AND NOT EXISTS(SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id);

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE r.role_code IN ('admin','gm','finance_mgr') AND p.perm_code='period_closing:reopen'
AND NOT EXISTS(SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id);
