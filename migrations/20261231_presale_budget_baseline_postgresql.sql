-- 售前估算分项预算基线快照 + 立项预算追溯字段（PostgreSQL）

CREATE TABLE IF NOT EXISTS project_presale_budget_snapshots (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL REFERENCES tenants (id),
	snapshot_no VARCHAR(40) NOT NULL,
	project_id INTEGER NOT NULL REFERENCES projects (id),
	quote_id INTEGER,
	quote_version_id INTEGER,
	flow_id INTEGER,
	ticket_id INTEGER,
	total_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	status VARCHAR(20) NOT NULL DEFAULT 'FROZEN',
	source_digest VARCHAR(64),
	frozen_by INTEGER NOT NULL REFERENCES users (id),
	frozen_at TIMESTAMP NOT NULL,
	remark TEXT,
	created_at TIMESTAMP NOT NULL,
	updated_at TIMESTAMP NOT NULL,
	CONSTRAINT uq_presale_budget_snap_no UNIQUE (tenant_id, snapshot_no),
	CONSTRAINT uq_presale_budget_snap_project UNIQUE (tenant_id, project_id)
);

CREATE INDEX IF NOT EXISTS ix_presale_budget_snap_tenant
	ON project_presale_budget_snapshots (tenant_id, project_id);
CREATE INDEX IF NOT EXISTS ix_presale_budget_snap_quote
	ON project_presale_budget_snapshots (tenant_id, quote_id);

CREATE TABLE IF NOT EXISTS project_presale_budget_snapshot_items (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL REFERENCES tenants (id),
	snapshot_id INTEGER NOT NULL REFERENCES project_presale_budget_snapshots (id),
	item_no INTEGER NOT NULL,
	cost_category VARCHAR(50) NOT NULL,
	cost_item VARCHAR(200) NOT NULL,
	description TEXT,
	amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	source_kind VARCHAR(20),
	source_quote_id INTEGER,
	remark TEXT,
	created_at TIMESTAMP NOT NULL,
	updated_at TIMESTAMP NOT NULL,
	CONSTRAINT uq_presale_budget_snap_item_no UNIQUE (snapshot_id, item_no),
	CONSTRAINT uq_presale_budget_snap_item_cat UNIQUE (snapshot_id, cost_category)
);

CREATE INDEX IF NOT EXISTS ix_presale_budget_snap_item_cat
	ON project_presale_budget_snapshot_items (snapshot_id, cost_category);

ALTER TABLE project_budgets ADD COLUMN IF NOT EXISTS presale_snapshot_id INTEGER
	REFERENCES project_presale_budget_snapshots (id);
ALTER TABLE project_budgets ADD COLUMN IF NOT EXISTS source_quote_id INTEGER;
ALTER TABLE project_budgets ADD COLUMN IF NOT EXISTS source_quote_version_id INTEGER;
ALTER TABLE project_budgets ADD COLUMN IF NOT EXISTS is_initiation_baseline BOOLEAN DEFAULT FALSE;
ALTER TABLE project_budgets ADD COLUMN IF NOT EXISTS initiation_locked_at TIMESTAMP;
ALTER TABLE project_budgets ADD COLUMN IF NOT EXISTS initiation_locked_by INTEGER
	REFERENCES users (id);

CREATE INDEX IF NOT EXISTS idx_budget_presale_snapshot
	ON project_budgets (presale_snapshot_id);
CREATE INDEX IF NOT EXISTS idx_budget_initiation
	ON project_budgets (project_id, is_initiation_baseline);

INSERT INTO api_permissions (tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system, created_at, updated_at)
SELECT NULL, 'budget:read', '查看预算', 'BUDGET', 'VIEW', 'API', TRUE, TRUE, NOW(), NOW()
WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'budget:read');

INSERT INTO api_permissions (tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system, created_at, updated_at)
SELECT NULL, 'budget:create', '创建预算', 'BUDGET', 'CREATE', 'API', TRUE, TRUE, NOW(), NOW()
WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'budget:create');

INSERT INTO api_permissions (tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system, created_at, updated_at)
SELECT NULL, 'budget:update', '更新预算', 'BUDGET', 'UPDATE', 'API', TRUE, TRUE, NOW(), NOW()
WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'budget:update');

INSERT INTO api_permissions (tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system, created_at, updated_at)
SELECT NULL, 'budget:approve', '审批/锁定立项预算', 'BUDGET', 'APPROVE', 'API', TRUE, TRUE, NOW(), NOW()
WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'budget:approve');

INSERT INTO api_permissions (tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system, created_at, updated_at)
SELECT NULL, 'budget:delete', '删除预算', 'BUDGET', 'DELETE', 'API', TRUE, TRUE, NOW(), NOW()
WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'budget:delete');

INSERT INTO api_permissions (tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system, created_at, updated_at)
SELECT NULL, 'cost:accounting:read', '成本核算只读', 'COST', 'READ', 'API', TRUE, TRUE, NOW(), NOW()
WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'cost:accounting:read');
