-- AI 文档识别及证据关联（MySQL）

CREATE TABLE IF NOT EXISTS ai_evidence_documents (
	id INT NOT NULL AUTO_INCREMENT,
	tenant_id INT NOT NULL COMMENT '租户ID',
	doc_type VARCHAR(32) NOT NULL DEFAULT 'UNKNOWN' COMMENT '单据类型',
	status VARCHAR(32) NOT NULL DEFAULT 'PENDING_REVIEW' COMMENT '状态',
	original_filename VARCHAR(255) NOT NULL COMMENT '原始文件名',
	mime_type VARCHAR(100) NULL COMMENT 'MIME类型',
	file_size_bytes INT NOT NULL DEFAULT 0 COMMENT '文件字节数',
	file_sha256 VARCHAR(64) NOT NULL COMMENT 'SHA-256',
	storage_path VARCHAR(500) NOT NULL COMMENT '存储相对路径',
	uploaded_by INT NULL COMMENT '上传人',
	uploaded_at DATETIME NOT NULL COMMENT '上传时间',
	doc_no VARCHAR(100) NULL COMMENT '单据号',
	counterparty_name VARCHAR(200) NULL COMMENT '对方主体',
	amount DECIMAL(14, 2) NULL COMMENT '金额',
	doc_date DATE NULL COMMENT '单据日期',
	has_seal_or_signature VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN' COMMENT '盖章签字',
	confidence DECIMAL(5, 4) NOT NULL DEFAULT 0.0000 COMMENT '置信度',
	extracted_fields_json TEXT NULL COMMENT '抽取明细JSON',
	ai_snapshot_json TEXT NULL COMMENT 'AI快照JSON',
	extractor_provider VARCHAR(64) NULL COMMENT '抽取器',
	source_text TEXT NULL COMMENT '原文快照',
	project_id INT NULL COMMENT '项目ID',
	has_conflict TINYINT(1) NOT NULL DEFAULT 0 COMMENT '是否红灯',
	conflict_codes_json TEXT NULL COMMENT '红灯码JSON',
	review_note TEXT NULL COMMENT '复核说明',
	reviewed_by INT NULL,
	reviewed_at DATETIME NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	UNIQUE KEY uq_ai_evidence_tenant_sha256 (tenant_id, file_sha256),
	KEY ix_ai_evidence_tenant_status (tenant_id, status),
	KEY ix_ai_evidence_tenant_doc_type (tenant_id, doc_type),
	KEY ix_ai_evidence_tenant_conflict (tenant_id, has_conflict),
	KEY ix_ai_evidence_tenant_project (tenant_id, project_id),
	CONSTRAINT fk_ai_evidence_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='AI证据原件与抽取结果';

CREATE TABLE IF NOT EXISTS ai_evidence_links (
	id INT NOT NULL AUTO_INCREMENT,
	tenant_id INT NOT NULL,
	document_id INT NOT NULL,
	project_id INT NULL,
	target_type VARCHAR(40) NOT NULL,
	target_id INT NOT NULL,
	target_ref VARCHAR(100) NULL,
	match_score DECIMAL(5, 4) NOT NULL DEFAULT 0.0000,
	match_reasons_json TEXT NULL,
	link_status VARCHAR(24) NOT NULL DEFAULT 'CANDIDATE',
	confirmed_by INT NULL,
	confirmed_at DATETIME NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	UNIQUE KEY uq_ai_evidence_link_target (tenant_id, document_id, target_type, target_id),
	KEY ix_ai_evidence_link_tenant_doc (tenant_id, document_id),
	KEY ix_ai_evidence_link_tenant_target (tenant_id, target_type, target_id),
	CONSTRAINT fk_ai_evidence_link_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_ai_evidence_link_doc FOREIGN KEY (document_id) REFERENCES ai_evidence_documents (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='AI证据业务关联';

CREATE TABLE IF NOT EXISTS ai_evidence_audit_logs (
	id INT NOT NULL AUTO_INCREMENT,
	tenant_id INT NOT NULL,
	document_id INT NULL,
	actor_id INT NULL,
	event_type VARCHAR(64) NOT NULL,
	field_name VARCHAR(64) NULL,
	old_value TEXT NULL,
	new_value TEXT NULL,
	message TEXT NOT NULL,
	detail_json TEXT NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	KEY ix_ai_evidence_audit_tenant_created (tenant_id, created_at),
	KEY ix_ai_evidence_audit_doc (tenant_id, document_id),
	CONSTRAINT fk_ai_evidence_audit_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_ai_evidence_audit_doc FOREIGN KEY (document_id) REFERENCES ai_evidence_documents (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='AI证据审计日志';

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'finance:ai_evidence:read','AI证据识别只读','AI_EVIDENCE','READ',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='finance:ai_evidence:read');
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'finance:ai_evidence:write','AI证据识别写入','AI_EVIDENCE','WRITE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='finance:ai_evidence:write');
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'finance:ai_evidence:review','AI证据人工复核','AI_EVIDENCE','REVIEW',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='finance:ai_evidence:review');

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE r.role_code IN ('admin','gm','finance_mgr','FINANCE','FINANCE_MANAGER','FI','GM','ADMIN')
  AND p.perm_code IN ('finance:ai_evidence:read','finance:ai_evidence:write','finance:ai_evidence:review')
  AND NOT EXISTS(SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id);
