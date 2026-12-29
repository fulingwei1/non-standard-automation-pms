-- F13 follow-up: field_tasks.task_no 唯一约束改为 (tenant_id, task_no)
-- SQLite 不支持直接 DROP 列级 UNIQUE，需重建表。

PRAGMA foreign_keys=OFF;

CREATE TABLE field_tasks_new (
	id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
	tenant_id INTEGER,
	task_no VARCHAR(50) NOT NULL,
	customer_name VARCHAR(200) NOT NULL,
	project_name VARCHAR(200) NOT NULL,
	project_id INTEGER,
	machine_id INTEGER,
	phase VARCHAR(20) NOT NULL DEFAULT 'SAT',
	address VARCHAR(500) NOT NULL,
	status VARCHAR(20) DEFAULT 'pending',
	assigned_to VARCHAR(100),
	assigned_user_id INTEGER,
	scheduled_date DATE,
	progress INTEGER DEFAULT 0,
	progress_note TEXT,
	completion_signature TEXT,
	completion_time DATETIME,
	labor_budget_hours NUMERIC(10, 2) DEFAULT 0,
	travel_budget_amount NUMERIC(14, 2) DEFAULT 0,
	created_by INTEGER,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	CONSTRAINT uq_field_task_no_tenant UNIQUE (tenant_id, task_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(project_id) REFERENCES projects (id),
	FOREIGN KEY(machine_id) REFERENCES machines (id),
	FOREIGN KEY(assigned_user_id) REFERENCES users (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
);

INSERT INTO field_tasks_new (
	id, tenant_id, task_no, customer_name, project_name, project_id, machine_id,
	phase, address, status, assigned_to, assigned_user_id, scheduled_date,
	progress, progress_note, completion_signature, completion_time,
	labor_budget_hours, travel_budget_amount, created_by, created_at, updated_at
)
SELECT
	id, tenant_id, task_no, customer_name, project_name, project_id, machine_id,
	COALESCE(phase, 'SAT'), address, status, assigned_to, assigned_user_id, scheduled_date,
	progress, progress_note, completion_signature, completion_time,
	COALESCE(labor_budget_hours, 0), COALESCE(travel_budget_amount, 0), created_by,
	created_at, updated_at
FROM field_tasks;

DROP TABLE field_tasks;
ALTER TABLE field_tasks_new RENAME TO field_tasks;

CREATE INDEX IF NOT EXISTS idx_field_tasks_status ON field_tasks(status);
CREATE INDEX IF NOT EXISTS idx_field_tasks_assigned_to ON field_tasks(assigned_to);
CREATE INDEX IF NOT EXISTS idx_field_tasks_scheduled_date ON field_tasks(scheduled_date);
CREATE INDEX IF NOT EXISTS idx_field_tasks_project ON field_tasks(tenant_id, project_id);
CREATE INDEX IF NOT EXISTS idx_field_tasks_phase ON field_tasks(tenant_id, phase);
CREATE INDEX IF NOT EXISTS idx_field_tasks_assignee ON field_tasks(tenant_id, assigned_user_id);

PRAGMA foreign_keys=ON;
