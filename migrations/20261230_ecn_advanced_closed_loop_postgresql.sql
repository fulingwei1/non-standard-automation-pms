-- ECN 进阶闭环：供应商换图签收、旧料处置扩展、横展追溯、执行核销（PostgreSQL）

ALTER TABLE ecn ADD COLUMN IF NOT EXISTS source_ecn_id INTEGER REFERENCES ecn(id);
ALTER TABLE ecn ADD COLUMN IF NOT EXISTS expand_batch_id VARCHAR(50);
ALTER TABLE ecn ADD COLUMN IF NOT EXISTS is_common_defect BOOLEAN DEFAULT FALSE;
ALTER TABLE ecn ADD COLUMN IF NOT EXISTS platform_module_code VARCHAR(100);

CREATE INDEX IF NOT EXISTS idx_ecn_source_ecn ON ecn(source_ecn_id);
CREATE INDEX IF NOT EXISTS idx_ecn_expand_batch ON ecn(expand_batch_id);
CREATE INDEX IF NOT EXISTS idx_ecn_common_defect ON ecn(is_common_defect);

ALTER TABLE ecn_material_dispositions ADD COLUMN IF NOT EXISTS wip_quantity NUMERIC(10, 4) DEFAULT 0;
ALTER TABLE ecn_material_dispositions ADD COLUMN IF NOT EXISTS stock_quantity NUMERIC(10, 4) DEFAULT 0;
ALTER TABLE ecn_material_dispositions ADD COLUMN IF NOT EXISTS residual_value NUMERIC(14, 2) DEFAULT 0;
ALTER TABLE ecn_material_dispositions ADD COLUMN IF NOT EXISTS rework_cost NUMERIC(14, 2) DEFAULT 0;
ALTER TABLE ecn_material_dispositions ADD COLUMN IF NOT EXISTS return_credit NUMERIC(14, 2) DEFAULT 0;
ALTER TABLE ecn_material_dispositions ADD COLUMN IF NOT EXISTS net_pnl NUMERIC(14, 2) DEFAULT 0;
ALTER TABLE ecn_material_dispositions ADD COLUMN IF NOT EXISTS cost_bucket VARCHAR(30) DEFAULT 'PROJECT_COGS';
ALTER TABLE ecn_material_dispositions ADD COLUMN IF NOT EXISTS transfer_project_id INTEGER REFERENCES projects(id);

ALTER TABLE ecn_cost_records ADD COLUMN IF NOT EXISTS cost_bucket VARCHAR(30) DEFAULT 'PROJECT_COGS';

CREATE TABLE IF NOT EXISTS ecn_supplier_change_notices (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER REFERENCES tenants(id),
    notice_no VARCHAR(50) NOT NULL,
    ecn_id INTEGER NOT NULL REFERENCES ecn(id),
    supplier_id INTEGER REFERENCES vendors(id),
    supplier_name VARCHAR(200),
    purchase_order_id INTEGER REFERENCES purchase_orders(id),
    purchase_order_no VARCHAR(50),
    outsourcing_order_id INTEGER,
    outsourcing_order_no VARCHAR(50),
    material_id INTEGER REFERENCES materials(id),
    material_code VARCHAR(50),
    material_name VARCHAR(200),
    old_drawing_version VARCHAR(50),
    new_drawing_version VARCHAR(50),
    drawing_no VARCHAR(100),
    status VARCHAR(20) DEFAULT 'DRAFT',
    sent_at TIMESTAMP WITHOUT TIME ZONE,
    due_at TIMESTAMP WITHOUT TIME ZONE,
    acknowledged_at TIMESTAMP WITHOUT TIME ZONE,
    acknowledged_by_name VARCHAR(100),
    ack_remark TEXT,
    stop_old_effective_at TIMESTAMP WITHOUT TIME ZONE,
    start_new_effective_at TIMESTAMP WITHOUT TIME ZONE,
    created_by INTEGER REFERENCES users(id),
    remark TEXT,
    created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_ecn_scn_notice_no ON ecn_supplier_change_notices(notice_no);
CREATE INDEX IF NOT EXISTS idx_ecn_scn_ecn ON ecn_supplier_change_notices(ecn_id);
CREATE INDEX IF NOT EXISTS idx_ecn_scn_supplier ON ecn_supplier_change_notices(supplier_id);
CREATE INDEX IF NOT EXISTS idx_ecn_scn_status ON ecn_supplier_change_notices(status);
CREATE INDEX IF NOT EXISTS idx_ecn_scn_tenant ON ecn_supplier_change_notices(tenant_id);

CREATE TABLE IF NOT EXISTS ecn_execution_checklist_items (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER REFERENCES tenants(id),
    ecn_id INTEGER NOT NULL REFERENCES ecn(id),
    phase VARCHAR(30) NOT NULL,
    phase_name VARCHAR(50),
    phase_order INTEGER DEFAULT 0,
    title VARCHAR(200) NOT NULL,
    is_checked BOOLEAN DEFAULT FALSE,
    status VARCHAR(20) DEFAULT 'PENDING',
    executor_id INTEGER REFERENCES users(id),
    executor_name VARCHAR(100),
    completed_at TIMESTAMP WITHOUT TIME ZONE,
    checked_by INTEGER REFERENCES users(id),
    checked_at TIMESTAMP WITHOUT TIME ZONE,
    evidence_note TEXT,
    evidence_refs JSONB,
    remark TEXT,
    created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_ecn_checklist_ecn ON ecn_execution_checklist_items(ecn_id);
CREATE INDEX IF NOT EXISTS idx_ecn_checklist_phase ON ecn_execution_checklist_items(phase);
CREATE INDEX IF NOT EXISTS idx_ecn_checklist_status ON ecn_execution_checklist_items(status);
CREATE INDEX IF NOT EXISTS idx_ecn_checklist_tenant ON ecn_execution_checklist_items(tenant_id);

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'ecn:supplier_notice:read','查看供应商换图签收','ECN','VIEW','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ecn:supplier_notice:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'ecn:supplier_notice:write','维护供应商换图签收','ECN','EDIT','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ecn:supplier_notice:write');

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'ecn:disposition:write','维护旧料处置单','ECN','EDIT','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ecn:disposition:write');

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'ecn:expand:read','查看共性缺陷横展','ECN','VIEW','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ecn:expand:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'ecn:expand:write','发起共性缺陷横展','ECN','CREATE','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ecn:expand:write');

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'ecn:checklist:read','查看执行核销清单','ECN','VIEW','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ecn:checklist:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'ecn:checklist:write','维护执行核销清单','ECN','EDIT','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ecn:checklist:write');

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'ecn:dashboard:read','查看责任复盘看板','ECN','VIEW','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ecn:dashboard:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'ecn:read','查看ECN','ECN','VIEW','API',TRUE,TRUE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ecn:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'ecn:create','创建ECN','ECN','CREATE','API',TRUE,TRUE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ecn:create');

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'ecn:update','编辑ECN','ECN','EDIT','API',TRUE,TRUE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ecn:update');

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'ecn:execute','执行ECN','ECN','EXECUTE','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ecn:execute');

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE r.role_code IN ('admin','gm','tech_director','engineer','quality_mgr')
  AND p.perm_code IN (
    'ecn:supplier_notice:read','ecn:supplier_notice:write',
    'ecn:disposition:write','ecn:expand:read','ecn:expand:write',
    'ecn:checklist:read','ecn:checklist:write','ecn:dashboard:read'
  )
  AND NOT EXISTS(
    SELECT 1 FROM role_api_permissions x
    WHERE x.role_id=r.id AND x.permission_id=p.id
  );
