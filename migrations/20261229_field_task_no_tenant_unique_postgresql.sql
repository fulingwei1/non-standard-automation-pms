-- F13 follow-up: field_tasks.task_no 唯一约束改为 (tenant_id, task_no)

-- 移除旧的全局唯一约束/索引（幂等容错）
ALTER TABLE field_tasks DROP CONSTRAINT IF EXISTS field_tasks_task_no_key;
ALTER TABLE field_tasks DROP CONSTRAINT IF EXISTS uq_field_tasks_task_no;
DROP INDEX IF EXISTS ix_field_tasks_task_no;
DROP INDEX IF EXISTS field_tasks_task_no_key;
DROP INDEX IF EXISTS uq_field_tasks_task_no;

-- 按租户复合唯一
ALTER TABLE field_tasks
	ADD CONSTRAINT uq_field_task_no_tenant UNIQUE (tenant_id, task_no);
