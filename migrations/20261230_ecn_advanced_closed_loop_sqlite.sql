-- ECN 进阶闭环：供应商换图签收、旧料处置扩展、横展追溯、执行核销（SQLite）
-- SQLite 不支持 ADD COLUMN IF NOT EXISTS；重复执行时 duplicate column 可忽略。

-- ECN 共性缺陷横展字段
ALTER TABLE ecn ADD COLUMN source_ecn_id INTEGER REFERENCES ecn(id);
ALTER TABLE ecn ADD COLUMN expand_batch_id VARCHAR(50);
ALTER TABLE ecn ADD COLUMN is_common_defect BOOLEAN DEFAULT 0;
ALTER TABLE ecn ADD COLUMN platform_module_code VARCHAR(100);

CREATE INDEX IF NOT EXISTS idx_ecn_source_ecn ON ecn(source_ecn_id);
CREATE INDEX IF NOT EXISTS idx_ecn_expand_batch ON ecn(expand_batch_id);
CREATE INDEX IF NOT EXISTS idx_ecn_common_defect ON ecn(is_common_defect);

-- 旧料处置扩展字段
ALTER TABLE ecn_material_dispositions ADD COLUMN wip_quantity NUMERIC(10, 4) DEFAULT 0;
ALTER TABLE ecn_material_dispositions ADD COLUMN stock_quantity NUMERIC(10, 4) DEFAULT 0;
ALTER TABLE ecn_material_dispositions ADD COLUMN residual_value NUMERIC(14, 2) DEFAULT 0;
ALTER TABLE ecn_material_dispositions ADD COLUMN rework_cost NUMERIC(14, 2) DEFAULT 0;
ALTER TABLE ecn_material_dispositions ADD COLUMN return_credit NUMERIC(14, 2) DEFAULT 0;
ALTER TABLE ecn_material_dispositions ADD COLUMN net_pnl NUMERIC(14, 2) DEFAULT 0;
ALTER TABLE ecn_material_dispositions ADD COLUMN cost_bucket VARCHAR(30) DEFAULT 'PROJECT_COGS';
ALTER TABLE ecn_material_dispositions ADD COLUMN transfer_project_id INTEGER REFERENCES projects(id);

-- ECN 成本归集口径
ALTER TABLE ecn_cost_records ADD COLUMN cost_bucket VARCHAR(30) DEFAULT 'PROJECT_COGS';

-- 外协/供应商换图签收确认单
CREATE TABLE IF NOT EXISTS ecn_supplier_change_notices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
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
    sent_at DATETIME,
    due_at DATETIME,
    acknowledged_at DATETIME,
    acknowledged_by_name VARCHAR(100),
    ack_remark TEXT,
    stop_old_effective_at DATETIME,
    start_new_effective_at DATETIME,
    created_by INTEGER REFERENCES users(id),
    remark TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_ecn_scn_notice_no ON ecn_supplier_change_notices(notice_no);
CREATE INDEX IF NOT EXISTS idx_ecn_scn_ecn ON ecn_supplier_change_notices(ecn_id);
CREATE INDEX IF NOT EXISTS idx_ecn_scn_supplier ON ecn_supplier_change_notices(supplier_id);
CREATE INDEX IF NOT EXISTS idx_ecn_scn_status ON ecn_supplier_change_notices(status);
CREATE INDEX IF NOT EXISTS idx_ecn_scn_tenant ON ecn_supplier_change_notices(tenant_id);

-- 落地执行核销清单
CREATE TABLE IF NOT EXISTS ecn_execution_checklist_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER REFERENCES tenants(id),
    ecn_id INTEGER NOT NULL REFERENCES ecn(id),
    phase VARCHAR(30) NOT NULL,
    phase_name VARCHAR(50),
    phase_order INTEGER DEFAULT 0,
    title VARCHAR(200) NOT NULL,
    is_checked BOOLEAN DEFAULT 0,
    status VARCHAR(20) DEFAULT 'PENDING',
    executor_id INTEGER REFERENCES users(id),
    executor_name VARCHAR(100),
    completed_at DATETIME,
    checked_by INTEGER REFERENCES users(id),
    checked_at DATETIME,
    evidence_note TEXT,
    evidence_refs TEXT,
    remark TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_ecn_checklist_ecn ON ecn_execution_checklist_items(ecn_id);
CREATE INDEX IF NOT EXISTS idx_ecn_checklist_phase ON ecn_execution_checklist_items(phase);
CREATE INDEX IF NOT EXISTS idx_ecn_checklist_status ON ecn_execution_checklist_items(status);
CREATE INDEX IF NOT EXISTS idx_ecn_checklist_tenant ON ecn_execution_checklist_items(tenant_id);

-- 细粒度权限（幂等）
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'ecn:supplier_notice:read','查看供应商换图签收','ECN','VIEW',1,0,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ecn:supplier_notice:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'ecn:supplier_notice:write','维护供应商换图签收','ECN','EDIT',1,0,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ecn:supplier_notice:write');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'ecn:disposition:write','维护旧料处置单','ECN','EDIT',1,0,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ecn:disposition:write');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'ecn:expand:read','查看共性缺陷横展','ECN','VIEW',1,0,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ecn:expand:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'ecn:expand:write','发起共性缺陷横展','ECN','CREATE',1,0,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ecn:expand:write');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'ecn:checklist:read','查看执行核销清单','ECN','VIEW',1,0,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ecn:checklist:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'ecn:checklist:write','维护执行核销清单','ECN','EDIT',1,0,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ecn:checklist:write');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'ecn:dashboard:read','查看责任复盘看板','ECN','VIEW',1,0,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ecn:dashboard:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'ecn:read','查看ECN','ECN','VIEW',1,1,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ecn:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'ecn:create','创建ECN','ECN','CREATE',1,1,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ecn:create');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'ecn:update','编辑ECN','ECN','EDIT',1,1,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ecn:update');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'ecn:execute','执行ECN','ECN','EXECUTE',1,0,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ecn:execute');

-- 角色授权（幂等）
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
