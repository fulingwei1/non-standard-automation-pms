-- 售前五件套：技术协议 / 商务合同草稿 / 商务红线配置（PostgreSQL）

CREATE TABLE IF NOT EXISTS presale_technical_agreements (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL REFERENCES tenants (id),
	opportunity_id INTEGER NOT NULL REFERENCES opportunities (id),
	ticket_id INTEGER REFERENCES presale_support_ticket (id),
	flow_id INTEGER REFERENCES presale_flows (id),
	requirement_freeze_id INTEGER REFERENCES requirement_freezes (id),
	proposal_id INTEGER REFERENCES presale_solution (id),
	solution_version VARCHAR(40),
	version_no INTEGER NOT NULL DEFAULT 1,
	status VARCHAR(32) NOT NULL DEFAULT 'DRAFT',
	title VARCHAR(200) NOT NULL,
	content JSON NOT NULL DEFAULT '{}',
	source_snapshot JSON NOT NULL DEFAULT '{}',
	source_hash VARCHAR(64) NOT NULL,
	sync_status VARCHAR(32) NOT NULL DEFAULT 'IN_SYNC',
	out_of_sync_reasons JSON,
	acceptance_synced_at TIMESTAMP,
	acceptance_sync_ref JSON,
	created_by INTEGER REFERENCES users (id),
	finalized_by INTEGER REFERENCES users (id),
	finalized_at TIMESTAMP,
	is_active BOOLEAN NOT NULL DEFAULT TRUE,
	created_at TIMESTAMP NOT NULL,
	updated_at TIMESTAMP NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_presale_tech_agree_opp
	ON presale_technical_agreements (tenant_id, opportunity_id, is_active);
CREATE INDEX IF NOT EXISTS idx_presale_tech_agree_status
	ON presale_technical_agreements (tenant_id, status);

CREATE TABLE IF NOT EXISTS presale_contract_drafts (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL REFERENCES tenants (id),
	opportunity_id INTEGER NOT NULL REFERENCES opportunities (id),
	quote_id INTEGER NOT NULL REFERENCES quotes (id),
	quote_version_id INTEGER REFERENCES quote_versions (id),
	selected_tier VARCHAR(32),
	technical_agreement_id INTEGER REFERENCES presale_technical_agreements (id),
	contract_template_id INTEGER REFERENCES contract_templates (id),
	formal_contract_id INTEGER REFERENCES contracts (id),
	version_no INTEGER NOT NULL DEFAULT 1,
	status VARCHAR(32) NOT NULL DEFAULT 'DRAFT',
	title VARCHAR(200) NOT NULL,
	content JSON NOT NULL DEFAULT '{}',
	payment_plan JSON NOT NULL DEFAULT '[]',
	redline_deviations JSON NOT NULL DEFAULT '[]',
	has_blocking_deviation BOOLEAN NOT NULL DEFAULT FALSE,
	source_snapshot JSON NOT NULL DEFAULT '{}',
	source_hash VARCHAR(64) NOT NULL,
	sync_status VARCHAR(32) NOT NULL DEFAULT 'IN_SYNC',
	out_of_sync_reasons JSON,
	total_amount NUMERIC(14, 2),
	tax_rate NUMERIC(8, 4),
	gross_margin NUMERIC(8, 4),
	created_by INTEGER REFERENCES users (id),
	converted_by INTEGER REFERENCES users (id),
	converted_at TIMESTAMP,
	is_active BOOLEAN NOT NULL DEFAULT TRUE,
	created_at TIMESTAMP NOT NULL,
	updated_at TIMESTAMP NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_presale_contract_draft_opp
	ON presale_contract_drafts (tenant_id, opportunity_id, is_active);
CREATE INDEX IF NOT EXISTS idx_presale_contract_draft_quote
	ON presale_contract_drafts (tenant_id, quote_id);

CREATE TABLE IF NOT EXISTS presale_commercial_redline_configs (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL REFERENCES tenants (id),
	min_advance_ratio NUMERIC(8, 4) NOT NULL DEFAULT 30,
	min_pre_ship_collected_ratio NUMERIC(8, 4) NOT NULL DEFAULT 70,
	max_warranty_retention_ratio NUMERIC(8, 4) NOT NULL DEFAULT 10,
	max_warranty_months INTEGER NOT NULL DEFAULT 12,
	min_gross_margin NUMERIC(8, 4) NOT NULL DEFAULT 15,
	max_penalty_ratio NUMERIC(8, 4) NOT NULL DEFAULT 20,
	is_active BOOLEAN NOT NULL DEFAULT TRUE,
	created_at TIMESTAMP NOT NULL,
	updated_at TIMESTAMP NOT NULL,
	CONSTRAINT uq_presale_commercial_redline_tenant UNIQUE (tenant_id)
);

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'presale:agreement:read','查看售前技术协议','PRESALE','READ','API',TRUE,TRUE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='presale:agreement:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'presale:agreement:write','拟定/编辑售前技术协议','PRESALE','EDIT','API',TRUE,TRUE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='presale:agreement:write');

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'presale:agreement:approve','评审/定稿售前技术协议','PRESALE','APPROVE','API',TRUE,TRUE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='presale:agreement:approve');

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'presale:contract_draft:read','查看售前商务合同草稿','PRESALE','READ','API',TRUE,TRUE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='presale:contract_draft:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'presale:contract_draft:write','拟定/编辑售前商务合同草稿','PRESALE','EDIT','API',TRUE,TRUE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='presale:contract_draft:write');

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'presale:contract_draft:approve','审批/转正式售前商务合同','PRESALE','APPROVE','API',TRUE,TRUE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='presale:contract_draft:approve');

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE r.role_code IN ('admin','gm','sales_mgr','ADMIN','GM','SALES_DIR','SALES','PM')
  AND p.perm_code IN (
    'presale:agreement:read','presale:agreement:write',
    'presale:contract_draft:read','presale:contract_draft:write'
  )
  AND NOT EXISTS(SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id);

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE r.role_code IN ('admin','gm','ADMIN','GM','SALES_DIR','PMO_DIR')
  AND p.perm_code IN ('presale:agreement:approve','presale:contract_draft:approve')
  AND NOT EXISTS(SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id);
