-- 公司级全面预算管理（Enterprise Budgeting）— MySQL

CREATE TABLE IF NOT EXISTS enterprise_budget_plans (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	plan_no VARCHAR(40) NOT NULL COMMENT '编制单号',
	fiscal_year INTEGER NOT NULL COMMENT '财年',
	scope_level VARCHAR(20) NOT NULL COMMENT 'COMPANY/DEPARTMENT',
	department_id INTEGER NULL COMMENT '部门ID',
	department_name VARCHAR(100) NULL COMMENT '部门名称快照',
	version_label VARCHAR(20) NOT NULL DEFAULT 'V1' COMMENT '版本标签',
	version_no INTEGER NOT NULL DEFAULT 1 COMMENT '版本序号',
	status VARCHAR(30) NOT NULL DEFAULT 'DRAFT' COMMENT '状态',
	title VARCHAR(200) NOT NULL COMMENT '编制标题',
	remark TEXT NULL COMMENT '备注',
	created_by INTEGER NOT NULL COMMENT '编制人',
	submitted_by INTEGER NULL COMMENT '提交人',
	submitted_at DATETIME NULL COMMENT '提交时间',
	approved_by INTEGER NULL COMMENT '审批人',
	approved_at DATETIME NULL COMMENT '审批时间',
	approval_note TEXT NULL COMMENT '审批意见',
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_eb_plan_no UNIQUE (tenant_id, plan_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(department_id) REFERENCES departments (id),
	FOREIGN KEY(created_by) REFERENCES users (id),
	FOREIGN KEY(submitted_by) REFERENCES users (id),
	FOREIGN KEY(approved_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='公司级全面预算编制版本';

CREATE INDEX ix_eb_plan_tenant_year ON enterprise_budget_plans (tenant_id, fiscal_year);
CREATE INDEX ix_eb_plan_status ON enterprise_budget_plans (tenant_id, status);

CREATE TABLE IF NOT EXISTS enterprise_budget_lines (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	plan_id INTEGER NOT NULL COMMENT '编制版本ID',
	account_pool VARCHAR(30) NOT NULL COMMENT '科目池',
	period_type VARCHAR(10) NOT NULL COMMENT 'YEAR/QUARTER/MONTH',
	period_key VARCHAR(20) NOT NULL COMMENT '期间键',
	budget_amount NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '预算额度',
	reserved_amount NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '占用冻结',
	actual_amount NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '实际入账',
	remark VARCHAR(500) NULL COMMENT '备注',
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_eb_line_period UNIQUE (plan_id, account_pool, period_type, period_key),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(plan_id) REFERENCES enterprise_budget_plans (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='全面预算科目行';

CREATE INDEX ix_eb_line_tenant_pool ON enterprise_budget_lines (tenant_id, account_pool);

CREATE TABLE IF NOT EXISTS enterprise_budget_thresholds (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	yellow_pct NUMERIC(5, 2) NOT NULL DEFAULT 80 COMMENT '黄灯阈值%',
	red_pct NUMERIC(5, 2) NOT NULL DEFAULT 100 COMMENT '红灯阈值%',
	hard_block TINYINT(1) NOT NULL DEFAULT 1 COMMENT '是否硬拦截',
	is_active TINYINT(1) NOT NULL DEFAULT 1 COMMENT '是否启用',
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_eb_threshold_tenant UNIQUE (tenant_id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='全面预算预警阈值';

CREATE TABLE IF NOT EXISTS enterprise_budget_reservations (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	line_id INTEGER NOT NULL COMMENT '科目行ID',
	amount NUMERIC(14, 2) NOT NULL COMMENT '金额',
	status VARCHAR(20) NOT NULL DEFAULT 'RESERVED' COMMENT '状态',
	ref_type VARCHAR(50) NOT NULL COMMENT '业务引用类型',
	ref_id VARCHAR(64) NOT NULL COMMENT '业务引用ID',
	remark VARCHAR(500) NULL COMMENT '备注',
	created_by INTEGER NOT NULL COMMENT '操作人',
	posted_at DATETIME NULL COMMENT '核销时间',
	released_at DATETIME NULL COMMENT '释放时间',
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(line_id) REFERENCES enterprise_budget_lines (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='全面预算占用核销台账';

CREATE INDEX ix_eb_res_tenant_line ON enterprise_budget_reservations (tenant_id, line_id);
CREATE INDEX ix_eb_res_ref ON enterprise_budget_reservations (tenant_id, ref_type, ref_id);

CREATE TABLE IF NOT EXISTS enterprise_budget_adjustments (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	adjustment_no VARCHAR(40) NOT NULL COMMENT '申请单号',
	adjustment_type VARCHAR(30) NOT NULL COMMENT '调剂类型',
	fiscal_year INTEGER NOT NULL COMMENT '财年',
	from_line_id INTEGER NULL COMMENT '调出科目行',
	to_line_id INTEGER NOT NULL COMMENT '调入科目行',
	amount NUMERIC(14, 2) NOT NULL COMMENT '金额',
	status VARCHAR(30) NOT NULL DEFAULT 'DRAFT' COMMENT '状态',
	reason TEXT NOT NULL COMMENT '申请原因',
	created_by INTEGER NOT NULL COMMENT '申请人',
	submitted_at DATETIME NULL COMMENT '提交时间',
	approved_by INTEGER NULL COMMENT '审批人',
	approved_at DATETIME NULL COMMENT '审批时间',
	approval_note TEXT NULL COMMENT '审批意见',
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_eb_adj_no UNIQUE (tenant_id, adjustment_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(from_line_id) REFERENCES enterprise_budget_lines (id),
	FOREIGN KEY(to_line_id) REFERENCES enterprise_budget_lines (id),
	FOREIGN KEY(created_by) REFERENCES users (id),
	FOREIGN KEY(approved_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='全面预算调剂追加申请';

CREATE INDEX ix_eb_adj_status ON enterprise_budget_adjustments (tenant_id, status);

CREATE TABLE IF NOT EXISTS enterprise_budget_audit_logs (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	action VARCHAR(50) NOT NULL COMMENT '动作',
	entity_type VARCHAR(50) NOT NULL COMMENT '实体类型',
	entity_id INTEGER NOT NULL COMMENT '实体ID',
	actor_id INTEGER NOT NULL COMMENT '操作人',
	detail TEXT NULL COMMENT '详情JSON',
	created_at DATETIME NOT NULL COMMENT '创建时间',
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(actor_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='全面预算不可变审计日志';

CREATE INDEX ix_eb_audit_tenant_entity ON enterprise_budget_audit_logs (tenant_id, entity_type, entity_id);
CREATE INDEX ix_eb_audit_created ON enterprise_budget_audit_logs (tenant_id, created_at);

INSERT INTO api_permissions (tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system)
SELECT NULL, 'enterprise_budget:read', '全面预算查看', 'ENTERPRISE_BUDGET', 'VIEW', 'API', 1, 1
FROM DUAL
WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'enterprise_budget:read');

INSERT INTO api_permissions (tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system)
SELECT NULL, 'enterprise_budget:create', '全面预算编制', 'ENTERPRISE_BUDGET', 'CREATE', 'API', 1, 1
FROM DUAL
WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'enterprise_budget:create');

INSERT INTO api_permissions (tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system)
SELECT NULL, 'enterprise_budget:update', '全面预算更新', 'ENTERPRISE_BUDGET', 'UPDATE', 'API', 1, 1
FROM DUAL
WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'enterprise_budget:update');

INSERT INTO api_permissions (tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system)
SELECT NULL, 'enterprise_budget:approve', '全面预算审批', 'ENTERPRISE_BUDGET', 'APPROVE', 'API', 1, 1
FROM DUAL
WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'enterprise_budget:approve');
