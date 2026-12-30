-- FAT/SAT 标准化调试点检与缺陷闭环（PostgreSQL）

CREATE TABLE IF NOT EXISTS fat_sat_checklist_templates (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	template_code VARCHAR(50) NOT NULL,
	template_name VARCHAR(200) NOT NULL,
	checklist_type VARCHAR(10) NOT NULL,
	equipment_type VARCHAR(80) NOT NULL,
	version VARCHAR(20) NOT NULL DEFAULT '1.0',
	description TEXT,
	is_active BOOLEAN NOT NULL DEFAULT TRUE,
	created_by INTEGER,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_fat_sat_tpl_code_tenant UNIQUE (tenant_id, template_code),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS ix_fat_sat_tpl_type ON fat_sat_checklist_templates (tenant_id, checklist_type);
CREATE INDEX IF NOT EXISTS ix_fat_sat_tpl_equip ON fat_sat_checklist_templates (tenant_id, equipment_type);

CREATE TABLE IF NOT EXISTS fat_sat_checklist_template_items (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	template_id INTEGER NOT NULL,
	item_code VARCHAR(50) NOT NULL,
	item_name VARCHAR(200) NOT NULL,
	item_group VARCHAR(40) NOT NULL,
	standard_value VARCHAR(200),
	check_method TEXT,
	acceptance_criteria TEXT,
	unit VARCHAR(30),
	is_blocker BOOLEAN NOT NULL DEFAULT FALSE,
	sort_order INTEGER NOT NULL DEFAULT 0,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_fat_sat_tpl_item_code UNIQUE (template_id, item_code),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(template_id) REFERENCES fat_sat_checklist_templates (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_fat_sat_tpl_item_tpl ON fat_sat_checklist_template_items (template_id);

CREATE TABLE IF NOT EXISTS fat_sat_checklist_runs (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	run_no VARCHAR(50) NOT NULL,
	project_id INTEGER NOT NULL,
	machine_id INTEGER,
	template_id INTEGER NOT NULL,
	checklist_type VARCHAR(10) NOT NULL,
	equipment_type VARCHAR(80) NOT NULL,
	status VARCHAR(24) NOT NULL DEFAULT 'DRAFT',
	planned_date DATE,
	started_at TIMESTAMP WITHOUT TIME ZONE,
	completed_at TIMESTAMP WITHOUT TIME ZONE,
	created_by INTEGER,
	remark TEXT,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_fat_sat_run_no_tenant UNIQUE (tenant_id, run_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(project_id) REFERENCES projects (id),
	FOREIGN KEY(machine_id) REFERENCES machines (id),
	FOREIGN KEY(template_id) REFERENCES fat_sat_checklist_templates (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS ix_fat_sat_run_project ON fat_sat_checklist_runs (tenant_id, project_id, checklist_type);
CREATE INDEX IF NOT EXISTS ix_fat_sat_run_status ON fat_sat_checklist_runs (tenant_id, status);

CREATE TABLE IF NOT EXISTS fat_sat_checklist_results (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	run_id INTEGER NOT NULL,
	template_item_id INTEGER,
	item_code VARCHAR(50) NOT NULL,
	item_name VARCHAR(200) NOT NULL,
	item_group VARCHAR(40) NOT NULL,
	standard_value VARCHAR(200),
	actual_value VARCHAR(200),
	unit VARCHAR(30),
	result_status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
	is_blocker BOOLEAN NOT NULL DEFAULT FALSE,
	photo_urls TEXT,
	checked_by INTEGER,
	checked_at TIMESTAMP WITHOUT TIME ZONE,
	remark TEXT,
	sort_order INTEGER NOT NULL DEFAULT 0,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_fat_sat_result_item UNIQUE (run_id, item_code),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(run_id) REFERENCES fat_sat_checklist_runs (id) ON DELETE CASCADE,
	FOREIGN KEY(template_item_id) REFERENCES fat_sat_checklist_template_items (id),
	FOREIGN KEY(checked_by) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS ix_fat_sat_result_run ON fat_sat_checklist_results (run_id);
CREATE INDEX IF NOT EXISTS ix_fat_sat_result_status ON fat_sat_checklist_results (run_id, result_status);

CREATE TABLE IF NOT EXISTS fat_sat_defects (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	defect_no VARCHAR(50) NOT NULL,
	run_id INTEGER NOT NULL,
	result_id INTEGER NOT NULL,
	title VARCHAR(200) NOT NULL,
	description TEXT,
	is_blocker BOOLEAN NOT NULL DEFAULT FALSE,
	status VARCHAR(20) NOT NULL DEFAULT 'OPEN',
	assignee_id INTEGER,
	due_date DATE,
	closed_at TIMESTAMP WITHOUT TIME ZONE,
	recheck_conclusion TEXT,
	rechecked_by INTEGER,
	created_by INTEGER,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_fat_sat_defect_no_tenant UNIQUE (tenant_id, defect_no),
	CONSTRAINT uq_fat_sat_defect_result UNIQUE (result_id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(run_id) REFERENCES fat_sat_checklist_runs (id) ON DELETE CASCADE,
	FOREIGN KEY(result_id) REFERENCES fat_sat_checklist_results (id) ON DELETE CASCADE,
	FOREIGN KEY(assignee_id) REFERENCES users (id),
	FOREIGN KEY(rechecked_by) REFERENCES users (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS ix_fat_sat_defect_status ON fat_sat_defects (tenant_id, status);
CREATE INDEX IF NOT EXISTS ix_fat_sat_defect_run ON fat_sat_defects (run_id);

CREATE TABLE IF NOT EXISTS fat_sat_releases (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	release_no VARCHAR(50) NOT NULL,
	run_id INTEGER NOT NULL,
	checklist_type VARCHAR(10) NOT NULL,
	status VARCHAR(24) NOT NULL DEFAULT 'PENDING',
	internal_signer_id INTEGER,
	internal_signed_at TIMESTAMP WITHOUT TIME ZONE,
	internal_signature_digest VARCHAR(64),
	customer_signer_name VARCHAR(100),
	customer_signed_at TIMESTAMP WITHOUT TIME ZONE,
	customer_signature_digest VARCHAR(64),
	released_at TIMESTAMP WITHOUT TIME ZONE,
	export_snapshot TEXT,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_fat_sat_release_no_tenant UNIQUE (tenant_id, release_no),
	CONSTRAINT uq_fat_sat_release_run UNIQUE (run_id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(run_id) REFERENCES fat_sat_checklist_runs (id) ON DELETE CASCADE,
	FOREIGN KEY(internal_signer_id) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS ix_fat_sat_release_type ON fat_sat_releases (tenant_id, checklist_type, status);

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'fat_sat_checklist:read','查看FAT/SAT点检','FAT_SAT_CHECKLIST','VIEW','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='fat_sat_checklist:read');
INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'fat_sat_checklist:create','创建FAT/SAT点检执行单','FAT_SAT_CHECKLIST','CREATE','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='fat_sat_checklist:create');
INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'fat_sat_checklist:update','更新FAT/SAT点检结果','FAT_SAT_CHECKLIST','UPDATE','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='fat_sat_checklist:update');
INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'fat_sat_checklist:manage','管理FAT/SAT点检模板','FAT_SAT_CHECKLIST','MANAGE','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='fat_sat_checklist:manage');
INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'fat_sat_checklist:sign','FAT/SAT双签放行','FAT_SAT_CHECKLIST','APPROVE','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='fat_sat_checklist:sign');

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE lower(r.role_code) IN ('admin','gm','qa_mgr','quality_mgr','pmo_director','engineer')
  AND p.perm_code IN (
    'fat_sat_checklist:read','fat_sat_checklist:create','fat_sat_checklist:update',
    'fat_sat_checklist:manage','fat_sat_checklist:sign'
  )
  AND NOT EXISTS(
    SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id
  );
