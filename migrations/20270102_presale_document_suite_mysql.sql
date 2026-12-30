-- 售前五件套：技术协议 / 商务合同草稿 / 商务红线配置（MySQL）

CREATE TABLE IF NOT EXISTS presale_technical_agreements (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL COMMENT '租户ID',
	opportunity_id INTEGER NOT NULL COMMENT '商机ID',
	ticket_id INTEGER NULL COMMENT '售前工单ID',
	flow_id INTEGER NULL COMMENT '售前流程ID',
	requirement_freeze_id INTEGER NULL COMMENT '需求冻结ID',
	proposal_id INTEGER NULL COMMENT '技术方案ID',
	solution_version VARCHAR(40) NULL COMMENT '方案版本号',
	version_no INTEGER NOT NULL DEFAULT 1 COMMENT '协议版本号',
	status VARCHAR(32) NOT NULL DEFAULT 'DRAFT' COMMENT '状态',
	title VARCHAR(200) NOT NULL COMMENT '协议标题',
	content JSON NOT NULL COMMENT '结构化条款内容',
	source_snapshot JSON NOT NULL COMMENT '上游来源快照',
	source_hash VARCHAR(64) NOT NULL COMMENT '上游版本哈希',
	sync_status VARCHAR(32) NOT NULL DEFAULT 'IN_SYNC' COMMENT '同步状态',
	out_of_sync_reasons JSON NULL COMMENT '失步原因',
	acceptance_synced_at DATETIME NULL COMMENT '验收基线回写时间',
	acceptance_sync_ref JSON NULL COMMENT '验收基线回写引用',
	created_by INTEGER NULL,
	finalized_by INTEGER NULL,
	finalized_at DATETIME NULL,
	is_active TINYINT(1) NOT NULL DEFAULT 1,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	KEY idx_presale_tech_agree_opp (tenant_id, opportunity_id, is_active),
	KEY idx_presale_tech_agree_status (tenant_id, status),
	CONSTRAINT fk_pta_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_pta_opp FOREIGN KEY (opportunity_id) REFERENCES opportunities (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='售前技术协议草稿与版本';

CREATE TABLE IF NOT EXISTS presale_contract_drafts (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL COMMENT '租户ID',
	opportunity_id INTEGER NOT NULL COMMENT '商机ID',
	quote_id INTEGER NOT NULL COMMENT '报价单ID',
	quote_version_id INTEGER NULL COMMENT '报价版本ID',
	selected_tier VARCHAR(32) NULL COMMENT '选定档位',
	technical_agreement_id INTEGER NULL COMMENT '技术协议ID',
	contract_template_id INTEGER NULL COMMENT '合同模板ID',
	formal_contract_id INTEGER NULL COMMENT '正式合同ID',
	version_no INTEGER NOT NULL DEFAULT 1 COMMENT '草稿版本号',
	status VARCHAR(32) NOT NULL DEFAULT 'DRAFT' COMMENT '状态',
	title VARCHAR(200) NOT NULL COMMENT '合同草稿标题',
	content JSON NOT NULL COMMENT '结构化合同内容',
	payment_plan JSON NOT NULL COMMENT '付款里程碑',
	redline_deviations JSON NOT NULL COMMENT '红线偏离项',
	has_blocking_deviation TINYINT(1) NOT NULL DEFAULT 0 COMMENT '是否需特批',
	source_snapshot JSON NOT NULL COMMENT '上游来源快照',
	source_hash VARCHAR(64) NOT NULL COMMENT '上游版本哈希',
	sync_status VARCHAR(32) NOT NULL DEFAULT 'IN_SYNC' COMMENT '同步状态',
	out_of_sync_reasons JSON NULL COMMENT '失步原因',
	total_amount DECIMAL(14, 2) NULL COMMENT '含税总价',
	tax_rate DECIMAL(8, 4) NULL COMMENT '税率',
	gross_margin DECIMAL(8, 4) NULL COMMENT '毛利率%',
	created_by INTEGER NULL,
	converted_by INTEGER NULL,
	converted_at DATETIME NULL,
	is_active TINYINT(1) NOT NULL DEFAULT 1,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	KEY idx_presale_contract_draft_opp (tenant_id, opportunity_id, is_active),
	KEY idx_presale_contract_draft_quote (tenant_id, quote_id),
	CONSTRAINT fk_pcd_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_pcd_opp FOREIGN KEY (opportunity_id) REFERENCES opportunities (id),
	CONSTRAINT fk_pcd_quote FOREIGN KEY (quote_id) REFERENCES quotes (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='售前商务合同自动拟定草稿';

CREATE TABLE IF NOT EXISTS presale_commercial_redline_configs (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL COMMENT '租户ID',
	min_advance_ratio DECIMAL(8, 4) NOT NULL DEFAULT 30 COMMENT '预付款最低比例%',
	min_pre_ship_collected_ratio DECIMAL(8, 4) NOT NULL DEFAULT 70 COMMENT '发货前累计收款最低比例%',
	max_warranty_retention_ratio DECIMAL(8, 4) NOT NULL DEFAULT 10 COMMENT '质保金上限比例%',
	max_warranty_months INTEGER NOT NULL DEFAULT 12 COMMENT '质保期上限月数',
	min_gross_margin DECIMAL(8, 4) NOT NULL DEFAULT 15 COMMENT '毛利率红线%',
	max_penalty_ratio DECIMAL(8, 4) NOT NULL DEFAULT 20 COMMENT '违约金上限比例%',
	is_active TINYINT(1) NOT NULL DEFAULT 1,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	UNIQUE KEY uq_presale_commercial_redline_tenant (tenant_id),
	CONSTRAINT fk_pcrc_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='售前商务合同红线配置';

INSERT INTO api_permissions (tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system)
SELECT NULL, 'presale:agreement:read', '查看售前技术协议', 'PRESALE', 'READ', 'API', 1, 1
FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'presale:agreement:read');

INSERT INTO api_permissions (tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system)
SELECT NULL, 'presale:agreement:write', '拟定/编辑售前技术协议', 'PRESALE', 'EDIT', 'API', 1, 1
FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'presale:agreement:write');

INSERT INTO api_permissions (tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system)
SELECT NULL, 'presale:agreement:approve', '评审/定稿售前技术协议', 'PRESALE', 'APPROVE', 'API', 1, 1
FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'presale:agreement:approve');

INSERT INTO api_permissions (tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system)
SELECT NULL, 'presale:contract_draft:read', '查看售前商务合同草稿', 'PRESALE', 'READ', 'API', 1, 1
FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'presale:contract_draft:read');

INSERT INTO api_permissions (tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system)
SELECT NULL, 'presale:contract_draft:write', '拟定/编辑售前商务合同草稿', 'PRESALE', 'EDIT', 'API', 1, 1
FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'presale:contract_draft:write');

INSERT INTO api_permissions (tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system)
SELECT NULL, 'presale:contract_draft:approve', '审批/转正式售前商务合同', 'PRESALE', 'APPROVE', 'API', 1, 1
FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'presale:contract_draft:approve');

INSERT INTO role_api_permissions(role_id, permission_id)
SELECT r.id, p.id FROM roles r, api_permissions p
WHERE r.role_code IN ('admin','gm','sales_mgr','ADMIN','GM','SALES_DIR','SALES','PM')
  AND p.perm_code IN (
    'presale:agreement:read','presale:agreement:write',
    'presale:contract_draft:read','presale:contract_draft:write'
  )
  AND NOT EXISTS(SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id);

INSERT INTO role_api_permissions(role_id, permission_id)
SELECT r.id, p.id FROM roles r, api_permissions p
WHERE r.role_code IN ('admin','gm','ADMIN','GM','SALES_DIR','PMO_DIR')
  AND p.perm_code IN ('presale:agreement:approve','presale:contract_draft:approve')
  AND NOT EXISTS(SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id);
