-- 月度财务关账：会计期间、自检清单、审计日志、总账凭证、跨期红冲

CREATE TABLE IF NOT EXISTS accounting_periods (
	id INTEGER NOT NULL,
	tenant_id INTEGER NOT NULL,
	period VARCHAR(7) NOT NULL,
	status VARCHAR(24) NOT NULL DEFAULT 'OPEN',
	start_date DATE NOT NULL,
	end_date DATE NOT NULL,
	closed_at DATETIME,
	closed_by INTEGER,
	reopen_reason VARCHAR(600),
	reopen_approver_id INTEGER,
	reopen_approved_at DATETIME,
	force_close_note VARCHAR(600),
	revision INTEGER NOT NULL DEFAULT 0,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_accounting_period UNIQUE (tenant_id, period),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(closed_by) REFERENCES users (id),
	FOREIGN KEY(reopen_approver_id) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_accounting_periods_tenant_status
	ON accounting_periods (tenant_id, status);

CREATE TABLE IF NOT EXISTS period_closing_checklist_items (
	id INTEGER NOT NULL,
	tenant_id INTEGER NOT NULL,
	period_id INTEGER NOT NULL,
	category VARCHAR(64) NOT NULL,
	title VARCHAR(200) NOT NULL,
	severity VARCHAR(16) NOT NULL DEFAULT 'WARNING',
	status VARCHAR(16) NOT NULL DEFAULT 'OPEN',
	ref_type VARCHAR(64),
	ref_id INTEGER,
	ref_no VARCHAR(64),
	detail TEXT,
	count INTEGER NOT NULL DEFAULT 0,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(period_id) REFERENCES accounting_periods (id)
);

CREATE INDEX IF NOT EXISTS ix_pc_checklist_period
	ON period_closing_checklist_items (tenant_id, period_id);

CREATE TABLE IF NOT EXISTS period_closing_audit_logs (
	id INTEGER NOT NULL,
	tenant_id INTEGER NOT NULL,
	period_id INTEGER NOT NULL,
	actor_id INTEGER NOT NULL,
	action VARCHAR(48) NOT NULL,
	from_status VARCHAR(24),
	to_status VARCHAR(24),
	reason VARCHAR(600) NOT NULL DEFAULT '',
	request_id VARCHAR(36) NOT NULL,
	payload_digest VARCHAR(64) NOT NULL DEFAULT '',
	approver_id INTEGER,
	approved_at DATETIME,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_pc_audit_request UNIQUE (tenant_id, request_id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(period_id) REFERENCES accounting_periods (id),
	FOREIGN KEY(actor_id) REFERENCES users (id),
	FOREIGN KEY(approver_id) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_pc_audit_period
	ON period_closing_audit_logs (tenant_id, period_id, created_at);

CREATE TABLE IF NOT EXISTS gl_vouchers (
	id INTEGER NOT NULL,
	tenant_id INTEGER NOT NULL,
	period_id INTEGER NOT NULL,
	voucher_no VARCHAR(32) NOT NULL,
	voucher_date DATE NOT NULL,
	source_type VARCHAR(48) NOT NULL,
	summary VARCHAR(200) NOT NULL DEFAULT '',
	total_debit NUMERIC(14, 2) NOT NULL DEFAULT 0,
	total_credit NUMERIC(14, 2) NOT NULL DEFAULT 0,
	is_balanced BOOLEAN NOT NULL DEFAULT 1,
	is_adjustment BOOLEAN NOT NULL DEFAULT 0,
	export_format VARCHAR(24),
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_gl_voucher_no UNIQUE (tenant_id, voucher_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(period_id) REFERENCES accounting_periods (id)
);

CREATE INDEX IF NOT EXISTS ix_gl_vouchers_period
	ON gl_vouchers (tenant_id, period_id);

CREATE TABLE IF NOT EXISTS gl_voucher_lines (
	id INTEGER NOT NULL,
	tenant_id INTEGER NOT NULL,
	voucher_id INTEGER NOT NULL,
	line_no INTEGER NOT NULL,
	account_code VARCHAR(32) NOT NULL,
	account_name VARCHAR(100) NOT NULL,
	summary VARCHAR(200) NOT NULL DEFAULT '',
	debit NUMERIC(14, 2) NOT NULL DEFAULT 0,
	credit NUMERIC(14, 2) NOT NULL DEFAULT 0,
	project_code VARCHAR(32),
	customer_name VARCHAR(100),
	supplier_name VARCHAR(100),
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(voucher_id) REFERENCES gl_vouchers (id)
);

CREATE INDEX IF NOT EXISTS ix_gl_voucher_lines_voucher
	ON gl_voucher_lines (voucher_id);

CREATE TABLE IF NOT EXISTS period_adjustment_entries (
	id INTEGER NOT NULL,
	tenant_id INTEGER NOT NULL,
	closed_period_id INTEGER NOT NULL,
	open_period_id INTEGER NOT NULL,
	voucher_id INTEGER,
	adjustment_type VARCHAR(32) NOT NULL DEFAULT 'RED_REVERSAL',
	reason VARCHAR(600) NOT NULL,
	created_by INTEGER NOT NULL,
	detail TEXT,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(closed_period_id) REFERENCES accounting_periods (id),
	FOREIGN KEY(open_period_id) REFERENCES accounting_periods (id),
	FOREIGN KEY(voucher_id) REFERENCES gl_vouchers (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_pc_adj_tenant_period
	ON period_adjustment_entries (tenant_id, open_period_id);

-- RBAC 权限种子
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'period_closing:read','财务关账查看','period_closing','READ',1,0,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='period_closing:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'period_closing:close','财务关账执行','period_closing','EXECUTE',1,0,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='period_closing:close');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'period_closing:reopen','财务反关账审批','period_closing','APPROVE',1,0,datetime('now'),datetime('now')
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
