-- 长交期提前锁货 + T-14/T-7 齐套防停线 + 缺料处置闭环（MySQL）
-- 2026-12-30

ALTER TABLE long_lead_kit_configs
    ADD COLUMN t14_warning_days INT NOT NULL DEFAULT 14 COMMENT '开工前黄灯倒排天数(T-14)',
    ADD COLUMN t7_critical_days INT NOT NULL DEFAULT 7 COMMENT '开工前红灯倒排天数(T-7)';

UPDATE long_lead_kit_configs
SET lead_time_threshold_days = 30
WHERE lead_time_threshold_days IS NULL OR lead_time_threshold_days < 30;

CREATE TABLE IF NOT EXISTS long_lead_early_locks (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NULL,
    lock_no VARCHAR(50) NOT NULL,
    project_id INT NOT NULL,
    workstation_code VARCHAR(50) NULL,
    material_id INT NOT NULL,
    material_code VARCHAR(50) NOT NULL,
    material_name VARCHAR(200) NOT NULL,
    quantity DECIMAL(12, 4) NOT NULL DEFAULT 1,
    target_date DATE NULL,
    eta DATE NULL,
    lock_status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    purchase_request_id INT NULL,
    purchase_order_id INT NULL,
    purchase_order_no VARCHAR(50) NULL,
    bom_item_id INT NULL,
    is_manual TINYINT(1) DEFAULT 1,
    remark TEXT NULL,
    created_by INT NULL,
    updated_by INT NULL,
    created_at DATETIME NULL,
    updated_at DATETIME NULL,
    UNIQUE KEY uq_llk_early_lock_no (tenant_id, lock_no),
    KEY idx_llk_elock_project (project_id),
    KEY idx_llk_elock_material (material_id),
    KEY idx_llk_elock_status (lock_status),
    KEY idx_llk_elock_tenant (tenant_id),
    CONSTRAINT fk_llk_elock_tenant FOREIGN KEY (tenant_id) REFERENCES tenants(id),
    CONSTRAINT fk_llk_elock_project FOREIGN KEY (project_id) REFERENCES projects(id),
    CONSTRAINT fk_llk_elock_material FOREIGN KEY (material_id) REFERENCES materials(id)
) COMMENT='长交期关键件提前锁货';

CREATE TABLE IF NOT EXISTS long_lead_dispositions (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NULL,
    disposition_no VARCHAR(50) NOT NULL,
    disposition_type VARCHAR(30) NOT NULL,
    project_id INT NOT NULL,
    bottleneck_item_id INT NULL,
    material_id INT NOT NULL,
    bom_item_id INT NULL,
    workstation_code VARCHAR(50) NULL,
    traffic_light VARCHAR(10) NULL,
    alternative_material_id INT NULL,
    alternative_material_code VARCHAR(50) NULL,
    alternative_material_name VARCHAR(200) NULL,
    tech_impact TEXT NULL,
    expedite_method VARCHAR(50) NULL,
    expedite_fee DECIMAL(14, 2) DEFAULT 0,
    new_eta DATE NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    reason TEXT NULL,
    requested_by INT NULL,
    approved_by INT NULL,
    approved_at DATETIME NULL,
    approval_comment TEXT NULL,
    project_cost_id INT NULL,
    alternative_plan_id INT NULL,
    created_at DATETIME NULL,
    updated_at DATETIME NULL,
    UNIQUE KEY uq_llk_disposition_no (tenant_id, disposition_no),
    KEY idx_llk_disp_project (project_id),
    KEY idx_llk_disp_type (disposition_type),
    KEY idx_llk_disp_status (status),
    KEY idx_llk_disp_tenant (tenant_id),
    CONSTRAINT fk_llk_disp_tenant FOREIGN KEY (tenant_id) REFERENCES tenants(id),
    CONSTRAINT fk_llk_disp_project FOREIGN KEY (project_id) REFERENCES projects(id),
    CONSTRAINT fk_llk_disp_material FOREIGN KEY (material_id) REFERENCES materials(id)
) COMMENT='长交期缺料处置审批';

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'long_lead_kit:read','查看长交期齐套与锁货','PROCUREMENT','READ',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='long_lead_kit:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'long_lead_kit:write','长交期锁货与缺料处置发起','PROCUREMENT','CREATE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='long_lead_kit:write');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'long_lead_kit:config','配置长交期齐套阈值','PROCUREMENT','EDIT',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='long_lead_kit:config');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'long_lead_kit:approve','审批替代料/加急处置','PROCUREMENT','APPROVE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='long_lead_kit:approve');

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE r.role_code IN ('admin','gm','pmc','purchase_mgr','buyer','engineer','ADMIN','GM','PMC','PURCHASE','BUYER','ENGINEER')
  AND p.perm_code='long_lead_kit:read'
  AND NOT EXISTS(SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id);

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE r.role_code IN ('admin','gm','pmc','purchase_mgr','buyer','ADMIN','GM','PMC','PURCHASE','BUYER')
  AND p.perm_code='long_lead_kit:write'
  AND NOT EXISTS(SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id);

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE r.role_code IN ('admin','gm','pmc','purchase_mgr','ADMIN','GM','PMC','PURCHASE')
  AND p.perm_code IN ('long_lead_kit:config','long_lead_kit:approve')
  AND NOT EXISTS(SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id);

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE r.role_code IN ('engineer','ENGINEER','rd_mgr','RD_MGR')
  AND p.perm_code='long_lead_kit:approve'
  AND NOT EXISTS(SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id);
