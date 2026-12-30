-- 售前五件套：技术协议 / 商务合同草稿 / 商务红线配置（SQLite）

CREATE TABLE IF NOT EXISTS presale_technical_agreements (
	id INTEGER NOT NULL,
	tenant_id INTEGER NOT NULL,
	opportunity_id INTEGER NOT NULL,
	ticket_id INTEGER,
	flow_id INTEGER,
	requirement_freeze_id INTEGER,
	proposal_id INTEGER,
	solution_version VARCHAR(40),
	version_no INTEGER NOT NULL DEFAULT 1,
	status VARCHAR(32) NOT NULL DEFAULT 'DRAFT',
	title VARCHAR(200) NOT NULL,
	content JSON NOT NULL,
	source_snapshot JSON NOT NULL,
	source_hash VARCHAR(64) NOT NULL,
	sync_status VARCHAR(32) NOT NULL DEFAULT 'IN_SYNC',
	out_of_sync_reasons JSON,
	acceptance_synced_at DATETIME,
	acceptance_sync_ref JSON,
	created_by INTEGER,
	finalized_by INTEGER,
	finalized_at DATETIME,
	is_active BOOLEAN NOT NULL DEFAULT 1,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(opportunity_id) REFERENCES opportunities (id),
	FOREIGN KEY(ticket_id) REFERENCES presale_support_ticket (id),
	FOREIGN KEY(flow_id) REFERENCES presale_flows (id),
	FOREIGN KEY(requirement_freeze_id) REFERENCES requirement_freezes (id),
	FOREIGN KEY(proposal_id) REFERENCES presale_solution (id),
	FOREIGN KEY(created_by) REFERENCES users (id),
	FOREIGN KEY(finalized_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS idx_presale_tech_agree_opp
	ON presale_technical_agreements (tenant_id, opportunity_id, is_active);
CREATE INDEX IF NOT EXISTS idx_presale_tech_agree_status
	ON presale_technical_agreements (tenant_id, status);

CREATE TABLE IF NOT EXISTS presale_contract_drafts (
	id INTEGER NOT NULL,
	tenant_id INTEGER NOT NULL,
	opportunity_id INTEGER NOT NULL,
	quote_id INTEGER NOT NULL,
	quote_version_id INTEGER,
	selected_tier VARCHAR(32),
	technical_agreement_id INTEGER,
	contract_template_id INTEGER,
	formal_contract_id INTEGER,
	version_no INTEGER NOT NULL DEFAULT 1,
	status VARCHAR(32) NOT NULL DEFAULT 'DRAFT',
	title VARCHAR(200) NOT NULL,
	content JSON NOT NULL,
	payment_plan JSON NOT NULL,
	redline_deviations JSON NOT NULL,
	has_blocking_deviation BOOLEAN NOT NULL DEFAULT 0,
	source_snapshot JSON NOT NULL,
	source_hash VARCHAR(64) NOT NULL,
	sync_status VARCHAR(32) NOT NULL DEFAULT 'IN_SYNC',
	out_of_sync_reasons JSON,
	total_amount NUMERIC(14, 2),
	tax_rate NUMERIC(8, 4),
	gross_margin NUMERIC(8, 4),
	created_by INTEGER,
	converted_by INTEGER,
	converted_at DATETIME,
	is_active BOOLEAN NOT NULL DEFAULT 1,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(opportunity_id) REFERENCES opportunities (id),
	FOREIGN KEY(quote_id) REFERENCES quotes (id),
	FOREIGN KEY(quote_version_id) REFERENCES quote_versions (id),
	FOREIGN KEY(technical_agreement_id) REFERENCES presale_technical_agreements (id),
	FOREIGN KEY(contract_template_id) REFERENCES contract_templates (id),
	FOREIGN KEY(formal_contract_id) REFERENCES contracts (id),
	FOREIGN KEY(created_by) REFERENCES users (id),
	FOREIGN KEY(converted_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS idx_presale_contract_draft_opp
	ON presale_contract_drafts (tenant_id, opportunity_id, is_active);
CREATE INDEX IF NOT EXISTS idx_presale_contract_draft_quote
	ON presale_contract_drafts (tenant_id, quote_id);

CREATE TABLE IF NOT EXISTS presale_commercial_redline_configs (
	id INTEGER NOT NULL,
	tenant_id INTEGER NOT NULL,
	min_advance_ratio NUMERIC(8, 4) NOT NULL DEFAULT 30,
	min_pre_ship_collected_ratio NUMERIC(8, 4) NOT NULL DEFAULT 70,
	max_warranty_retention_ratio NUMERIC(8, 4) NOT NULL DEFAULT 10,
	max_warranty_months INTEGER NOT NULL DEFAULT 12,
	min_gross_margin NUMERIC(8, 4) NOT NULL DEFAULT 15,
	max_penalty_ratio NUMERIC(8, 4) NOT NULL DEFAULT 20,
	is_active BOOLEAN NOT NULL DEFAULT 1,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_presale_commercial_redline_tenant UNIQUE (tenant_id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id)
);

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'presale:agreement:read','查看售前技术协议','PRESALE','READ',1,1,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='presale:agreement:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'presale:agreement:write','拟定/编辑售前技术协议','PRESALE','EDIT',1,1,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='presale:agreement:write');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'presale:agreement:approve','评审/定稿售前技术协议','PRESALE','APPROVE',1,1,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='presale:agreement:approve');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'presale:contract_draft:read','查看售前商务合同草稿','PRESALE','READ',1,1,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='presale:contract_draft:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'presale:contract_draft:write','拟定/编辑售前商务合同草稿','PRESALE','EDIT',1,1,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='presale:contract_draft:write');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'presale:contract_draft:approve','审批/转正式售前商务合同','PRESALE','APPROVE',1,1,datetime('now'),datetime('now')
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
