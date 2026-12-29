-- 毛利红线分级特批 + 毛利预警管理（SQLite）
-- 表结构对齐 ORM：MarginAlertConfig / MarginAlertRecord；权限：margin_alert:*

CREATE TABLE IF NOT EXISTS margin_alert_configs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER REFERENCES tenants(id),
    name VARCHAR(100) NOT NULL,
    code VARCHAR(50) NOT NULL UNIQUE,
    description TEXT,
    customer_level VARCHAR(50),
    project_type VARCHAR(50),
    industry VARCHAR(50),
    project_level VARCHAR(2),
    standard_margin NUMERIC(5, 2) DEFAULT 25,
    warning_margin NUMERIC(5, 2) DEFAULT 25,
    alert_margin NUMERIC(5, 2) DEFAULT 20,
    minimum_margin NUMERIC(5, 2) DEFAULT 15,
    approval_rules JSON,
    notify_roles JSON,
    notify_users JSON,
    is_active BOOLEAN DEFAULT 1,
    is_default BOOLEAN DEFAULT 0,
    priority INTEGER DEFAULT 0,
    created_by INTEGER REFERENCES users(id),
    created_at DATETIME,
    updated_at DATETIME
);

CREATE INDEX IF NOT EXISTS idx_margin_config_code ON margin_alert_configs(code);
CREATE INDEX IF NOT EXISTS idx_margin_config_customer_level ON margin_alert_configs(customer_level);
CREATE INDEX IF NOT EXISTS idx_margin_config_active ON margin_alert_configs(is_active);
CREATE INDEX IF NOT EXISTS idx_margin_config_default ON margin_alert_configs(is_default);
CREATE INDEX IF NOT EXISTS idx_margin_alert_configs_tenant ON margin_alert_configs(tenant_id);

CREATE TABLE IF NOT EXISTS margin_alert_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER REFERENCES tenants(id),
    quote_id INTEGER NOT NULL REFERENCES quotes(id),
    quote_version_id INTEGER REFERENCES quote_versions(id),
    opportunity_id INTEGER REFERENCES opportunities(id),
    customer_id INTEGER REFERENCES customers(id),
    config_id INTEGER REFERENCES margin_alert_configs(id),
    alert_level VARCHAR(20) NOT NULL,
    alert_reason TEXT,
    total_price NUMERIC(14, 2),
    total_cost NUMERIC(14, 2),
    gross_margin NUMERIC(5, 2),
    threshold_margin NUMERIC(5, 2),
    margin_gap NUMERIC(5, 2),
    cost_breakdown JSON,
    requested_by INTEGER NOT NULL REFERENCES users(id),
    requested_at DATETIME,
    justification TEXT,
    status VARCHAR(20) DEFAULT 'PENDING',
    current_approver_id INTEGER REFERENCES users(id),
    approved_by INTEGER REFERENCES users(id),
    approved_at DATETIME,
    approval_comment TEXT,
    escalated_at DATETIME,
    escalated_to INTEGER REFERENCES users(id),
    escalate_reason TEXT,
    valid_until DATE,
    approval_history JSON,
    created_at DATETIME,
    updated_at DATETIME
);

CREATE INDEX IF NOT EXISTS idx_margin_alert_quote ON margin_alert_records(quote_id);
CREATE INDEX IF NOT EXISTS idx_margin_alert_opportunity ON margin_alert_records(opportunity_id);
CREATE INDEX IF NOT EXISTS idx_margin_alert_status ON margin_alert_records(status);
CREATE INDEX IF NOT EXISTS idx_margin_alert_level ON margin_alert_records(alert_level);
CREATE INDEX IF NOT EXISTS idx_margin_alert_requested_by ON margin_alert_records(requested_by);
CREATE INDEX IF NOT EXISTS idx_margin_alert_current_approver ON margin_alert_records(current_approver_id);
CREATE INDEX IF NOT EXISTS idx_margin_alert_records_tenant ON margin_alert_records(tenant_id);

-- RBAC
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'margin_alert:read','查看毛利率预警','SALES','READ',1,0,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='margin_alert:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'margin_alert:config','配置毛利率预警阈值','SALES','EDIT',1,0,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='margin_alert:config');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'margin_alert:request','申请低毛利特批','SALES','CREATE',1,0,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='margin_alert:request');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'margin_alert:approve','审批毛利率特批','SALES','APPROVE',1,0,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='margin_alert:approve');

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE r.role_code IN ('admin','gm','finance_mgr','sales_mgr','ADMIN','GM','SALES_DIR','SALES')
  AND p.perm_code='margin_alert:read'
  AND NOT EXISTS(SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id);

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE r.role_code IN ('admin','gm','finance_mgr','ADMIN','GM','SALES_DIR')
  AND p.perm_code IN ('margin_alert:config','margin_alert:approve')
  AND NOT EXISTS(SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id);

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE r.role_code IN ('admin','gm','sales_mgr','ADMIN','GM','SALES_DIR','SALES')
  AND p.perm_code='margin_alert:request'
  AND NOT EXISTS(SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id);
