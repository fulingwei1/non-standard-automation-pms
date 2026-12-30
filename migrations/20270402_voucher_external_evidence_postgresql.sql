-- 财务凭证 ↔ 外部原始证据勾稽台账 + 权限种子（PostgreSQL）

CREATE TABLE IF NOT EXISTS voucher_external_evidences (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	evidence_no VARCHAR(50) NOT NULL,
	evidence_type VARCHAR(32) NOT NULL,
	external_ref_no VARCHAR(100) NOT NULL,
	counterparty_name VARCHAR(200),
	amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	evidence_date DATE NOT NULL,
	period VARCHAR(7),
	project_id INTEGER,
	project_code VARCHAR(32),
	source_system VARCHAR(32) NOT NULL DEFAULT 'MANUAL',
	source_ref_table VARCHAR(64),
	source_ref_id INTEGER,
	attachment_url VARCHAR(500),
	attachment_no VARCHAR(100),
	meta_json TEXT,
	remark TEXT,
	created_by INTEGER,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_vee_evidence_no UNIQUE (tenant_id, evidence_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(project_id) REFERENCES projects (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS ix_vee_tenant_type ON voucher_external_evidences (tenant_id, evidence_type);
CREATE INDEX IF NOT EXISTS ix_vee_tenant_ref ON voucher_external_evidences (tenant_id, external_ref_no);
CREATE INDEX IF NOT EXISTS ix_vee_tenant_period ON voucher_external_evidences (tenant_id, period);

CREATE TABLE IF NOT EXISTS voucher_evidence_matches (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	match_no VARCHAR(50) NOT NULL,
	period VARCHAR(7) NOT NULL,
	gl_voucher_id INTEGER,
	voucher_no VARCHAR(50) NOT NULL,
	voucher_type VARCHAR(32) NOT NULL,
	voucher_date DATE NOT NULL,
	voucher_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	voucher_counterparty VARCHAR(200),
	project_id INTEGER,
	project_code VARCHAR(32),
	evidence_id INTEGER,
	evidence_ids_json TEXT,
	red_flag_types_json TEXT,
	primary_red_flag VARCHAR(40),
	amount_variance NUMERIC(14, 2) NOT NULL DEFAULT 0,
	status VARCHAR(24) NOT NULL DEFAULT 'OPEN',
	resolution_action VARCHAR(32),
	resolution_note TEXT,
	resolved_by INTEGER,
	resolved_at TIMESTAMP WITHOUT TIME ZONE,
	audit_log_json TEXT,
	matched_at TIMESTAMP WITHOUT TIME ZONE,
	created_by INTEGER,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_vem_match_no UNIQUE (tenant_id, match_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(gl_voucher_id) REFERENCES gl_vouchers (id),
	FOREIGN KEY(project_id) REFERENCES projects (id),
	FOREIGN KEY(evidence_id) REFERENCES voucher_external_evidences (id),
	FOREIGN KEY(resolved_by) REFERENCES users (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS ix_vem_tenant_status ON voucher_evidence_matches (tenant_id, status);
CREATE INDEX IF NOT EXISTS ix_vem_tenant_period ON voucher_evidence_matches (tenant_id, period);
CREATE INDEX IF NOT EXISTS ix_vem_tenant_flag ON voucher_evidence_matches (tenant_id, primary_red_flag);
CREATE INDEX IF NOT EXISTS ix_vem_tenant_voucher ON voucher_evidence_matches (tenant_id, voucher_no);
CREATE INDEX IF NOT EXISTS ix_vem_tenant_evidence ON voucher_evidence_matches (tenant_id, evidence_id);

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'finance:voucher_evidence:read','查看凭证外部证据勾稽','FINANCE','VIEW','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='finance:voucher_evidence:read');
INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'finance:voucher_evidence:write','维护凭证外部证据与勾稽','FINANCE','EDIT','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='finance:voucher_evidence:write');
INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'finance:voucher_evidence:verify','核销/补证/转整改凭证证据红灯','FINANCE','APPROVE','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='finance:voucher_evidence:verify');

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE r.role_code IN ('admin','gm','finance_mgr','FINANCE','FINANCE_MANAGER','ADMIN','GM')
  AND p.perm_code IN (
    'finance:voucher_evidence:read',
    'finance:voucher_evidence:write',
    'finance:voucher_evidence:verify'
  )
  AND NOT EXISTS(SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id);
