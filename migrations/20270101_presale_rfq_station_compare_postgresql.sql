-- 售前待询价物料转采购询比价 + 方案工站维度对比（PostgreSQL）
-- 2027-01-01

ALTER TABLE ppf_rfqs ADD COLUMN IF NOT EXISTS presale_ticket_id INTEGER;
ALTER TABLE ppf_rfqs ADD COLUMN IF NOT EXISTS presale_solution_id INTEGER;
ALTER TABLE ppf_rfqs ADD COLUMN IF NOT EXISTS cost_line_key VARCHAR(120);
ALTER TABLE ppf_rfqs ADD COLUMN IF NOT EXISTS source_type VARCHAR(30);
ALTER TABLE ppf_rfqs ADD COLUMN IF NOT EXISTS quote_valid_until DATE;

CREATE INDEX IF NOT EXISTS idx_ppf_rfq_presale_ticket
    ON ppf_rfqs (tenant_id, presale_ticket_id);
CREATE INDEX IF NOT EXISTS idx_ppf_rfq_cost_line
    ON ppf_rfqs (tenant_id, cost_line_key);

ALTER TABLE ppf_quotes ADD COLUMN IF NOT EXISTS valid_until DATE;

ALTER TABLE presale_solution_cost ADD COLUMN IF NOT EXISTS station_group VARCHAR(100);

CREATE INDEX IF NOT EXISTS idx_presale_cost_station
    ON presale_solution_cost (solution_id, station_group);

INSERT INTO api_permissions (tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system, created_at, updated_at)
SELECT NULL, 'presale:rfq:request', '售前发起采购询比价', 'PRESALE', 'CREATE', 'API', TRUE, TRUE, NOW(), NOW()
WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'presale:rfq:request');

INSERT INTO api_permissions (tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system, created_at, updated_at)
SELECT NULL, 'presale:rfq:read', '查看售前关联询比价进度', 'PRESALE', 'READ', 'API', TRUE, TRUE, NOW(), NOW()
WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'presale:rfq:read');

INSERT INTO api_permissions (tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system, created_at, updated_at)
SELECT NULL, 'presale:rfq:apply', '将定标报价回填核价行', 'PRESALE', 'UPDATE', 'API', TRUE, TRUE, NOW(), NOW()
WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'presale:rfq:apply');

INSERT INTO api_permissions (tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system, created_at, updated_at)
SELECT NULL, 'presale:solution:compare', '方案版本对比', 'PRESALE', 'READ', 'API', TRUE, TRUE, NOW(), NOW()
WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'presale:solution:compare');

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
