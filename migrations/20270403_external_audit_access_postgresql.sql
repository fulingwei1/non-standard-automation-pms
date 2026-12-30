-- 外部中介只读审计授权 + 访问日志 + 权限种子（PostgreSQL）

CREATE TABLE IF NOT EXISTS external_audit_grants (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	grant_no VARCHAR(32) NOT NULL,
	org_name VARCHAR(200) NOT NULL,
	intermediary_type VARCHAR(16) NOT NULL,
	visitor_name VARCHAR(100) NOT NULL,
	visitor_email VARCHAR(200) NOT NULL,
	scopes_json TEXT NOT NULL,
	effective_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	expires_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	mask_level VARCHAR(16) NOT NULL DEFAULT 'STANDARD',
	watermark_template VARCHAR(500),
	status VARCHAR(16) NOT NULL DEFAULT 'ACTIVE',
	token_hash VARCHAR(64) NOT NULL,
	token_prefix VARCHAR(12),
	issued_by INTEGER,
	revoked_at TIMESTAMP WITHOUT TIME ZONE,
	revoked_by INTEGER,
	revoke_reason VARCHAR(500),
	remark VARCHAR(600),
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_eag_tenant_grant_no UNIQUE (tenant_id, grant_no),
	CONSTRAINT uq_eag_token_hash UNIQUE (token_hash),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(issued_by) REFERENCES users (id),
	FOREIGN KEY(revoked_by) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS ix_eag_tenant_status ON external_audit_grants (tenant_id, status);
CREATE INDEX IF NOT EXISTS ix_eag_tenant_expires ON external_audit_grants (tenant_id, expires_at);

CREATE TABLE IF NOT EXISTS external_audit_access_logs (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	grant_id INTEGER,
	grant_no VARCHAR(32),
	org_name VARCHAR(200),
	visitor_name VARCHAR(100),
	action VARCHAR(32) NOT NULL,
	target_module VARCHAR(64),
	target_path VARCHAR(500),
	http_method VARCHAR(16),
	client_ip VARCHAR(64),
	user_agent VARCHAR(500),
	mask_level VARCHAR(16),
	blocked BOOLEAN NOT NULL DEFAULT FALSE,
	block_reason VARCHAR(300),
	detail_json TEXT,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(grant_id) REFERENCES external_audit_grants (id)
);
CREATE INDEX IF NOT EXISTS ix_eal_tenant_created ON external_audit_access_logs (tenant_id, created_at);
CREATE INDEX IF NOT EXISTS ix_eal_tenant_grant ON external_audit_access_logs (tenant_id, grant_id);
CREATE INDEX IF NOT EXISTS ix_eal_tenant_blocked ON external_audit_access_logs (tenant_id, blocked);
CREATE INDEX IF NOT EXISTS ix_eal_tenant_action ON external_audit_access_logs (tenant_id, action);

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'system:external_audit:read','查看外部审计授权','SYSTEM','READ','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='system:external_audit:read');
INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'system:external_audit:write','签发外部审计授权','SYSTEM','WRITE','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='system:external_audit:write');
INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'system:external_audit:revoke','吊销外部审计授权','SYSTEM','REVOKE','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='system:external_audit:revoke');

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE r.role_code IN ('admin','ADMIN','gm','GM','super_admin','SUPER_ADMIN')
  AND p.perm_code IN ('system:external_audit:read','system:external_audit:write','system:external_audit:revoke')
  AND NOT EXISTS(SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id);
