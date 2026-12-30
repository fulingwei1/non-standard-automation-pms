-- AI 文档识别及证据关联（PostgreSQL）

CREATE TABLE IF NOT EXISTS ai_evidence_documents (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL REFERENCES tenants (id),
	doc_type VARCHAR(32) NOT NULL DEFAULT 'UNKNOWN',
	status VARCHAR(32) NOT NULL DEFAULT 'PENDING_REVIEW',
	original_filename VARCHAR(255) NOT NULL,
	mime_type VARCHAR(100),
	file_size_bytes INTEGER NOT NULL DEFAULT 0,
	file_sha256 VARCHAR(64) NOT NULL,
	storage_path VARCHAR(500) NOT NULL,
	uploaded_by INTEGER,
	uploaded_at TIMESTAMP NOT NULL,
	doc_no VARCHAR(100),
	counterparty_name VARCHAR(200),
	amount NUMERIC(14, 2),
	doc_date DATE,
	has_seal_or_signature VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN',
	confidence NUMERIC(5, 4) NOT NULL DEFAULT 0,
	extracted_fields_json TEXT,
	ai_snapshot_json TEXT,
	extractor_provider VARCHAR(64),
	source_text TEXT,
	project_id INTEGER,
	has_conflict BOOLEAN NOT NULL DEFAULT FALSE,
	conflict_codes_json TEXT,
	review_note TEXT,
	reviewed_by INTEGER,
	reviewed_at TIMESTAMP,
	created_at TIMESTAMP NOT NULL,
	updated_at TIMESTAMP NOT NULL,
	CONSTRAINT uq_ai_evidence_tenant_sha256 UNIQUE (tenant_id, file_sha256)
);

CREATE INDEX IF NOT EXISTS ix_ai_evidence_tenant_status ON ai_evidence_documents (tenant_id, status);
CREATE INDEX IF NOT EXISTS ix_ai_evidence_tenant_doc_type ON ai_evidence_documents (tenant_id, doc_type);
CREATE INDEX IF NOT EXISTS ix_ai_evidence_tenant_conflict ON ai_evidence_documents (tenant_id, has_conflict);
CREATE INDEX IF NOT EXISTS ix_ai_evidence_tenant_project ON ai_evidence_documents (tenant_id, project_id);

CREATE TABLE IF NOT EXISTS ai_evidence_links (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL REFERENCES tenants (id),
	document_id INTEGER NOT NULL REFERENCES ai_evidence_documents (id),
	project_id INTEGER,
	target_type VARCHAR(40) NOT NULL,
	target_id INTEGER NOT NULL,
	target_ref VARCHAR(100),
	match_score NUMERIC(5, 4) NOT NULL DEFAULT 0,
	match_reasons_json TEXT,
	link_status VARCHAR(24) NOT NULL DEFAULT 'CANDIDATE',
	confirmed_by INTEGER,
	confirmed_at TIMESTAMP,
	created_at TIMESTAMP NOT NULL,
	updated_at TIMESTAMP NOT NULL,
	CONSTRAINT uq_ai_evidence_link_target UNIQUE (tenant_id, document_id, target_type, target_id)
);

CREATE INDEX IF NOT EXISTS ix_ai_evidence_link_tenant_doc ON ai_evidence_links (tenant_id, document_id);
CREATE INDEX IF NOT EXISTS ix_ai_evidence_link_tenant_target ON ai_evidence_links (tenant_id, target_type, target_id);

CREATE TABLE IF NOT EXISTS ai_evidence_audit_logs (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL REFERENCES tenants (id),
	document_id INTEGER REFERENCES ai_evidence_documents (id),
	actor_id INTEGER,
	event_type VARCHAR(64) NOT NULL,
	field_name VARCHAR(64),
	old_value TEXT,
	new_value TEXT,
	message TEXT NOT NULL,
	detail_json TEXT,
	created_at TIMESTAMP NOT NULL,
	updated_at TIMESTAMP NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_ai_evidence_audit_tenant_created ON ai_evidence_audit_logs (tenant_id, created_at);
CREATE INDEX IF NOT EXISTS ix_ai_evidence_audit_doc ON ai_evidence_audit_logs (tenant_id, document_id);

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'finance:ai_evidence:read','AI证据识别只读','AI_EVIDENCE','READ','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='finance:ai_evidence:read');
INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'finance:ai_evidence:write','AI证据识别写入','AI_EVIDENCE','WRITE','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='finance:ai_evidence:write');
INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'finance:ai_evidence:review','AI证据人工复核','AI_EVIDENCE','REVIEW','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='finance:ai_evidence:review');

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE r.role_code IN ('admin','gm','finance_mgr','FINANCE','FINANCE_MANAGER','FI','GM','ADMIN')
  AND p.perm_code IN ('finance:ai_evidence:read','finance:ai_evidence:write','finance:ai_evidence:review')
  AND NOT EXISTS(SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id);
