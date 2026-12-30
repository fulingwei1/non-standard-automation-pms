-- 收款节点资金占用测算与回款风控闭环（PostgreSQL）

CREATE TABLE IF NOT EXISTS cfr_tenant_configs (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants(id),
    annual_capital_cost_rate NUMERIC(8, 4) NOT NULL DEFAULT 6,
    net_margin_redline NUMERIC(8, 4) NOT NULL DEFAULT 15,
    enable_special_ship BOOLEAN NOT NULL DEFAULT TRUE,
    warranty_remind_days INTEGER NOT NULL DEFAULT 30,
    updated_by INTEGER REFERENCES users(id),
    created_at TIMESTAMP,
    updated_at TIMESTAMP,
    CONSTRAINT uq_cfr_tenant_config UNIQUE (tenant_id)
);

CREATE TABLE IF NOT EXISTS cfr_capital_occupation_snapshots (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants(id),
    project_id INTEGER REFERENCES projects(id),
    quote_id INTEGER REFERENCES quotes(id),
    contract_id INTEGER REFERENCES contracts(id),
    scheme_name VARCHAR(100) NOT NULL DEFAULT '',
    payment_scheme VARCHAR(40) NOT NULL DEFAULT '',
    input_json TEXT NOT NULL DEFAULT '{}',
    result_json TEXT NOT NULL DEFAULT '{}',
    peak_occupation NUMERIC(14, 2) NOT NULL DEFAULT 0,
    interest_cost NUMERIC(14, 2) NOT NULL DEFAULT 0,
    gross_margin_before NUMERIC(8, 4) NOT NULL DEFAULT 0,
    net_margin_after NUMERIC(8, 4) NOT NULL DEFAULT 0,
    risk_level VARCHAR(20) NOT NULL DEFAULT 'GREEN',
    created_by INTEGER NOT NULL REFERENCES users(id),
    created_at TIMESTAMP,
    updated_at TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_cfr_snap_tenant_project ON cfr_capital_occupation_snapshots(tenant_id, project_id);
CREATE INDEX IF NOT EXISTS ix_cfr_snap_tenant_quote ON cfr_capital_occupation_snapshots(tenant_id, quote_id);
CREATE INDEX IF NOT EXISTS ix_cfr_snap_tenant_created ON cfr_capital_occupation_snapshots(tenant_id, created_at);

CREATE TABLE IF NOT EXISTS cfr_special_ship_approvals (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants(id),
    delivery_order_id INTEGER NOT NULL REFERENCES delivery_orders(id),
    project_id INTEGER REFERENCES projects(id),
    customer_id INTEGER REFERENCES customers(id),
    request_no VARCHAR(40) NOT NULL,
    arrears_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
    check_snapshot_json TEXT NOT NULL DEFAULT '{}',
    justification VARCHAR(1000) NOT NULL DEFAULT '',
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    requester_id INTEGER NOT NULL REFERENCES users(id),
    reviewer_id INTEGER REFERENCES users(id),
    reviewed_at TIMESTAMP,
    review_note VARCHAR(1000) NOT NULL DEFAULT '',
    approval_instance_id INTEGER,
    created_at TIMESTAMP,
    updated_at TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_cfr_special_ship_tenant_status ON cfr_special_ship_approvals(tenant_id, status);
CREATE INDEX IF NOT EXISTS ix_cfr_special_ship_delivery ON cfr_special_ship_approvals(tenant_id, delivery_order_id);

CREATE TABLE IF NOT EXISTS cfr_collection_followups (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants(id),
    payment_plan_id INTEGER NOT NULL REFERENCES project_payment_plans(id),
    project_id INTEGER REFERENCES projects(id),
    customer_id INTEGER REFERENCES customers(id),
    invoice_id INTEGER REFERENCES invoices(id),
    aging_bucket VARCHAR(20) NOT NULL DEFAULT 'D1_30',
    overdue_days INTEGER NOT NULL DEFAULT 0,
    overdue_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
    contact_name VARCHAR(100) NOT NULL DEFAULT '',
    collection_method VARCHAR(30) NOT NULL DEFAULT 'CALL',
    promised_payment_date DATE,
    next_follow_up_date DATE,
    result_note TEXT NOT NULL DEFAULT '',
    created_by INTEGER NOT NULL REFERENCES users(id),
    cap_collection_id INTEGER REFERENCES cap_collection_records(id),
    created_at TIMESTAMP,
    updated_at TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_cfr_followup_tenant_plan ON cfr_collection_followups(tenant_id, payment_plan_id);
CREATE INDEX IF NOT EXISTS ix_cfr_followup_tenant_next ON cfr_collection_followups(tenant_id, next_follow_up_date);
CREATE INDEX IF NOT EXISTS ix_cfr_followup_tenant_aging ON cfr_collection_followups(tenant_id, aging_bucket);

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'cashflow_risk:read','查看回款风控与资金占用','FINANCE','READ','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='cashflow_risk:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'cashflow_risk:calculate','测算资金占用与净毛利','FINANCE','CREATE','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='cashflow_risk:calculate');

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'cashflow_risk:config','配置回款风控参数','FINANCE','EDIT','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='cashflow_risk:config');

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'cashflow_risk:collect','登记催收跟进','FINANCE','CREATE','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='cashflow_risk:collect');

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'cashflow_risk:special_ship_request','申请带欠款特批发货','FINANCE','CREATE','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='cashflow_risk:special_ship_request');

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'cashflow_risk:special_ship_approve','审批带欠款特批发货','FINANCE','APPROVE','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='cashflow_risk:special_ship_approve');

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
