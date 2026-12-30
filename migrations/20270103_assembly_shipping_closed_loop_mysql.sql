-- 车间装配/厂内联调进度 + 装箱发运签收闭环（MySQL）
-- 2027-01-03

CREATE TABLE IF NOT EXISTS assembly_commissioning_tasks (
	id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
	tenant_id INT NULL,
	task_no VARCHAR(50) NOT NULL,
	project_id INT NOT NULL,
	machine_id INT NULL,
	workshop_id INT NULL,
	station_name VARCHAR(100) NULL,
	stage VARCHAR(40) NOT NULL DEFAULT 'KIT_READY',
	status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
	progress_pct INT NOT NULL DEFAULT 0,
	owner_user_id INT NULL,
	owner_name VARCHAR(100) NULL,
	planned_start DATE NULL,
	planned_end DATE NULL,
	actual_start DATE NULL,
	actual_end DATE NULL,
	predicted_fat_ready_date DATE NULL,
	remark TEXT NULL,
	created_by INT NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	UNIQUE KEY uq_asm_task_no_tenant (tenant_id, task_no),
	KEY idx_asm_task_project (tenant_id, project_id),
	KEY idx_asm_task_machine (tenant_id, machine_id),
	KEY idx_asm_task_stage (tenant_id, stage),
	KEY idx_asm_task_status (tenant_id, status),
	KEY idx_asm_task_workshop (tenant_id, workshop_id),
	CONSTRAINT fk_asm_task_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_asm_task_project FOREIGN KEY (project_id) REFERENCES projects (id),
	CONSTRAINT fk_asm_task_machine FOREIGN KEY (machine_id) REFERENCES machines (id),
	CONSTRAINT fk_asm_task_workshop FOREIGN KEY (workshop_id) REFERENCES workshop (id),
	CONSTRAINT fk_asm_task_owner FOREIGN KEY (owner_user_id) REFERENCES users (id),
	CONSTRAINT fk_asm_task_creator FOREIGN KEY (created_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='装配联调任务';

CREATE TABLE IF NOT EXISTS assembly_blockers (
	id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
	tenant_id INT NULL,
	task_id INT NOT NULL,
	blocker_type VARCHAR(40) NOT NULL,
	title VARCHAR(200) NOT NULL,
	description TEXT NULL,
	station_name VARCHAR(100) NULL,
	status VARCHAR(20) NOT NULL DEFAULT 'OPEN',
	linked_issue_id INT NULL,
	linked_ref VARCHAR(100) NULL,
	reported_by INT NULL,
	reported_at DATETIME NULL,
	resolved_by INT NULL,
	resolved_at DATETIME NULL,
	resolution_note TEXT NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	KEY idx_asm_blocker_task (task_id),
	KEY idx_asm_blocker_status (tenant_id, status),
	KEY idx_asm_blocker_type (tenant_id, blocker_type),
	CONSTRAINT fk_asm_blocker_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_asm_blocker_task FOREIGN KEY (task_id) REFERENCES assembly_commissioning_tasks (id) ON DELETE CASCADE,
	CONSTRAINT fk_asm_blocker_reporter FOREIGN KEY (reported_by) REFERENCES users (id),
	CONSTRAINT fk_asm_blocker_resolver FOREIGN KEY (resolved_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='装配联调阻塞记录';

CREATE TABLE IF NOT EXISTS shipment_orders (
	id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
	tenant_id INT NULL,
	shipment_no VARCHAR(50) NOT NULL,
	project_id INT NOT NULL,
	machine_id INT NULL,
	status VARCHAR(30) NOT NULL DEFAULT 'DRAFT',
	tech_gate_passed TINYINT(1) NOT NULL DEFAULT 0,
	tech_gate_message VARCHAR(500) NULL,
	tech_override_active TINYINT(1) NOT NULL DEFAULT 0,
	finance_gate_passed TINYINT(1) NOT NULL DEFAULT 0,
	finance_gate_message VARCHAR(500) NULL,
	finance_arrears_amount DECIMAL(14, 2) NOT NULL DEFAULT 0,
	finance_override_active TINYINT(1) NOT NULL DEFAULT 0,
	finance_override_reason TEXT NULL,
	finance_override_by INT NULL,
	finance_override_at DATETIME NULL,
	carrier_name VARCHAR(100) NULL,
	tracking_no VARCHAR(100) NULL,
	ship_date DATE NULL,
	eta_date DATE NULL,
	arrived_at DATETIME NULL,
	signed_by_name VARCHAR(100) NULL,
	signed_at DATETIME NULL,
	damage_note TEXT NULL,
	field_ready TINYINT(1) NOT NULL DEFAULT 0,
	field_task_id INT NULL,
	remark TEXT NULL,
	created_by INT NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	UNIQUE KEY uq_shipment_no_tenant (tenant_id, shipment_no),
	KEY idx_shipment_project (tenant_id, project_id),
	KEY idx_shipment_machine (tenant_id, machine_id),
	KEY idx_shipment_status (tenant_id, status),
	KEY idx_shipment_field_ready (tenant_id, field_ready),
	CONSTRAINT fk_ship_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_ship_project FOREIGN KEY (project_id) REFERENCES projects (id),
	CONSTRAINT fk_ship_machine FOREIGN KEY (machine_id) REFERENCES machines (id),
	CONSTRAINT fk_ship_fin_override FOREIGN KEY (finance_override_by) REFERENCES users (id),
	CONSTRAINT fk_ship_creator FOREIGN KEY (created_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='装箱发运单';

CREATE TABLE IF NOT EXISTS shipment_packing_items (
	id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
	tenant_id INT NULL,
	shipment_id INT NOT NULL,
	category VARCHAR(40) NOT NULL,
	item_name VARCHAR(200) NOT NULL,
	box_no VARCHAR(50) NULL,
	quantity DECIMAL(12, 2) NOT NULL DEFAULT 1,
	unit VARCHAR(20) DEFAULT 'PCS',
	gross_weight_kg DECIMAL(12, 3) NULL,
	net_weight_kg DECIMAL(12, 3) NULL,
	length_cm DECIMAL(10, 2) NULL,
	width_cm DECIMAL(10, 2) NULL,
	height_cm DECIMAL(10, 2) NULL,
	checked_by_name VARCHAR(100) NULL,
	checked_at DATETIME NULL,
	remark TEXT NULL,
	sort_order INT NOT NULL DEFAULT 0,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	KEY idx_packing_shipment (shipment_id),
	KEY idx_packing_category (tenant_id, category),
	CONSTRAINT fk_pack_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_pack_shipment FOREIGN KEY (shipment_id) REFERENCES shipment_orders (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='发运装箱明细';

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'production:assembly:read','查看车间装配联调进度','PRODUCTION','VIEW',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='production:assembly:read');
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'production:assembly:write','维护车间装配联调进度','PRODUCTION','UPDATE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='production:assembly:write');
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'production:shipment:read','查看装箱发运签收','PRODUCTION','VIEW',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='production:shipment:read');
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'production:shipment:write','维护装箱发运签收','PRODUCTION','UPDATE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='production:shipment:write');
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'production:shipment:approve_override','审批发运财务/技术特批放行','PRODUCTION','APPROVE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='production:shipment:approve_override');

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE LOWER(r.role_code) IN ('admin','gm','pm','pmo_director','pmo_dir','me','ee','pmc','warehouse')
  AND p.perm_code IN (
    'production:assembly:read','production:assembly:write',
    'production:shipment:read','production:shipment:write'
  )
  AND NOT EXISTS(
    SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id
  );

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE LOWER(r.role_code) IN ('admin','gm','finance_manager','cfo')
  AND p.perm_code = 'production:shipment:approve_override'
  AND NOT EXISTS(
    SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id
  );
