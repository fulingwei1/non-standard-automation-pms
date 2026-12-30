-- 车间装配/厂内联调进度 + 装箱发运签收闭环（PostgreSQL）
-- 2027-01-03

CREATE TABLE IF NOT EXISTS assembly_commissioning_tasks (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER,
	task_no VARCHAR(50) NOT NULL,
	project_id INTEGER NOT NULL,
	machine_id INTEGER,
	workshop_id INTEGER,
	station_name VARCHAR(100),
	stage VARCHAR(40) NOT NULL DEFAULT 'KIT_READY',
	status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
	progress_pct INTEGER NOT NULL DEFAULT 0,
	owner_user_id INTEGER,
	owner_name VARCHAR(100),
	planned_start DATE,
	planned_end DATE,
	actual_start DATE,
	actual_end DATE,
	predicted_fat_ready_date DATE,
	remark TEXT,
	created_by INTEGER,
	created_at TIMESTAMP NOT NULL,
	updated_at TIMESTAMP NOT NULL,
	CONSTRAINT uq_asm_task_no_tenant UNIQUE (tenant_id, task_no),
	CONSTRAINT fk_asm_task_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_asm_task_project FOREIGN KEY (project_id) REFERENCES projects (id),
	CONSTRAINT fk_asm_task_machine FOREIGN KEY (machine_id) REFERENCES machines (id),
	CONSTRAINT fk_asm_task_workshop FOREIGN KEY (workshop_id) REFERENCES workshop (id),
	CONSTRAINT fk_asm_task_owner FOREIGN KEY (owner_user_id) REFERENCES users (id),
	CONSTRAINT fk_asm_task_creator FOREIGN KEY (created_by) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS idx_asm_task_project ON assembly_commissioning_tasks (tenant_id, project_id);
CREATE INDEX IF NOT EXISTS idx_asm_task_machine ON assembly_commissioning_tasks (tenant_id, machine_id);
CREATE INDEX IF NOT EXISTS idx_asm_task_stage ON assembly_commissioning_tasks (tenant_id, stage);
CREATE INDEX IF NOT EXISTS idx_asm_task_status ON assembly_commissioning_tasks (tenant_id, status);
CREATE INDEX IF NOT EXISTS idx_asm_task_workshop ON assembly_commissioning_tasks (tenant_id, workshop_id);

CREATE TABLE IF NOT EXISTS assembly_blockers (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER,
	task_id INTEGER NOT NULL,
	blocker_type VARCHAR(40) NOT NULL,
	title VARCHAR(200) NOT NULL,
	description TEXT,
	station_name VARCHAR(100),
	status VARCHAR(20) NOT NULL DEFAULT 'OPEN',
	linked_issue_id INTEGER,
	linked_ref VARCHAR(100),
	reported_by INTEGER,
	reported_at TIMESTAMP,
	resolved_by INTEGER,
	resolved_at TIMESTAMP,
	resolution_note TEXT,
	created_at TIMESTAMP NOT NULL,
	updated_at TIMESTAMP NOT NULL,
	CONSTRAINT fk_asm_blocker_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_asm_blocker_task FOREIGN KEY (task_id) REFERENCES assembly_commissioning_tasks (id) ON DELETE CASCADE,
	CONSTRAINT fk_asm_blocker_reporter FOREIGN KEY (reported_by) REFERENCES users (id),
	CONSTRAINT fk_asm_blocker_resolver FOREIGN KEY (resolved_by) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS idx_asm_blocker_task ON assembly_blockers (task_id);
CREATE INDEX IF NOT EXISTS idx_asm_blocker_status ON assembly_blockers (tenant_id, status);
CREATE INDEX IF NOT EXISTS idx_asm_blocker_type ON assembly_blockers (tenant_id, blocker_type);

CREATE TABLE IF NOT EXISTS shipment_orders (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER,
	shipment_no VARCHAR(50) NOT NULL,
	project_id INTEGER NOT NULL,
	machine_id INTEGER,
	status VARCHAR(30) NOT NULL DEFAULT 'DRAFT',
	tech_gate_passed BOOLEAN NOT NULL DEFAULT FALSE,
	tech_gate_message VARCHAR(500),
	tech_override_active BOOLEAN NOT NULL DEFAULT FALSE,
	finance_gate_passed BOOLEAN NOT NULL DEFAULT FALSE,
	finance_gate_message VARCHAR(500),
	finance_arrears_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	finance_override_active BOOLEAN NOT NULL DEFAULT FALSE,
	finance_override_reason TEXT,
	finance_override_by INTEGER,
	finance_override_at TIMESTAMP,
	carrier_name VARCHAR(100),
	tracking_no VARCHAR(100),
	ship_date DATE,
	eta_date DATE,
	arrived_at TIMESTAMP,
	signed_by_name VARCHAR(100),
	signed_at TIMESTAMP,
	damage_note TEXT,
	field_ready BOOLEAN NOT NULL DEFAULT FALSE,
	field_task_id INTEGER,
	remark TEXT,
	created_by INTEGER,
	created_at TIMESTAMP NOT NULL,
	updated_at TIMESTAMP NOT NULL,
	CONSTRAINT uq_shipment_no_tenant UNIQUE (tenant_id, shipment_no),
	CONSTRAINT fk_ship_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_ship_project FOREIGN KEY (project_id) REFERENCES projects (id),
	CONSTRAINT fk_ship_machine FOREIGN KEY (machine_id) REFERENCES machines (id),
	CONSTRAINT fk_ship_fin_override FOREIGN KEY (finance_override_by) REFERENCES users (id),
	CONSTRAINT fk_ship_creator FOREIGN KEY (created_by) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS idx_shipment_project ON shipment_orders (tenant_id, project_id);
CREATE INDEX IF NOT EXISTS idx_shipment_machine ON shipment_orders (tenant_id, machine_id);
CREATE INDEX IF NOT EXISTS idx_shipment_status ON shipment_orders (tenant_id, status);
CREATE INDEX IF NOT EXISTS idx_shipment_field_ready ON shipment_orders (tenant_id, field_ready);

CREATE TABLE IF NOT EXISTS shipment_packing_items (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER,
	shipment_id INTEGER NOT NULL,
	category VARCHAR(40) NOT NULL,
	item_name VARCHAR(200) NOT NULL,
	box_no VARCHAR(50),
	quantity NUMERIC(12, 2) NOT NULL DEFAULT 1,
	unit VARCHAR(20) DEFAULT 'PCS',
	gross_weight_kg NUMERIC(12, 3),
	net_weight_kg NUMERIC(12, 3),
	length_cm NUMERIC(10, 2),
	width_cm NUMERIC(10, 2),
	height_cm NUMERIC(10, 2),
	checked_by_name VARCHAR(100),
	checked_at TIMESTAMP,
	remark TEXT,
	sort_order INTEGER NOT NULL DEFAULT 0,
	created_at TIMESTAMP NOT NULL,
	updated_at TIMESTAMP NOT NULL,
	CONSTRAINT fk_pack_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_pack_shipment FOREIGN KEY (shipment_id) REFERENCES shipment_orders (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_packing_shipment ON shipment_packing_items (shipment_id);
CREATE INDEX IF NOT EXISTS idx_packing_category ON shipment_packing_items (tenant_id, category);

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'production:assembly:read','查看车间装配联调进度','PRODUCTION','VIEW','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='production:assembly:read');
INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'production:assembly:write','维护车间装配联调进度','PRODUCTION','UPDATE','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='production:assembly:write');
INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'production:shipment:read','查看装箱发运签收','PRODUCTION','VIEW','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='production:shipment:read');
INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'production:shipment:write','维护装箱发运签收','PRODUCTION','UPDATE','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='production:shipment:write');
INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'production:shipment:approve_override','审批发运财务/技术特批放行','PRODUCTION','APPROVE','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='production:shipment:approve_override');

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE lower(r.role_code) IN ('admin','gm','pm','pmo_director','pmo_dir','me','ee','pmc','warehouse')
  AND p.perm_code IN (
    'production:assembly:read','production:assembly:write',
    'production:shipment:read','production:shipment:write'
  )
  AND NOT EXISTS(
    SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id
  );

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE lower(r.role_code) IN ('admin','gm','finance_manager','cfo')
  AND p.perm_code = 'production:shipment:approve_override'
  AND NOT EXISTS(
    SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id
  );
