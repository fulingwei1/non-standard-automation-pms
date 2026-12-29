-- 毛利红线分级特批 + 毛利预警管理（MySQL）

CREATE TABLE IF NOT EXISTS margin_alert_configs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NULL,
    name VARCHAR(100) NOT NULL,
    code VARCHAR(50) NOT NULL,
    description TEXT NULL,
    customer_level VARCHAR(50) NULL,
    project_type VARCHAR(50) NULL,
    industry VARCHAR(50) NULL,
    project_level VARCHAR(2) NULL,
    standard_margin DECIMAL(5,2) DEFAULT 25,
    warning_margin DECIMAL(5,2) DEFAULT 25,
    alert_margin DECIMAL(5,2) DEFAULT 20,
    minimum_margin DECIMAL(5,2) DEFAULT 15,
    approval_rules JSON NULL,
    notify_roles JSON NULL,
    notify_users JSON NULL,
    is_active TINYINT(1) DEFAULT 1,
    is_default TINYINT(1) DEFAULT 0,
    priority INT DEFAULT 0,
    created_by INT NULL,
    created_at DATETIME NULL,
    updated_at DATETIME NULL,
    UNIQUE KEY uk_margin_alert_config_code (code),
    KEY idx_margin_config_customer_level (customer_level),
    KEY idx_margin_config_active (is_active),
    KEY idx_margin_config_default (is_default),
    KEY idx_margin_alert_configs_tenant (tenant_id),
    CONSTRAINT fk_mac_tenant FOREIGN KEY (tenant_id) REFERENCES tenants(id),
    CONSTRAINT fk_mac_created_by FOREIGN KEY (created_by) REFERENCES users(id)
) COMMENT='毛利率预警配置表';

CREATE TABLE IF NOT EXISTS margin_alert_records (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NULL,
    quote_id INT NOT NULL,
    quote_version_id INT NULL,
    opportunity_id INT NULL,
    customer_id INT NULL,
    config_id INT NULL,
    alert_level VARCHAR(20) NOT NULL,
    alert_reason TEXT NULL,
    total_price DECIMAL(14,2) NULL,
    total_cost DECIMAL(14,2) NULL,
    gross_margin DECIMAL(5,2) NULL,
    threshold_margin DECIMAL(5,2) NULL,
    margin_gap DECIMAL(5,2) NULL,
    cost_breakdown JSON NULL,
    requested_by INT NOT NULL,
    requested_at DATETIME NULL,
    justification TEXT NULL,
    status VARCHAR(20) DEFAULT 'PENDING',
    current_approver_id INT NULL,
    approved_by INT NULL,
    approved_at DATETIME NULL,
    approval_comment TEXT NULL,
    escalated_at DATETIME NULL,
    escalated_to INT NULL,
    escalate_reason TEXT NULL,
    valid_until DATE NULL,
    approval_history JSON NULL,
    created_at DATETIME NULL,
    updated_at DATETIME NULL,
    KEY idx_margin_alert_quote (quote_id),
    KEY idx_margin_alert_opportunity (opportunity_id),
    KEY idx_margin_alert_status (status),
    KEY idx_margin_alert_level (alert_level),
    KEY idx_margin_alert_requested_by (requested_by),
    KEY idx_margin_alert_current_approver (current_approver_id),
    KEY idx_margin_alert_records_tenant (tenant_id),
    CONSTRAINT fk_mar_tenant FOREIGN KEY (tenant_id) REFERENCES tenants(id),
    CONSTRAINT fk_mar_quote FOREIGN KEY (quote_id) REFERENCES quotes(id),
    CONSTRAINT fk_mar_version FOREIGN KEY (quote_version_id) REFERENCES quote_versions(id),
    CONSTRAINT fk_mar_config FOREIGN KEY (config_id) REFERENCES margin_alert_configs(id),
    CONSTRAINT fk_mar_requested_by FOREIGN KEY (requested_by) REFERENCES users(id)
) COMMENT='毛利率预警记录表';

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'margin_alert:read','查看毛利率预警','SALES','READ',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='margin_alert:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'margin_alert:config','配置毛利率预警阈值','SALES','EDIT',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='margin_alert:config');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'margin_alert:request','申请低毛利特批','SALES','CREATE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='margin_alert:request');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'margin_alert:approve','审批毛利率特批','SALES','APPROVE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='margin_alert:approve');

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
