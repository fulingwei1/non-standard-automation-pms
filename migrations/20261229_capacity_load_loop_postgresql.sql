-- 跨项目多专业工程师产能负荷与防冲突排程闭环（PostgreSQL）

CREATE TABLE IF NOT EXISTS ecl_discipline_profiles (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL REFERENCES tenants (id),
	engineer_id INTEGER NOT NULL REFERENCES users (id),
	department_id INTEGER,
	primary_discipline VARCHAR(32) NOT NULL,
	secondary_disciplines TEXT,
	is_active BOOLEAN NOT NULL DEFAULT TRUE,
	remark TEXT,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	CONSTRAINT uq_ecl_discipline_engineer UNIQUE (tenant_id, engineer_id)
);
CREATE INDEX IF NOT EXISTS idx_ecl_disc_tenant_dept ON ecl_discipline_profiles (tenant_id, department_id);
CREATE INDEX IF NOT EXISTS idx_ecl_disc_tenant_primary ON ecl_discipline_profiles (tenant_id, primary_discipline);

CREATE TABLE IF NOT EXISTS ecl_weekly_availability (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL REFERENCES tenants (id),
	engineer_id INTEGER NOT NULL REFERENCES users (id),
	week_start DATE NOT NULL,
	base_hours NUMERIC(8, 2) NOT NULL DEFAULT 40,
	leave_hours NUMERIC(8, 2) NOT NULL DEFAULT 0,
	non_project_hours NUMERIC(8, 2) NOT NULL DEFAULT 0,
	available_hours NUMERIC(8, 2) NOT NULL DEFAULT 40,
	remark TEXT,
	created_by INTEGER REFERENCES users (id),
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	CONSTRAINT uq_ecl_avail_engineer_week UNIQUE (tenant_id, engineer_id, week_start)
);
CREATE INDEX IF NOT EXISTS idx_ecl_avail_tenant_week ON ecl_weekly_availability (tenant_id, week_start);

CREATE TABLE IF NOT EXISTS ecl_week_allocations (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL REFERENCES tenants (id),
	engineer_id INTEGER NOT NULL REFERENCES users (id),
	project_id INTEGER NOT NULL REFERENCES projects (id),
	discipline VARCHAR(32) NOT NULL,
	week_start DATE NOT NULL,
	planned_hours NUMERIC(8, 2) NOT NULL DEFAULT 0,
	source VARCHAR(32) NOT NULL DEFAULT 'MANUAL',
	source_ref_id INTEGER NOT NULL DEFAULT 0,
	is_field_trip BOOLEAN NOT NULL DEFAULT FALSE,
	status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
	remark TEXT,
	created_by INTEGER REFERENCES users (id),
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	CONSTRAINT uq_ecl_alloc_key UNIQUE (tenant_id, engineer_id, project_id, discipline, week_start, source, source_ref_id)
);
CREATE INDEX IF NOT EXISTS idx_ecl_alloc_tenant_week ON ecl_week_allocations (tenant_id, week_start);
CREATE INDEX IF NOT EXISTS idx_ecl_alloc_tenant_eng_week ON ecl_week_allocations (tenant_id, engineer_id, week_start);
CREATE INDEX IF NOT EXISTS idx_ecl_alloc_tenant_project ON ecl_week_allocations (tenant_id, project_id);
CREATE INDEX IF NOT EXISTS idx_ecl_alloc_tenant_disc ON ecl_week_allocations (tenant_id, discipline);

CREATE TABLE IF NOT EXISTS ecl_staffing_requests (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL REFERENCES tenants (id),
	request_no VARCHAR(50) NOT NULL,
	idempotency_key VARCHAR(64) NOT NULL,
	request_type VARCHAR(32) NOT NULL,
	status VARCHAR(20) NOT NULL DEFAULT 'DRAFT',
	engineer_id INTEGER REFERENCES users (id),
	discipline VARCHAR(32) NOT NULL,
	from_project_id INTEGER REFERENCES projects (id),
	to_project_id INTEGER NOT NULL REFERENCES projects (id),
	from_department_id INTEGER,
	to_department_id INTEGER,
	week_start DATE NOT NULL,
	week_end DATE NOT NULL,
	hours_per_week NUMERIC(8, 2) NOT NULL DEFAULT 0,
	is_field_trip BOOLEAN NOT NULL DEFAULT FALSE,
	estimated_cost NUMERIC(14, 2),
	vendor_name VARCHAR(200),
	reason TEXT NOT NULL,
	conflict_id INTEGER,
	approver_id INTEGER REFERENCES users (id),
	approved_at TIMESTAMP WITHOUT TIME ZONE,
	approval_note TEXT,
	executed_at TIMESTAMP WITHOUT TIME ZONE,
	executed_by INTEGER REFERENCES users (id),
	created_by INTEGER NOT NULL REFERENCES users (id),
	remark TEXT,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	CONSTRAINT uq_ecl_staffing_no UNIQUE (tenant_id, request_no),
	CONSTRAINT uq_ecl_staffing_idem UNIQUE (tenant_id, idempotency_key)
);
CREATE INDEX IF NOT EXISTS idx_ecl_staffing_tenant_status ON ecl_staffing_requests (tenant_id, status);
CREATE INDEX IF NOT EXISTS idx_ecl_staffing_tenant_type ON ecl_staffing_requests (tenant_id, request_type);

CREATE TABLE IF NOT EXISTS ecl_conflict_records (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL REFERENCES tenants (id),
	conflict_no VARCHAR(50) NOT NULL,
	conflict_type VARCHAR(32) NOT NULL,
	engineer_id INTEGER NOT NULL REFERENCES users (id),
	discipline VARCHAR(32),
	week_start DATE,
	overlap_start DATE,
	overlap_end DATE,
	excess_hours NUMERIC(8, 2) NOT NULL DEFAULT 0,
	project_ids TEXT,
	detail_json TEXT,
	status VARCHAR(20) NOT NULL DEFAULT 'OPEN',
	staffing_request_id INTEGER,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ecl_conflict_tenant_status ON ecl_conflict_records (tenant_id, status);
CREATE INDEX IF NOT EXISTS idx_ecl_conflict_tenant_eng ON ecl_conflict_records (tenant_id, engineer_id);
CREATE INDEX IF NOT EXISTS idx_ecl_conflict_tenant_week ON ecl_conflict_records (tenant_id, week_start);

CREATE TABLE IF NOT EXISTS ecl_staffing_audits (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL REFERENCES tenants (id),
	action VARCHAR(40) NOT NULL,
	request_id INTEGER NOT NULL,
	request_token VARCHAR(64) NOT NULL,
	actor_id INTEGER NOT NULL REFERENCES users (id),
	detail TEXT,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	CONSTRAINT uq_ecl_staffing_audit_idem UNIQUE (tenant_id, action, request_id, request_token)
);
CREATE INDEX IF NOT EXISTS idx_ecl_staffing_audit_req ON ecl_staffing_audits (tenant_id, request_id);

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'capacity_load:read','查看工程师产能负荷热力图与冲突','CAPACITY_LOAD','VIEW','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='capacity_load:read');
INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'capacity_load:write','维护产能分配/可用工时并检测冲突','CAPACITY_LOAD','EDIT','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='capacity_load:write');
INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'capacity_load:request','发起借调/外包补位申请','CAPACITY_LOAD','CREATE','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='capacity_load:request');
INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'capacity_load:approve','审批借调/外包补位申请','CAPACITY_LOAD','APPROVE','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='capacity_load:approve');

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE lower(r.role_code) IN ('admin','gm','pm','pmc','pmo_director','pmo_dir')
  AND p.perm_code IN (
    'capacity_load:read','capacity_load:write','capacity_load:request','capacity_load:approve'
  )
  AND NOT EXISTS(
    SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id
  );
