-- Phase 3 M5：复用激励规则、贡献积分台账 + analytics/incentive 权限
-- MySQL

CREATE TABLE IF NOT EXISTS module_incentive_rules (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NOT NULL,
    publish_points DECIMAL(10, 2) NOT NULL DEFAULT 50.00,
    cross_project_reuse_points DECIMAL(10, 2) NOT NULL DEFAULT 10.00,
    quality_deduct_high DECIMAL(10, 2) NOT NULL DEFAULT -30.00,
    quality_deduct_critical DECIMAL(10, 2) NOT NULL DEFAULT -50.00,
    high_reuse_threshold DECIMAL(5, 4) NOT NULL DEFAULT 0.4000,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    UNIQUE KEY uq_mir_tenant (tenant_id),
    KEY ix_mir_tenant_active (tenant_id, is_active),
    FOREIGN KEY(tenant_id) REFERENCES tenants (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS module_contribution_ledgers (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NOT NULL,
    engineer_id INT NOT NULL,
    score_type VARCHAR(40) NOT NULL,
    points DECIMAL(10, 2) NOT NULL,
    module_id INT NULL,
    module_version_id INT NULL,
    source_project_id INT NULL,
    source_ref_type VARCHAR(40) NULL,
    source_ref_id INT NULL,
    dedupe_key VARCHAR(160) NOT NULL,
    period_year INT NOT NULL,
    period_month INT NOT NULL,
    period_quarter INT NOT NULL,
    remark TEXT NULL,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    UNIQUE KEY uq_mcl_tenant_dedupe (tenant_id, dedupe_key),
    KEY ix_mcl_tenant_engineer (tenant_id, engineer_id),
    KEY ix_mcl_tenant_period (tenant_id, period_year, period_month),
    KEY ix_mcl_tenant_score_type (tenant_id, score_type),
    KEY ix_mcl_module (module_id),
    FOREIGN KEY(tenant_id) REFERENCES tenants (id),
    FOREIGN KEY(engineer_id) REFERENCES users (id),
    FOREIGN KEY(module_id) REFERENCES ai_standard_modules (id),
    FOREIGN KEY(module_version_id) REFERENCES ai_module_versions (id),
    FOREIGN KEY(source_project_id) REFERENCES projects (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'standard_module:analytics:read','查看模块复用与知识资产看板','STANDARD_MODULE','VIEW',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='standard_module:analytics:read');
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'standard_module:incentive:manage','管理模块复用激励规则与台账','STANDARD_MODULE','MANAGE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='standard_module:incentive:manage');

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE LOWER(r.role_code) IN ('admin','gm','pm','pmo_director','pmo_dir','engineer','me','ee','sw')
  AND p.perm_code = 'standard_module:analytics:read'
  AND NOT EXISTS(
    SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id
  );

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE LOWER(r.role_code) IN ('admin','gm','pmo_director','pmo_dir')
  AND p.perm_code = 'standard_module:incentive:manage'
  AND NOT EXISTS(
    SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id
  );
