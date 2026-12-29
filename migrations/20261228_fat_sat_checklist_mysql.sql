-- FAT/SAT 标准化调试点检与缺陷闭环（MySQL）

CREATE TABLE IF NOT EXISTS fat_sat_checklist_templates (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	template_code VARCHAR(50) NOT NULL COMMENT '模板编码',
	template_name VARCHAR(200) NOT NULL COMMENT '模板名称',
	checklist_type VARCHAR(10) NOT NULL COMMENT 'FAT/SAT',
	equipment_type VARCHAR(80) NOT NULL COMMENT '设备类型',
	version VARCHAR(20) NOT NULL DEFAULT '1.0' COMMENT '版本号',
	description TEXT COMMENT '模板说明',
	is_active TINYINT(1) NOT NULL DEFAULT 1 COMMENT '是否启用',
	created_by INTEGER COMMENT '创建人',
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_fat_sat_tpl_code_tenant UNIQUE (tenant_id, template_code),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(created_by) REFERENCES users (id),
	INDEX ix_fat_sat_tpl_type (tenant_id, checklist_type),
	INDEX ix_fat_sat_tpl_equip (tenant_id, equipment_type)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='FAT/SAT点检模板';

CREATE TABLE IF NOT EXISTS fat_sat_checklist_template_items (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	template_id INTEGER NOT NULL COMMENT '模板ID',
	item_code VARCHAR(50) NOT NULL COMMENT '检查项编码',
	item_name VARCHAR(200) NOT NULL COMMENT '检查项名称',
	item_group VARCHAR(40) NOT NULL COMMENT '分组编码',
	standard_value VARCHAR(200) COMMENT '标准值',
	check_method TEXT COMMENT '检查方法',
	acceptance_criteria TEXT COMMENT '判定标准',
	unit VARCHAR(30) COMMENT '单位',
	is_blocker TINYINT(1) NOT NULL DEFAULT 0 COMMENT '是否强制阻塞项',
	sort_order INTEGER NOT NULL DEFAULT 0 COMMENT '排序',
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_fat_sat_tpl_item_code UNIQUE (template_id, item_code),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(template_id) REFERENCES fat_sat_checklist_templates (id) ON DELETE CASCADE,
	INDEX ix_fat_sat_tpl_item_tpl (template_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='FAT/SAT点检模板项';

CREATE TABLE IF NOT EXISTS fat_sat_checklist_runs (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	run_no VARCHAR(50) NOT NULL COMMENT '执行单号',
	project_id INTEGER NOT NULL COMMENT '项目ID',
	machine_id INTEGER COMMENT '机台ID',
	template_id INTEGER NOT NULL COMMENT '模板ID',
	checklist_type VARCHAR(10) NOT NULL COMMENT 'FAT/SAT',
	equipment_type VARCHAR(80) NOT NULL COMMENT '设备类型快照',
	status VARCHAR(24) NOT NULL DEFAULT 'DRAFT' COMMENT '执行状态',
	planned_date DATE COMMENT '计划日期',
	started_at DATETIME COMMENT '开始时间',
	completed_at DATETIME COMMENT '完成时间',
	created_by INTEGER COMMENT '创建人',
	remark TEXT COMMENT '备注',
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_fat_sat_run_no_tenant UNIQUE (tenant_id, run_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(project_id) REFERENCES projects (id),
	FOREIGN KEY(machine_id) REFERENCES machines (id),
	FOREIGN KEY(template_id) REFERENCES fat_sat_checklist_templates (id),
	FOREIGN KEY(created_by) REFERENCES users (id),
	INDEX ix_fat_sat_run_project (tenant_id, project_id, checklist_type),
	INDEX ix_fat_sat_run_status (tenant_id, status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='FAT/SAT点检执行单';

CREATE TABLE IF NOT EXISTS fat_sat_checklist_results (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	run_id INTEGER NOT NULL COMMENT '执行单ID',
	template_item_id INTEGER COMMENT '模板项ID',
	item_code VARCHAR(50) NOT NULL COMMENT '检查项编码',
	item_name VARCHAR(200) NOT NULL COMMENT '检查项名称',
	item_group VARCHAR(40) NOT NULL COMMENT '分组编码',
	standard_value VARCHAR(200) COMMENT '标准值',
	actual_value VARCHAR(200) COMMENT '实测值',
	unit VARCHAR(30) COMMENT '单位',
	result_status VARCHAR(20) NOT NULL DEFAULT 'PENDING' COMMENT '判定',
	is_blocker TINYINT(1) NOT NULL DEFAULT 0 COMMENT '是否强制阻塞项',
	photo_urls TEXT COMMENT '现场照片/附件URL',
	checked_by INTEGER COMMENT '检测人',
	checked_at DATETIME COMMENT '检测时间',
	remark TEXT COMMENT '备注',
	sort_order INTEGER NOT NULL DEFAULT 0 COMMENT '排序',
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_fat_sat_result_item UNIQUE (run_id, item_code),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(run_id) REFERENCES fat_sat_checklist_runs (id) ON DELETE CASCADE,
	FOREIGN KEY(template_item_id) REFERENCES fat_sat_checklist_template_items (id),
	FOREIGN KEY(checked_by) REFERENCES users (id),
	INDEX ix_fat_sat_result_run (run_id),
	INDEX ix_fat_sat_result_status (run_id, result_status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='FAT/SAT点检实测结果';

CREATE TABLE IF NOT EXISTS fat_sat_defects (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	defect_no VARCHAR(50) NOT NULL COMMENT '缺陷单号',
	run_id INTEGER NOT NULL COMMENT '执行单ID',
	result_id INTEGER NOT NULL COMMENT '结果项ID',
	title VARCHAR(200) NOT NULL COMMENT '缺陷标题',
	description TEXT COMMENT '缺陷描述',
	is_blocker TINYINT(1) NOT NULL DEFAULT 0 COMMENT '是否强制阻塞项',
	status VARCHAR(20) NOT NULL DEFAULT 'OPEN' COMMENT '缺陷状态',
	assignee_id INTEGER COMMENT '责任人',
	due_date DATE COMMENT '截止日',
	closed_at DATETIME COMMENT '关闭时间',
	recheck_conclusion TEXT COMMENT '复检结论',
	rechecked_by INTEGER COMMENT '复检人',
	created_by INTEGER COMMENT '创建人',
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_fat_sat_defect_no_tenant UNIQUE (tenant_id, defect_no),
	CONSTRAINT uq_fat_sat_defect_result UNIQUE (result_id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(run_id) REFERENCES fat_sat_checklist_runs (id) ON DELETE CASCADE,
	FOREIGN KEY(result_id) REFERENCES fat_sat_checklist_results (id) ON DELETE CASCADE,
	FOREIGN KEY(assignee_id) REFERENCES users (id),
	FOREIGN KEY(rechecked_by) REFERENCES users (id),
	FOREIGN KEY(created_by) REFERENCES users (id),
	INDEX ix_fat_sat_defect_status (tenant_id, status),
	INDEX ix_fat_sat_defect_run (run_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='FAT/SAT缺陷闭环单';

CREATE TABLE IF NOT EXISTS fat_sat_releases (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	release_no VARCHAR(50) NOT NULL COMMENT '放行单号',
	run_id INTEGER NOT NULL COMMENT '执行单ID',
	checklist_type VARCHAR(10) NOT NULL COMMENT 'FAT/SAT',
	status VARCHAR(24) NOT NULL DEFAULT 'PENDING' COMMENT '放行状态',
	internal_signer_id INTEGER COMMENT '内部签字人',
	internal_signed_at DATETIME COMMENT '内部签字时间',
	internal_signature_digest VARCHAR(64) COMMENT '内部签名摘要',
	customer_signer_name VARCHAR(100) COMMENT '客户代表姓名',
	customer_signed_at DATETIME COMMENT '客户签字时间',
	customer_signature_digest VARCHAR(64) COMMENT '客户签名摘要',
	released_at DATETIME COMMENT '放行完成时间',
	export_snapshot TEXT COMMENT '导出清单快照JSON',
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_fat_sat_release_no_tenant UNIQUE (tenant_id, release_no),
	CONSTRAINT uq_fat_sat_release_run UNIQUE (run_id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(run_id) REFERENCES fat_sat_checklist_runs (id) ON DELETE CASCADE,
	FOREIGN KEY(internal_signer_id) REFERENCES users (id),
	INDEX ix_fat_sat_release_type (tenant_id, checklist_type, status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='FAT/SAT双签放行单';

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'fat_sat_checklist:read','查看FAT/SAT点检','FAT_SAT_CHECKLIST','VIEW',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='fat_sat_checklist:read');
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'fat_sat_checklist:create','创建FAT/SAT点检执行单','FAT_SAT_CHECKLIST','CREATE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='fat_sat_checklist:create');
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'fat_sat_checklist:update','更新FAT/SAT点检结果','FAT_SAT_CHECKLIST','UPDATE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='fat_sat_checklist:update');
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'fat_sat_checklist:manage','管理FAT/SAT点检模板','FAT_SAT_CHECKLIST','MANAGE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='fat_sat_checklist:manage');
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'fat_sat_checklist:sign','FAT/SAT双签放行','FAT_SAT_CHECKLIST','APPROVE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='fat_sat_checklist:sign');

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE LOWER(r.role_code) IN ('admin','gm','qa_mgr','quality_mgr','pmo_director','engineer')
  AND p.perm_code IN (
    'fat_sat_checklist:read','fat_sat_checklist:create','fat_sat_checklist:update',
    'fat_sat_checklist:manage','fat_sat_checklist:sign'
  )
  AND NOT EXISTS(
    SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id
  );
