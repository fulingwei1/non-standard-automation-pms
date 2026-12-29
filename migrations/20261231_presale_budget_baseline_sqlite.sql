-- 售前估算分项预算基线快照 + 立项预算追溯字段（SQLite）

CREATE TABLE IF NOT EXISTS project_presale_budget_snapshots (
	id INTEGER NOT NULL,
	tenant_id INTEGER NOT NULL,
	snapshot_no VARCHAR(40) NOT NULL,
	project_id INTEGER NOT NULL,
	quote_id INTEGER,
	quote_version_id INTEGER,
	flow_id INTEGER,
	ticket_id INTEGER,
	total_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	status VARCHAR(20) NOT NULL DEFAULT 'FROZEN',
	source_digest VARCHAR(64),
	frozen_by INTEGER NOT NULL,
	frozen_at DATETIME NOT NULL,
	remark TEXT,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_presale_budget_snap_no UNIQUE (tenant_id, snapshot_no),
	CONSTRAINT uq_presale_budget_snap_project UNIQUE (tenant_id, project_id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(project_id) REFERENCES projects (id),
	FOREIGN KEY(frozen_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_presale_budget_snap_tenant
	ON project_presale_budget_snapshots (tenant_id, project_id);
CREATE INDEX IF NOT EXISTS ix_presale_budget_snap_quote
	ON project_presale_budget_snapshots (tenant_id, quote_id);

CREATE TABLE IF NOT EXISTS project_presale_budget_snapshot_items (
	id INTEGER NOT NULL,
	tenant_id INTEGER NOT NULL,
	snapshot_id INTEGER NOT NULL,
	item_no INTEGER NOT NULL,
	cost_category VARCHAR(50) NOT NULL,
	cost_item VARCHAR(200) NOT NULL,
	description TEXT,
	amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	source_kind VARCHAR(20),
	source_quote_id INTEGER,
	remark TEXT,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_presale_budget_snap_item_no UNIQUE (snapshot_id, item_no),
	CONSTRAINT uq_presale_budget_snap_item_cat UNIQUE (snapshot_id, cost_category),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(snapshot_id) REFERENCES project_presale_budget_snapshots (id)
);

CREATE INDEX IF NOT EXISTS ix_presale_budget_snap_item_cat
	ON project_presale_budget_snapshot_items (snapshot_id, cost_category);

-- SQLite 不支持 ADD COLUMN IF NOT EXISTS；列已存在时 duplicate column 可忽略
ALTER TABLE project_budgets ADD COLUMN presale_snapshot_id INTEGER
	REFERENCES project_presale_budget_snapshots (id);
ALTER TABLE project_budgets ADD COLUMN source_quote_id INTEGER;
ALTER TABLE project_budgets ADD COLUMN source_quote_version_id INTEGER;
ALTER TABLE project_budgets ADD COLUMN is_initiation_baseline BOOLEAN DEFAULT 0;
ALTER TABLE project_budgets ADD COLUMN initiation_locked_at DATETIME;
ALTER TABLE project_budgets ADD COLUMN initiation_locked_by INTEGER
	REFERENCES users (id);

CREATE INDEX IF NOT EXISTS idx_budget_presale_snapshot
	ON project_budgets (presale_snapshot_id);
CREATE INDEX IF NOT EXISTS idx_budget_initiation
	ON project_budgets (project_id, is_initiation_baseline);

INSERT OR IGNORE INTO api_permissions (
	tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system
) VALUES
(NULL, 'budget:read', '查看预算', 'BUDGET', 'VIEW', 'API', 1, 1),
(NULL, 'budget:create', '创建预算', 'BUDGET', 'CREATE', 'API', 1, 1),
(NULL, 'budget:update', '更新预算', 'BUDGET', 'UPDATE', 'API', 1, 1),
(NULL, 'budget:approve', '审批/锁定立项预算', 'BUDGET', 'APPROVE', 'API', 1, 1),
(NULL, 'budget:delete', '删除预算', 'BUDGET', 'DELETE', 'API', 1, 1),
(NULL, 'cost:accounting:read', '成本核算只读', 'COST', 'READ', 'API', 1, 1);
