-- F13 现场调试与验收移动端闭环（MySQL）


-- 扩展既有 field_tasks
ALTER TABLE field_tasks ADD COLUMN project_id INTEGER REFERENCES projects(id);
ALTER TABLE field_tasks ADD COLUMN machine_id INTEGER REFERENCES machines(id);
ALTER TABLE field_tasks ADD COLUMN phase VARCHAR(20) DEFAULT 'SAT';
ALTER TABLE field_tasks ADD COLUMN assigned_user_id INTEGER REFERENCES users(id);
ALTER TABLE field_tasks ADD COLUMN labor_budget_hours NUMERIC(10, 2) DEFAULT 0;
ALTER TABLE field_tasks ADD COLUMN travel_budget_amount NUMERIC(14, 2) DEFAULT 0;
ALTER TABLE field_tasks ADD COLUMN created_by INTEGER REFERENCES users(id);
CREATE INDEX IF NOT EXISTS idx_field_tasks_project ON field_tasks(tenant_id, project_id);
CREATE INDEX IF NOT EXISTS idx_field_tasks_phase ON field_tasks(tenant_id, phase);
CREATE INDEX IF NOT EXISTS idx_field_tasks_assignee ON field_tasks(tenant_id, assigned_user_id);

-- 扩展既有 field_issues
ALTER TABLE field_issues ADD COLUMN title VARCHAR(200);
ALTER TABLE field_issues ADD COLUMN category VARCHAR(30) DEFAULT 'MECHANICAL';
ALTER TABLE field_issues ADD COLUMN responsible_dept VARCHAR(100);
ALTER TABLE field_issues ADD COLUMN attachment_urls TEXT;
ALTER TABLE field_issues ADD COLUMN root_cause TEXT;
ALTER TABLE field_issues ADD COLUMN solution TEXT;
ALTER TABLE field_issues ADD COLUMN machine_model VARCHAR(100);
ALTER TABLE field_issues ADD COLUMN module_tag VARCHAR(100);
ALTER TABLE field_issues ADD COLUMN ecn_id INTEGER;
ALTER TABLE field_issues ADD COLUMN ecn_no VARCHAR(50);
ALTER TABLE field_issues ADD COLUMN knowledge_entry_id INTEGER;
CREATE INDEX IF NOT EXISTS idx_field_issues_category ON field_issues(tenant_id, category);
CREATE INDEX IF NOT EXISTS idx_field_issues_ecn ON field_issues(ecn_id);

CREATE TABLE IF NOT EXISTS field_checklist_items (
	id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
	tenant_id INTEGER,
	task_id INTEGER NOT NULL,
	item_code VARCHAR(50) NOT NULL,
	item_name VARCHAR(200) NOT NULL,
	item_group VARCHAR(40) DEFAULT 'GENERAL',
	result_status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
	photo_urls TEXT,
	signed_by VARCHAR(100),
	signed_at DATETIME,
	is_signed TINYINT(1) NOT NULL DEFAULT 0,
	remark TEXT,
	sort_order INTEGER NOT NULL DEFAULT 0,
	checked_by INTEGER,
	checked_at DATETIME,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	CONSTRAINT uq_field_checklist_item_code UNIQUE (task_id, item_code),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(task_id) REFERENCES field_tasks (id) ON DELETE CASCADE,
	FOREIGN KEY(checked_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE INDEX IF NOT EXISTS idx_field_checklist_task ON field_checklist_items (task_id);
CREATE INDEX IF NOT EXISTS idx_field_checklist_status ON field_checklist_items (task_id, result_status);

CREATE TABLE IF NOT EXISTS field_time_expenses (
	id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
	tenant_id INTEGER,
	task_id INTEGER NOT NULL,
	project_id INTEGER NOT NULL,
	expense_date DATE NOT NULL,
	labor_hours NUMERIC(10, 2) DEFAULT 0,
	travel_transport NUMERIC(14, 2) DEFAULT 0,
	travel_lodging NUMERIC(14, 2) DEFAULT 0,
	travel_allowance NUMERIC(14, 2) DEFAULT 0,
	travel_other NUMERIC(14, 2) DEFAULT 0,
	total_travel_amount NUMERIC(14, 2) DEFAULT 0,
	labor_cost_amount NUMERIC(14, 2) DEFAULT 0,
	remark TEXT,
	created_by INTEGER,
	project_cost_id INTEGER,
	period_expense_routed TINYINT(1) NOT NULL DEFAULT 0,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(task_id) REFERENCES field_tasks (id) ON DELETE CASCADE,
	FOREIGN KEY(project_id) REFERENCES projects (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE INDEX IF NOT EXISTS idx_field_expense_task ON field_time_expenses (task_id);
CREATE INDEX IF NOT EXISTS idx_field_expense_project ON field_time_expenses (tenant_id, project_id, expense_date);

CREATE TABLE IF NOT EXISTS field_customer_confirmations (
	id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
	tenant_id INTEGER,
	confirmation_no VARCHAR(50) NOT NULL,
	task_id INTEGER NOT NULL,
	project_id INTEGER,
	phase VARCHAR(20) NOT NULL DEFAULT 'SAT',
	signer_name VARCHAR(100) NOT NULL,
	signed_at DATETIME NOT NULL,
	signature_image TEXT,
	site_photo_urls TEXT,
	signature_digest VARCHAR(64) NOT NULL,
	remark TEXT,
	created_by INTEGER,
	acceptance_order_id INTEGER,
	linked_to_final_check TINYINT(1) NOT NULL DEFAULT 0,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	CONSTRAINT uq_field_confirmation_no_tenant UNIQUE (tenant_id, confirmation_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(task_id) REFERENCES field_tasks (id) ON DELETE CASCADE,
	FOREIGN KEY(project_id) REFERENCES projects (id),
	FOREIGN KEY(created_by) REFERENCES users (id),
	FOREIGN KEY(acceptance_order_id) REFERENCES acceptance_orders (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE INDEX IF NOT EXISTS idx_field_confirm_task ON field_customer_confirmations (task_id);
CREATE INDEX IF NOT EXISTS idx_field_confirm_project ON field_customer_confirmations (tenant_id, project_id);

CREATE TABLE IF NOT EXISTS field_commissioning_knowledge (
	id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
	tenant_id INTEGER,
	entry_no VARCHAR(50) NOT NULL,
	title VARCHAR(300) NOT NULL,
	symptom TEXT NOT NULL,
	root_cause TEXT,
	solution TEXT,
	category VARCHAR(30),
	machine_model VARCHAR(100),
	module_tag VARCHAR(100),
	source_issue_id INTEGER,
	source_task_id INTEGER,
	source_project_id INTEGER,
	tags TEXT,
	created_by INTEGER,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	CONSTRAINT uq_field_knowledge_no_tenant UNIQUE (tenant_id, entry_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(source_project_id) REFERENCES projects (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE INDEX IF NOT EXISTS idx_field_knowledge_model ON field_commissioning_knowledge (tenant_id, machine_model);
CREATE INDEX IF NOT EXISTS idx_field_knowledge_category ON field_commissioning_knowledge (tenant_id, category);

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'field_commissioning:read','查看现场调试任务','FIELD_COMMISSIONING','VIEW',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='field_commissioning:read');
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'field_commissioning:create','创建现场调试任务','FIELD_COMMISSIONING','CREATE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='field_commissioning:create');
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'field_commissioning:update','更新现场调试任务/问题上报/工时差旅','FIELD_COMMISSIONING','UPDATE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='field_commissioning:update');
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'field_commissioning:manage','管理现场调试配置','FIELD_COMMISSIONING','MANAGE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='field_commissioning:manage');
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'field_commissioning:sign','现场客户签字确认','FIELD_COMMISSIONING','APPROVE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='field_commissioning:sign');

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE LOWER(r.role_code) IN ('admin','gm','pm','pmo_director','pmo_dir','engineer','me','ee','sw')
  AND p.perm_code IN (
    'field_commissioning:read','field_commissioning:create','field_commissioning:update',
    'field_commissioning:manage','field_commissioning:sign'
  )
  AND NOT EXISTS(
    SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id
  );
