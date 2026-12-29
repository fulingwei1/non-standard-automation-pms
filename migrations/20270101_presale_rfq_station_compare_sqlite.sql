-- 售前待询价物料转采购询比价 + 方案工站维度对比（SQLite）
-- 2027-01-01

-- ppf_rfqs：售前来源关联
ALTER TABLE ppf_rfqs ADD COLUMN presale_ticket_id INTEGER REFERENCES presale_support_ticket(id);
ALTER TABLE ppf_rfqs ADD COLUMN presale_solution_id INTEGER REFERENCES presale_solution(id);
ALTER TABLE ppf_rfqs ADD COLUMN cost_line_key VARCHAR(120);
ALTER TABLE ppf_rfqs ADD COLUMN source_type VARCHAR(30);
ALTER TABLE ppf_rfqs ADD COLUMN quote_valid_until DATE;

CREATE INDEX IF NOT EXISTS idx_ppf_rfq_presale_ticket
    ON ppf_rfqs (tenant_id, presale_ticket_id);
CREATE INDEX IF NOT EXISTS idx_ppf_rfq_cost_line
    ON ppf_rfqs (tenant_id, cost_line_key);

-- ppf_quotes：报价有效期
ALTER TABLE ppf_quotes ADD COLUMN valid_until DATE;

-- 方案成本明细：工站/功能单元
ALTER TABLE presale_solution_cost ADD COLUMN station_group VARCHAR(100);

CREATE INDEX IF NOT EXISTS idx_presale_cost_station
    ON presale_solution_cost (solution_id, station_group);

-- RBAC：细粒度售前询价与方案对比权限
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'presale:rfq:request','售前发起采购询比价','PRESALE','CREATE',1,1,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='presale:rfq:request');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'presale:rfq:read','查看售前关联询比价进度','PRESALE','READ',1,1,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='presale:rfq:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'presale:rfq:apply','将定标报价回填核价行','PRESALE','UPDATE',1,1,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='presale:rfq:apply');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'presale:solution:compare','方案版本对比','PRESALE','READ',1,1,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='presale:solution:compare');

-- 角色授权（销售/工程可发起与回填；采购可读进度；管理员全量）
INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE r.role_code IN ('admin','ADMIN','gm','GM','sales_mgr','SALES','SALES_DIR','eng','ENG','PM')
  AND p.perm_code IN ('presale:rfq:request','presale:rfq:read','presale:rfq:apply','presale:solution:compare')
  AND NOT EXISTS(SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id);

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE r.role_code IN ('purchase','PURCHASE','buyer','BUYER')
  AND p.perm_code IN ('presale:rfq:read','presale:solution:compare')
  AND NOT EXISTS(SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id);
