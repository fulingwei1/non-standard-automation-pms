-- Phase 3 M5：复用激励规则、贡献积分台账 + analytics/incentive 权限
-- SQLite

CREATE TABLE IF NOT EXISTS module_incentive_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL,
    publish_points NUMERIC(10, 2) NOT NULL DEFAULT 50,
    cross_project_reuse_points NUMERIC(10, 2) NOT NULL DEFAULT 10,
    quality_deduct_high NUMERIC(10, 2) NOT NULL DEFAULT -30,
    quality_deduct_critical NUMERIC(10, 2) NOT NULL DEFAULT -50,
    high_reuse_threshold NUMERIC(5, 4) NOT NULL DEFAULT 0.4000,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    FOREIGN KEY(tenant_id) REFERENCES tenants (id)
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_mir_tenant ON module_incentive_rules (tenant_id);
CREATE INDEX IF NOT EXISTS ix_mir_tenant_active ON module_incentive_rules (tenant_id, is_active);

CREATE TABLE IF NOT EXISTS module_contribution_ledgers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL,
    engineer_id INTEGER NOT NULL,
    score_type VARCHAR(40) NOT NULL,
    points NUMERIC(10, 2) NOT NULL,
    module_id INTEGER,
    module_version_id INTEGER,
    source_project_id INTEGER,
    source_ref_type VARCHAR(40),
    source_ref_id INTEGER,
    dedupe_key VARCHAR(160) NOT NULL,
    period_year INTEGER NOT NULL,
    period_month INTEGER NOT NULL,
    period_quarter INTEGER NOT NULL,
    remark TEXT,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    FOREIGN KEY(tenant_id) REFERENCES tenants (id),
    FOREIGN KEY(engineer_id) REFERENCES users (id),
    FOREIGN KEY(module_id) REFERENCES ai_standard_modules (id),
    FOREIGN KEY(module_version_id) REFERENCES ai_module_versions (id),
    FOREIGN KEY(source_project_id) REFERENCES projects (id)
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_mcl_tenant_dedupe
    ON module_contribution_ledgers (tenant_id, dedupe_key);
CREATE INDEX IF NOT EXISTS ix_mcl_tenant_engineer
    ON module_contribution_ledgers (tenant_id, engineer_id);
CREATE INDEX IF NOT EXISTS ix_mcl_tenant_period
    ON module_contribution_ledgers (tenant_id, period_year, period_month);
CREATE INDEX IF NOT EXISTS ix_mcl_tenant_score_type
    ON module_contribution_ledgers (tenant_id, score_type);
CREATE INDEX IF NOT EXISTS ix_mcl_module ON module_contribution_ledgers (module_id);

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'standard_module:analytics:read','查看模块复用与知识资产看板','STANDARD_MODULE','VIEW',1,0,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='standard_module:analytics:read');
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'standard_module:incentive:manage','管理模块复用激励规则与台账','STANDARD_MODULE','MANAGE',1,0,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='standard_module:incentive:manage');

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE lower(r.role_code) IN ('admin','gm','pm','pmo_director','pmo_dir','engineer','me','ee','sw')
  AND p.perm_code = 'standard_module:analytics:read'
  AND NOT EXISTS(
    SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id
  );

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE lower(r.role_code) IN ('admin','gm','pmo_director','pmo_dir')
  AND p.perm_code = 'standard_module:incentive:manage'
  AND NOT EXISTS(
    SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id
  );
