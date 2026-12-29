-- 长交期提前锁货 + T-14/T-7 齐套防停线 + 缺料处置闭环（SQLite）
-- 2026-12-30

ALTER TABLE long_lead_kit_configs ADD COLUMN t14_warning_days INTEGER NOT NULL DEFAULT 14;
ALTER TABLE long_lead_kit_configs ADD COLUMN t7_critical_days INTEGER NOT NULL DEFAULT 7;

UPDATE long_lead_kit_configs
SET lead_time_threshold_days = 30
WHERE lead_time_threshold_days IS NULL OR lead_time_threshold_days < 30;

CREATE TABLE IF NOT EXISTS long_lead_early_locks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER,
    lock_no VARCHAR(50) NOT NULL,
    project_id INTEGER NOT NULL,
    workstation_code VARCHAR(50),
    material_id INTEGER NOT NULL,
    material_code VARCHAR(50) NOT NULL,
    material_name VARCHAR(200) NOT NULL,
    quantity NUMERIC(12, 4) NOT NULL DEFAULT 1,
    target_date DATE,
    eta DATE,
    lock_status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    purchase_request_id INTEGER,
    purchase_order_id INTEGER,
    purchase_order_no VARCHAR(50),
    bom_item_id INTEGER,
    is_manual BOOLEAN DEFAULT 1,
    remark TEXT,
    created_by INTEGER,
    updated_by INTEGER,
    created_at DATETIME,
    updated_at DATETIME,
    FOREIGN KEY(tenant_id) REFERENCES tenants(id),
    FOREIGN KEY(project_id) REFERENCES projects(id),
    FOREIGN KEY(material_id) REFERENCES materials(id),
    FOREIGN KEY(purchase_order_id) REFERENCES purchase_orders(id),
    FOREIGN KEY(bom_item_id) REFERENCES bom_items(id),
    FOREIGN KEY(created_by) REFERENCES users(id),
    FOREIGN KEY(updated_by) REFERENCES users(id)
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_llk_early_lock_no ON long_lead_early_locks(tenant_id, lock_no);
CREATE INDEX IF NOT EXISTS idx_llk_elock_project ON long_lead_early_locks(project_id);
CREATE INDEX IF NOT EXISTS idx_llk_elock_material ON long_lead_early_locks(material_id);
CREATE INDEX IF NOT EXISTS idx_llk_elock_status ON long_lead_early_locks(lock_status);
CREATE INDEX IF NOT EXISTS idx_llk_elock_tenant ON long_lead_early_locks(tenant_id);

CREATE TABLE IF NOT EXISTS long_lead_dispositions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER,
    disposition_no VARCHAR(50) NOT NULL,
    disposition_type VARCHAR(30) NOT NULL,
    project_id INTEGER NOT NULL,
    bottleneck_item_id INTEGER,
    material_id INTEGER NOT NULL,
    bom_item_id INTEGER,
    workstation_code VARCHAR(50),
    traffic_light VARCHAR(10),
    alternative_material_id INTEGER,
    alternative_material_code VARCHAR(50),
    alternative_material_name VARCHAR(200),
    tech_impact TEXT,
    expedite_method VARCHAR(50),
    expedite_fee NUMERIC(14, 2) DEFAULT 0,
    new_eta DATE,
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    reason TEXT,
    requested_by INTEGER,
    approved_by INTEGER,
    approved_at DATETIME,
    approval_comment TEXT,
    project_cost_id INTEGER,
    alternative_plan_id INTEGER,
    created_at DATETIME,
    updated_at DATETIME,
    FOREIGN KEY(tenant_id) REFERENCES tenants(id),
    FOREIGN KEY(project_id) REFERENCES projects(id),
    FOREIGN KEY(bottleneck_item_id) REFERENCES long_lead_bottleneck_items(id),
    FOREIGN KEY(material_id) REFERENCES materials(id),
    FOREIGN KEY(bom_item_id) REFERENCES bom_items(id),
    FOREIGN KEY(alternative_material_id) REFERENCES materials(id),
    FOREIGN KEY(requested_by) REFERENCES users(id),
    FOREIGN KEY(approved_by) REFERENCES users(id),
    FOREIGN KEY(alternative_plan_id) REFERENCES long_lead_alternative_plans(id)
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_llk_disposition_no ON long_lead_dispositions(tenant_id, disposition_no);
CREATE INDEX IF NOT EXISTS idx_llk_disp_project ON long_lead_dispositions(project_id);
CREATE INDEX IF NOT EXISTS idx_llk_disp_type ON long_lead_dispositions(disposition_type);
CREATE INDEX IF NOT EXISTS idx_llk_disp_status ON long_lead_dispositions(status);
CREATE INDEX IF NOT EXISTS idx_llk_disp_tenant ON long_lead_dispositions(tenant_id);

-- RBAC
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'long_lead_kit:read','查看长交期齐套与锁货','PROCUREMENT','READ',1,0,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='long_lead_kit:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'long_lead_kit:write','长交期锁货与缺料处置发起','PROCUREMENT','CREATE',1,0,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='long_lead_kit:write');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'long_lead_kit:config','配置长交期齐套阈值','PROCUREMENT','EDIT',1,0,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='long_lead_kit:config');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'long_lead_kit:approve','审批替代料/加急处置','PROCUREMENT','APPROVE',1,0,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='long_lead_kit:approve');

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
