-- 售前同工单多档配置方案（降本/标配/高配）独立核价表 + 选定档位字段（MySQL）

SET @db := DATABASE();

SET @sql := (
	SELECT IF(
		COUNT(*) = 0,
		'ALTER TABLE presale_flows ADD COLUMN selected_tier VARCHAR(32) NULL COMMENT ''选定签约档位编码''',
		'SELECT 1'
	)
	FROM information_schema.COLUMNS
	WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'presale_flows' AND COLUMN_NAME = 'selected_tier'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

CREATE TABLE IF NOT EXISTS presale_flow_config_tiers (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL COMMENT '租户ID',
	flow_id INTEGER NOT NULL COMMENT '售前流程ID',
	tier_code VARCHAR(32) NOT NULL COMMENT '档位编码 basic/standard/premium',
	tier_label VARCHAR(50) NOT NULL COMMENT '档位展示名',
	sort_order INTEGER NOT NULL DEFAULT 0 COMMENT '并排排序',
	is_primary TINYINT(1) NOT NULL DEFAULT 0 COMMENT '主档（克隆源）',
	is_selected TINYINT(1) NOT NULL DEFAULT 0 COMMENT '最终签约档',
	is_active TINYINT(1) NOT NULL DEFAULT 1 COMMENT '是否有效',
	cost_draft_id INTEGER NULL COMMENT '核价草稿报价单ID',
	lead_days INTEGER NULL COMMENT '预计交期天数',
	highlights TEXT NULL COMMENT '客户版核心亮点',
	config_diff TEXT NULL COMMENT '相对主档的配置差异说明',
	cloned_from VARCHAR(32) NULL COMMENT '派生自哪一档',
	estimate JSON NOT NULL COMMENT '完整核价快照',
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	UNIQUE KEY uq_presale_flow_config_tier (tenant_id, flow_id, tier_code),
	KEY idx_presale_flow_config_tiers (tenant_id, flow_id, is_active),
	CONSTRAINT fk_presale_tier_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_presale_tier_flow FOREIGN KEY (flow_id) REFERENCES presale_flows (id),
	CONSTRAINT fk_presale_tier_draft FOREIGN KEY (cost_draft_id) REFERENCES presale_ai_quotation (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='售前多档配置方案核价';

INSERT INTO api_permissions (tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system)
SELECT NULL, 'quote_tier:read', '查看多档配置报价', 'SALES', 'READ', 'API', 1, 1
FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'quote_tier:read');

INSERT INTO api_permissions (tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system)
SELECT NULL, 'quote_tier:manage', '维护多档配置报价', 'SALES', 'EDIT', 'API', 1, 1
FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'quote_tier:manage');

INSERT INTO api_permissions (tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system)
SELECT NULL, 'quote_tier:export', '导出客户版多档对比PDF', 'SALES', 'EXPORT', 'API', 1, 1
FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'quote_tier:export');

INSERT INTO api_permissions (tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system)
SELECT NULL, 'quote_tier:export_internal', '导出内部评审版多档对比PDF', 'SALES', 'EXPORT', 'API', 1, 1
FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'quote_tier:export_internal');

INSERT INTO role_api_permissions(role_id, permission_id)
SELECT r.id, p.id FROM roles r, api_permissions p
WHERE r.role_code IN ('admin','gm','sales_mgr','ADMIN','GM','SALES_DIR','SALES')
  AND p.perm_code IN ('quote_tier:read','quote_tier:manage','quote_tier:export')
  AND NOT EXISTS(SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id);

INSERT INTO role_api_permissions(role_id, permission_id)
SELECT r.id, p.id FROM roles r, api_permissions p
WHERE r.role_code IN ('admin','gm','finance_mgr','ADMIN','GM','SALES_DIR','PMO_DIR')
  AND p.perm_code = 'quote_tier:export_internal'
  AND NOT EXISTS(SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id);
