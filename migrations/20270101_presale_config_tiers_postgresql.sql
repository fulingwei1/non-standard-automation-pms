-- 售前同工单多档配置方案（降本/标配/高配）独立核价表 + 选定档位字段（PostgreSQL）

ALTER TABLE presale_flows ADD COLUMN IF NOT EXISTS selected_tier VARCHAR(32);

CREATE TABLE IF NOT EXISTS presale_flow_config_tiers (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL REFERENCES tenants (id),
	flow_id INTEGER NOT NULL REFERENCES presale_flows (id),
	tier_code VARCHAR(32) NOT NULL,
	tier_label VARCHAR(50) NOT NULL,
	sort_order INTEGER NOT NULL DEFAULT 0,
	is_primary BOOLEAN NOT NULL DEFAULT FALSE,
	is_selected BOOLEAN NOT NULL DEFAULT FALSE,
	is_active BOOLEAN NOT NULL DEFAULT TRUE,
	cost_draft_id INTEGER REFERENCES presale_ai_quotation (id),
	lead_days INTEGER,
	highlights TEXT,
	config_diff TEXT,
	cloned_from VARCHAR(32),
	estimate JSON NOT NULL DEFAULT '{}',
	created_at TIMESTAMP NOT NULL,
	updated_at TIMESTAMP NOT NULL,
	CONSTRAINT uq_presale_flow_config_tier UNIQUE (tenant_id, flow_id, tier_code)
);

CREATE INDEX IF NOT EXISTS idx_presale_flow_config_tiers
	ON presale_flow_config_tiers (tenant_id, flow_id, is_active);

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'quote_tier:read','查看多档配置报价','SALES','READ','API',TRUE,TRUE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='quote_tier:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'quote_tier:manage','维护多档配置报价','SALES','EDIT','API',TRUE,TRUE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='quote_tier:manage');

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'quote_tier:export','导出客户版多档对比PDF','SALES','EXPORT','API',TRUE,TRUE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='quote_tier:export');

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'quote_tier:export_internal','导出内部评审版多档对比PDF','SALES','EXPORT','API',TRUE,TRUE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='quote_tier:export_internal');

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE r.role_code IN ('admin','gm','sales_mgr','ADMIN','GM','SALES_DIR','SALES')
  AND p.perm_code IN ('quote_tier:read','quote_tier:manage','quote_tier:export')
  AND NOT EXISTS(SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id);

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE r.role_code IN ('admin','gm','finance_mgr','ADMIN','GM','SALES_DIR','PMO_DIR')
  AND p.perm_code='quote_tier:export_internal'
  AND NOT EXISTS(SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id);
