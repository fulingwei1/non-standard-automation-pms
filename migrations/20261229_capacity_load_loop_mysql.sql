-- 跨项目多专业工程师产能负荷与防冲突排程闭环（MySQL）

CREATE TABLE IF NOT EXISTS ecl_discipline_profiles (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	engineer_id INTEGER NOT NULL,
	department_id INTEGER NULL,
	primary_discipline VARCHAR(32) NOT NULL,
	secondary_disciplines TEXT NULL,
	is_active TINYINT(1) NOT NULL DEFAULT 1,
	remark TEXT NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_ecl_discipline_engineer UNIQUE (tenant_id, engineer_id),
	CONSTRAINT fk_ecl_disc_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_ecl_disc_engineer FOREIGN KEY (engineer_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE INDEX idx_ecl_disc_tenant_dept ON ecl_discipline_profiles (tenant_id, department_id);
CREATE INDEX idx_ecl_disc_tenant_primary ON ecl_discipline_profiles (tenant_id, primary_discipline);

CREATE TABLE IF NOT EXISTS ecl_weekly_availability (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	engineer_id INTEGER NOT NULL,
	week_start DATE NOT NULL,
	base_hours DECIMAL(8, 2) NOT NULL DEFAULT 40,
	leave_hours DECIMAL(8, 2) NOT NULL DEFAULT 0,
	non_project_hours DECIMAL(8, 2) NOT NULL DEFAULT 0,
	available_hours DECIMAL(8, 2) NOT NULL DEFAULT 40,
	remark TEXT NULL,
	created_by INTEGER NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_ecl_avail_engineer_week UNIQUE (tenant_id, engineer_id, week_start),
	CONSTRAINT fk_ecl_avail_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_ecl_avail_engineer FOREIGN KEY (engineer_id) REFERENCES users (id),
	CONSTRAINT fk_ecl_avail_creator FOREIGN KEY (created_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE INDEX idx_ecl_avail_tenant_week ON ecl_weekly_availability (tenant_id, week_start);

CREATE TABLE IF NOT EXISTS ecl_week_allocations (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	engineer_id INTEGER NOT NULL,
	project_id INTEGER NOT NULL,
	discipline VARCHAR(32) NOT NULL,
	week_start DATE NOT NULL,
	planned_hours DECIMAL(8, 2) NOT NULL DEFAULT 0,
	source VARCHAR(32) NOT NULL DEFAULT 'MANUAL',
	source_ref_id INTEGER NOT NULL DEFAULT 0,
	is_field_trip TINYINT(1) NOT NULL DEFAULT 0,
	status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
	remark TEXT NULL,
	created_by INTEGER NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_ecl_alloc_key UNIQUE (tenant_id, engineer_id, project_id, discipline, week_start, source, source_ref_id),
	CONSTRAINT fk_ecl_alloc_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_ecl_alloc_engineer FOREIGN KEY (engineer_id) REFERENCES users (id),
	CONSTRAINT fk_ecl_alloc_project FOREIGN KEY (project_id) REFERENCES projects (id),
	CONSTRAINT fk_ecl_alloc_creator FOREIGN KEY (created_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE INDEX idx_ecl_alloc_tenant_week ON ecl_week_allocations (tenant_id, week_start);
CREATE INDEX idx_ecl_alloc_tenant_eng_week ON ecl_week_allocations (tenant_id, engineer_id, week_start);
CREATE INDEX idx_ecl_alloc_tenant_project ON ecl_week_allocations (tenant_id, project_id);
CREATE INDEX idx_ecl_alloc_tenant_disc ON ecl_week_allocations (tenant_id, discipline);

CREATE TABLE IF NOT EXISTS ecl_staffing_requests (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	request_no VARCHAR(50) NOT NULL,
	idempotency_key VARCHAR(64) NOT NULL,
	request_type VARCHAR(32) NOT NULL,
	status VARCHAR(20) NOT NULL DEFAULT 'DRAFT',
	engineer_id INTEGER NULL,
	discipline VARCHAR(32) NOT NULL,
	from_project_id INTEGER NULL,
	to_project_id INTEGER NOT NULL,
	from_department_id INTEGER NULL,
	to_department_id INTEGER NULL,
	week_start DATE NOT NULL,
	week_end DATE NOT NULL,
	hours_per_week DECIMAL(8, 2) NOT NULL DEFAULT 0,
	is_field_trip TINYINT(1) NOT NULL DEFAULT 0,
	estimated_cost DECIMAL(14, 2) NULL,
	vendor_name VARCHAR(200) NULL,
	reason TEXT NOT NULL,
	conflict_id INTEGER NULL,
	approver_id INTEGER NULL,
	approved_at DATETIME NULL,
	approval_note TEXT NULL,
	executed_at DATETIME NULL,
	executed_by INTEGER NULL,
	created_by INTEGER NOT NULL,
	remark TEXT NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_ecl_staffing_no UNIQUE (tenant_id, request_no),
	CONSTRAINT uq_ecl_staffing_idem UNIQUE (tenant_id, idempotency_key),
	CONSTRAINT fk_ecl_staff_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_ecl_staff_engineer FOREIGN KEY (engineer_id) REFERENCES users (id),
	CONSTRAINT fk_ecl_staff_from_pj FOREIGN KEY (from_project_id) REFERENCES projects (id),
	CONSTRAINT fk_ecl_staff_to_pj FOREIGN KEY (to_project_id) REFERENCES projects (id),
	CONSTRAINT fk_ecl_staff_approver FOREIGN KEY (approver_id) REFERENCES users (id),
	CONSTRAINT fk_ecl_staff_executor FOREIGN KEY (executed_by) REFERENCES users (id),
	CONSTRAINT fk_ecl_staff_creator FOREIGN KEY (created_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE INDEX idx_ecl_staffing_tenant_status ON ecl_staffing_requests (tenant_id, status);
CREATE INDEX idx_ecl_staffing_tenant_type ON ecl_staffing_requests (tenant_id, request_type);

CREATE TABLE IF NOT EXISTS ecl_conflict_records (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	conflict_no VARCHAR(50) NOT NULL,
	conflict_type VARCHAR(32) NOT NULL,
	engineer_id INTEGER NOT NULL,
	discipline VARCHAR(32) NULL,
	week_start DATE NULL,
	overlap_start DATE NULL,
	overlap_end DATE NULL,
	excess_hours DECIMAL(8, 2) NOT NULL DEFAULT 0,
	project_ids TEXT NULL,
	detail_json TEXT NULL,
	status VARCHAR(20) NOT NULL DEFAULT 'OPEN',
	staffing_request_id INTEGER NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT fk_ecl_conflict_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_ecl_conflict_engineer FOREIGN KEY (engineer_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE INDEX idx_ecl_conflict_tenant_status ON ecl_conflict_records (tenant_id, status);
CREATE INDEX idx_ecl_conflict_tenant_eng ON ecl_conflict_records (tenant_id, engineer_id);
CREATE INDEX idx_ecl_conflict_tenant_week ON ecl_conflict_records (tenant_id, week_start);

CREATE TABLE IF NOT EXISTS ecl_staffing_audits (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	action VARCHAR(40) NOT NULL,
	request_id INTEGER NOT NULL,
	request_token VARCHAR(64) NOT NULL,
	actor_id INTEGER NOT NULL,
	detail TEXT NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_ecl_staffing_audit_idem UNIQUE (tenant_id, action, request_id, request_token),
	CONSTRAINT fk_ecl_audit_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_ecl_audit_actor FOREIGN KEY (actor_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE INDEX idx_ecl_staffing_audit_req ON ecl_staffing_audits (tenant_id, request_id);

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'capacity_load:read','查看工程师产能负荷热力图与冲突','CAPACITY_LOAD','VIEW',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='capacity_load:read');
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'capacity_load:write','维护产能分配/可用工时并检测冲突','CAPACITY_LOAD','EDIT',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='capacity_load:write');
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'capacity_load:request','发起借调/外包补位申请','CAPACITY_LOAD','CREATE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='capacity_load:request');
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'capacity_load:approve','审批借调/外包补位申请','CAPACITY_LOAD','APPROVE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='capacity_load:approve');

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE lower(r.role_code) IN ('admin','gm','pm','pmc','pmo_director','pmo_dir')
  AND p.perm_code IN (
    'capacity_load:read','capacity_load:write','capacity_load:request','capacity_load:approve'
  )
  AND NOT EXISTS(
    SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id
  );
