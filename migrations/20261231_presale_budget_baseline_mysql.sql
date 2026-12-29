-- 售前估算分项预算基线快照 + 立项预算追溯字段（MySQL）

CREATE TABLE IF NOT EXISTS project_presale_budget_snapshots (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL COMMENT '租户ID',
	snapshot_no VARCHAR(40) NOT NULL COMMENT '快照编号',
	project_id INTEGER NOT NULL COMMENT '项目ID',
	quote_id INTEGER NULL COMMENT '来源报价单ID',
	quote_version_id INTEGER NULL COMMENT '来源报价版本ID',
	flow_id INTEGER NULL COMMENT '售前流程ID',
	ticket_id INTEGER NULL COMMENT '售前工单ID',
	total_amount NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '售前估算总额',
	status VARCHAR(20) NOT NULL DEFAULT 'FROZEN' COMMENT 'FROZEN',
	source_digest VARCHAR(64) NULL COMMENT '核价摘要哈希',
	frozen_by INTEGER NOT NULL COMMENT '冻结人',
	frozen_at DATETIME NOT NULL COMMENT '冻结时间',
	remark TEXT NULL COMMENT '备注',
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	UNIQUE KEY uq_presale_budget_snap_no (tenant_id, snapshot_no),
	UNIQUE KEY uq_presale_budget_snap_project (tenant_id, project_id),
	KEY ix_presale_budget_snap_tenant (tenant_id, project_id),
	KEY ix_presale_budget_snap_quote (tenant_id, quote_id),
	CONSTRAINT fk_presale_snap_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_presale_snap_project FOREIGN KEY (project_id) REFERENCES projects (id),
	CONSTRAINT fk_presale_snap_frozen_by FOREIGN KEY (frozen_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='售前估算分项预算基线快照';

CREATE TABLE IF NOT EXISTS project_presale_budget_snapshot_items (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL COMMENT '租户ID',
	snapshot_id INTEGER NOT NULL COMMENT '快照ID',
	item_no INTEGER NOT NULL COMMENT '行号',
	cost_category VARCHAR(50) NOT NULL COMMENT '成本类别',
	cost_item VARCHAR(200) NOT NULL COMMENT '成本项名称',
	description TEXT NULL COMMENT '说明',
	amount NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '售前估算金额',
	source_kind VARCHAR(20) NULL COMMENT '来源种类',
	source_quote_id INTEGER NULL COMMENT '来源报价单ID',
	remark TEXT NULL COMMENT '备注',
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	UNIQUE KEY uq_presale_budget_snap_item_no (snapshot_id, item_no),
	UNIQUE KEY uq_presale_budget_snap_item_cat (snapshot_id, cost_category),
	KEY ix_presale_budget_snap_item_cat (snapshot_id, cost_category),
	CONSTRAINT fk_presale_snap_item_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_presale_snap_item_snap FOREIGN KEY (snapshot_id) REFERENCES project_presale_budget_snapshots (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='售前估算分项预算快照明细';

SET @db := DATABASE();

SET @sql := (
	SELECT IF(
		COUNT(*) = 0,
		'ALTER TABLE project_budgets ADD COLUMN presale_snapshot_id INTEGER NULL COMMENT ''关联售前估算快照ID''',
		'SELECT 1'
	)
	FROM information_schema.COLUMNS
	WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'project_budgets' AND COLUMN_NAME = 'presale_snapshot_id'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql := (
	SELECT IF(
		COUNT(*) = 0,
		'ALTER TABLE project_budgets ADD COLUMN source_quote_id INTEGER NULL COMMENT ''来源报价单ID''',
		'SELECT 1'
	)
	FROM information_schema.COLUMNS
	WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'project_budgets' AND COLUMN_NAME = 'source_quote_id'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql := (
	SELECT IF(
		COUNT(*) = 0,
		'ALTER TABLE project_budgets ADD COLUMN source_quote_version_id INTEGER NULL COMMENT ''来源报价版本ID''',
		'SELECT 1'
	)
	FROM information_schema.COLUMNS
	WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'project_budgets' AND COLUMN_NAME = 'source_quote_version_id'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql := (
	SELECT IF(
		COUNT(*) = 0,
		'ALTER TABLE project_budgets ADD COLUMN is_initiation_baseline TINYINT(1) NOT NULL DEFAULT 0 COMMENT ''是否立项预算基线''',
		'SELECT 1'
	)
	FROM information_schema.COLUMNS
	WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'project_budgets' AND COLUMN_NAME = 'is_initiation_baseline'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql := (
	SELECT IF(
		COUNT(*) = 0,
		'ALTER TABLE project_budgets ADD COLUMN initiation_locked_at DATETIME NULL COMMENT ''立项基线锁定时间''',
		'SELECT 1'
	)
	FROM information_schema.COLUMNS
	WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'project_budgets' AND COLUMN_NAME = 'initiation_locked_at'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql := (
	SELECT IF(
		COUNT(*) = 0,
		'ALTER TABLE project_budgets ADD COLUMN initiation_locked_by INTEGER NULL COMMENT ''立项基线锁定人''',
		'SELECT 1'
	)
	FROM information_schema.COLUMNS
	WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'project_budgets' AND COLUMN_NAME = 'initiation_locked_by'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql := (
	SELECT IF(
		COUNT(*) = 0,
		'CREATE INDEX idx_budget_presale_snapshot ON project_budgets (presale_snapshot_id)',
		'SELECT 1'
	)
	FROM information_schema.STATISTICS
	WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'project_budgets' AND INDEX_NAME = 'idx_budget_presale_snapshot'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql := (
	SELECT IF(
		COUNT(*) = 0,
		'CREATE INDEX idx_budget_initiation ON project_budgets (project_id, is_initiation_baseline)',
		'SELECT 1'
	)
	FROM information_schema.STATISTICS
	WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'project_budgets' AND INDEX_NAME = 'idx_budget_initiation'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

INSERT INTO api_permissions (tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system)
SELECT NULL, 'budget:read', '查看预算', 'BUDGET', 'VIEW', 'API', 1, 1
FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'budget:read');

INSERT INTO api_permissions (tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system)
SELECT NULL, 'budget:create', '创建预算', 'BUDGET', 'CREATE', 'API', 1, 1
FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'budget:create');

INSERT INTO api_permissions (tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system)
SELECT NULL, 'budget:update', '更新预算', 'BUDGET', 'UPDATE', 'API', 1, 1
FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'budget:update');

INSERT INTO api_permissions (tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system)
SELECT NULL, 'budget:approve', '审批/锁定立项预算', 'BUDGET', 'APPROVE', 'API', 1, 1
FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'budget:approve');

INSERT INTO api_permissions (tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system)
SELECT NULL, 'budget:delete', '删除预算', 'BUDGET', 'DELETE', 'API', 1, 1
FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'budget:delete');

INSERT INTO api_permissions (tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system)
SELECT NULL, 'cost:accounting:read', '成本核算只读', 'COST', 'READ', 'API', 1, 1
FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'cost:accounting:read');
