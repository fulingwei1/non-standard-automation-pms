-- 收款节点资金占用测算与回款风控闭环（MySQL）

CREATE TABLE IF NOT EXISTS cfr_tenant_configs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NOT NULL,
    annual_capital_cost_rate DECIMAL(8, 4) NOT NULL DEFAULT 6,
    net_margin_redline DECIMAL(8, 4) NOT NULL DEFAULT 15,
    enable_special_ship TINYINT(1) NOT NULL DEFAULT 1,
    warranty_remind_days INT NOT NULL DEFAULT 30,
    updated_by INT NULL,
    created_at DATETIME NULL,
    updated_at DATETIME NULL,
    UNIQUE KEY uq_cfr_tenant_config (tenant_id),
    CONSTRAINT fk_cfr_cfg_tenant FOREIGN KEY (tenant_id) REFERENCES tenants(id),
    CONSTRAINT fk_cfr_cfg_user FOREIGN KEY (updated_by) REFERENCES users(id)
) COMMENT='回款风控租户配置';

CREATE TABLE IF NOT EXISTS cfr_capital_occupation_snapshots (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NOT NULL,
    project_id INT NULL,
    quote_id INT NULL,
    contract_id INT NULL,
    scheme_name VARCHAR(100) NOT NULL DEFAULT '',
    payment_scheme VARCHAR(40) NOT NULL DEFAULT '',
    input_json TEXT NOT NULL,
    result_json TEXT NOT NULL,
    peak_occupation DECIMAL(14, 2) NOT NULL DEFAULT 0,
    interest_cost DECIMAL(14, 2) NOT NULL DEFAULT 0,
    gross_margin_before DECIMAL(8, 4) NOT NULL DEFAULT 0,
    net_margin_after DECIMAL(8, 4) NOT NULL DEFAULT 0,
    risk_level VARCHAR(20) NOT NULL DEFAULT 'GREEN',
    created_by INT NOT NULL,
    created_at DATETIME NULL,
    updated_at DATETIME NULL,
    KEY ix_cfr_snap_tenant_project (tenant_id, project_id),
    KEY ix_cfr_snap_tenant_quote (tenant_id, quote_id),
    KEY ix_cfr_snap_tenant_created (tenant_id, created_at),
    CONSTRAINT fk_cfr_snap_tenant FOREIGN KEY (tenant_id) REFERENCES tenants(id),
    CONSTRAINT fk_cfr_snap_user FOREIGN KEY (created_by) REFERENCES users(id)
) COMMENT='资金占用测算快照';

CREATE TABLE IF NOT EXISTS cfr_special_ship_approvals (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NOT NULL,
    delivery_order_id INT NOT NULL,
    project_id INT NULL,
    customer_id INT NULL,
    request_no VARCHAR(40) NOT NULL,
    arrears_amount DECIMAL(14, 2) NOT NULL DEFAULT 0,
    check_snapshot_json TEXT NOT NULL,
    justification VARCHAR(1000) NOT NULL DEFAULT '',
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    requester_id INT NOT NULL,
    reviewer_id INT NULL,
    reviewed_at DATETIME NULL,
    review_note VARCHAR(1000) NOT NULL DEFAULT '',
    approval_instance_id INT NULL,
    created_at DATETIME NULL,
    updated_at DATETIME NULL,
    KEY ix_cfr_special_ship_tenant_status (tenant_id, status),
    KEY ix_cfr_special_ship_delivery (tenant_id, delivery_order_id),
    CONSTRAINT fk_cfr_ss_tenant FOREIGN KEY (tenant_id) REFERENCES tenants(id),
    CONSTRAINT fk_cfr_ss_delivery FOREIGN KEY (delivery_order_id) REFERENCES delivery_orders(id),
    CONSTRAINT fk_cfr_ss_requester FOREIGN KEY (requester_id) REFERENCES users(id)
) COMMENT='带欠款特批发货审批';

CREATE TABLE IF NOT EXISTS cfr_collection_followups (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NOT NULL,
    payment_plan_id INT NOT NULL,
    project_id INT NULL,
    customer_id INT NULL,
    invoice_id INT NULL,
    aging_bucket VARCHAR(20) NOT NULL DEFAULT 'D1_30',
    overdue_days INT NOT NULL DEFAULT 0,
    overdue_amount DECIMAL(14, 2) NOT NULL DEFAULT 0,
    contact_name VARCHAR(100) NOT NULL DEFAULT '',
    collection_method VARCHAR(30) NOT NULL DEFAULT 'CALL',
    promised_payment_date DATE NULL,
    next_follow_up_date DATE NULL,
    result_note TEXT NOT NULL,
    created_by INT NOT NULL,
    cap_collection_id INT NULL,
    created_at DATETIME NULL,
    updated_at DATETIME NULL,
    KEY ix_cfr_followup_tenant_plan (tenant_id, payment_plan_id),
    KEY ix_cfr_followup_tenant_next (tenant_id, next_follow_up_date),
    KEY ix_cfr_followup_tenant_aging (tenant_id, aging_bucket),
    CONSTRAINT fk_cfr_fu_tenant FOREIGN KEY (tenant_id) REFERENCES tenants(id),
    CONSTRAINT fk_cfr_fu_plan FOREIGN KEY (payment_plan_id) REFERENCES project_payment_plans(id),
    CONSTRAINT fk_cfr_fu_user FOREIGN KEY (created_by) REFERENCES users(id)
) COMMENT='回款催收跟进台账';

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'cashflow_risk:read','查看回款风控与资金占用','FINANCE','READ',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='cashflow_risk:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'cashflow_risk:calculate','测算资金占用与净毛利','FINANCE','CREATE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='cashflow_risk:calculate');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'cashflow_risk:config','配置回款风控参数','FINANCE','EDIT',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='cashflow_risk:config');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'cashflow_risk:collect','登记催收跟进','FINANCE','CREATE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='cashflow_risk:collect');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'cashflow_risk:special_ship_request','申请带欠款特批发货','FINANCE','CREATE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='cashflow_risk:special_ship_request');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'cashflow_risk:special_ship_approve','审批带欠款特批发货','FINANCE','APPROVE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='cashflow_risk:special_ship_approve');

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE r.role_code IN ('admin','gm','finance_mgr','ADMIN','GM','FINANCE','FINANCE_MANAGER')
  AND p.perm_code IN (
    'cashflow_risk:read','cashflow_risk:calculate','cashflow_risk:collect','cashflow_risk:special_ship_request'
  )
  AND NOT EXISTS(SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id);

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE r.role_code IN ('admin','gm','finance_mgr','ADMIN','GM','FINANCE_MANAGER')
  AND p.perm_code IN ('cashflow_risk:config','cashflow_risk:special_ship_approve')
  AND NOT EXISTS(SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id);
