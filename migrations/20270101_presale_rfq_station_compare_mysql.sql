-- 售前待询价物料转采购询比价 + 方案工站维度对比（MySQL）
-- 2027-01-01

SET @db := DATABASE();

-- ppf_rfqs 售前来源关联
SET @sql := (
	SELECT IF(
		COUNT(*) = 0,
		'ALTER TABLE ppf_rfqs ADD COLUMN presale_ticket_id INT NULL COMMENT ''售前工单ID''',
		'SELECT 1'
	)
	FROM information_schema.COLUMNS
	WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'ppf_rfqs' AND COLUMN_NAME = 'presale_ticket_id'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql := (
	SELECT IF(
		COUNT(*) = 0,
		'ALTER TABLE ppf_rfqs ADD COLUMN presale_solution_id INT NULL COMMENT ''售前方案ID''',
		'SELECT 1'
	)
	FROM information_schema.COLUMNS
	WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'ppf_rfqs' AND COLUMN_NAME = 'presale_solution_id'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql := (
	SELECT IF(
		COUNT(*) = 0,
		'ALTER TABLE ppf_rfqs ADD COLUMN cost_line_key VARCHAR(120) NULL COMMENT ''核价行稳定键''',
		'SELECT 1'
	)
	FROM information_schema.COLUMNS
	WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'ppf_rfqs' AND COLUMN_NAME = 'cost_line_key'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql := (
	SELECT IF(
		COUNT(*) = 0,
		'ALTER TABLE ppf_rfqs ADD COLUMN source_type VARCHAR(30) NULL COMMENT ''来源类型 PRESALE/PURCHASE''',
		'SELECT 1'
	)
	FROM information_schema.COLUMNS
	WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'ppf_rfqs' AND COLUMN_NAME = 'source_type'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql := (
	SELECT IF(
		COUNT(*) = 0,
		'ALTER TABLE ppf_rfqs ADD COLUMN quote_valid_until DATE NULL COMMENT ''定标报价有效期''',
		'SELECT 1'
	)
	FROM information_schema.COLUMNS
	WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'ppf_rfqs' AND COLUMN_NAME = 'quote_valid_until'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql := (
	SELECT IF(
		COUNT(*) = 0,
		'CREATE INDEX idx_ppf_rfq_presale_ticket ON ppf_rfqs (tenant_id, presale_ticket_id)',
		'SELECT 1'
	)
	FROM information_schema.STATISTICS
	WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'ppf_rfqs' AND INDEX_NAME = 'idx_ppf_rfq_presale_ticket'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql := (
	SELECT IF(
		COUNT(*) = 0,
		'CREATE INDEX idx_ppf_rfq_cost_line ON ppf_rfqs (tenant_id, cost_line_key)',
		'SELECT 1'
	)
	FROM information_schema.STATISTICS
	WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'ppf_rfqs' AND INDEX_NAME = 'idx_ppf_rfq_cost_line'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- ppf_quotes 报价有效期
SET @sql := (
	SELECT IF(
		COUNT(*) = 0,
		'ALTER TABLE ppf_quotes ADD COLUMN valid_until DATE NULL COMMENT ''报价有效期''',
		'SELECT 1'
	)
	FROM information_schema.COLUMNS
	WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'ppf_quotes' AND COLUMN_NAME = 'valid_until'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- 方案成本明细工站/功能单元
SET @sql := (
	SELECT IF(
		COUNT(*) = 0,
		'ALTER TABLE presale_solution_cost ADD COLUMN station_group VARCHAR(100) NULL COMMENT ''工站/功能单元''',
		'SELECT 1'
	)
	FROM information_schema.COLUMNS
	WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'presale_solution_cost' AND COLUMN_NAME = 'station_group'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql := (
	SELECT IF(
		COUNT(*) = 0,
		'CREATE INDEX idx_presale_cost_station ON presale_solution_cost (solution_id, station_group)',
		'SELECT 1'
	)
	FROM information_schema.STATISTICS
	WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'presale_solution_cost' AND INDEX_NAME = 'idx_presale_cost_station'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- RBAC
INSERT INTO api_permissions (tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system)
SELECT NULL, 'presale:rfq:request', '售前发起采购询比价', 'PRESALE', 'CREATE', 'API', 1, 1
FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'presale:rfq:request');

INSERT INTO api_permissions (tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system)
SELECT NULL, 'presale:rfq:read', '查看售前关联询比价进度', 'PRESALE', 'READ', 'API', 1, 1
FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'presale:rfq:read');

INSERT INTO api_permissions (tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system)
SELECT NULL, 'presale:rfq:apply', '将定标报价回填核价行', 'PRESALE', 'UPDATE', 'API', 1, 1
FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'presale:rfq:apply');

INSERT INTO api_permissions (tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system)
SELECT NULL, 'presale:solution:compare', '方案版本对比', 'PRESALE', 'READ', 'API', 1, 1
FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'presale:solution:compare');

INSERT INTO role_api_permissions (role_id, permission_id)
SELECT r.id, p.id FROM roles r, api_permissions p
WHERE r.role_code IN ('admin','ADMIN','gm','GM','sales_mgr','SALES','SALES_DIR','eng','ENG','PM')
  AND p.perm_code IN ('presale:rfq:request','presale:rfq:read','presale:rfq:apply','presale:solution:compare')
  AND NOT EXISTS (SELECT 1 FROM role_api_permissions x WHERE x.role_id = r.id AND x.permission_id = p.id);

INSERT INTO role_api_permissions (role_id, permission_id)
SELECT r.id, p.id FROM roles r, api_permissions p
WHERE r.role_code IN ('purchase','PURCHASE','buyer','BUYER')
  AND p.perm_code IN ('presale:rfq:read','presale:solution:compare')
  AND NOT EXISTS (SELECT 1 FROM role_api_permissions x WHERE x.role_id = r.id AND x.permission_id = p.id);
