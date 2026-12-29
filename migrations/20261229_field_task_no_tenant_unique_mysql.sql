-- F13 follow-up: field_tasks.task_no 唯一约束改为 (tenant_id, task_no)

-- 移除旧的全局唯一索引（SQLAlchemy unique=True / 历史命名均尝试）
ALTER TABLE field_tasks DROP INDEX task_no;
ALTER TABLE field_tasks DROP INDEX ix_field_tasks_task_no;
ALTER TABLE field_tasks DROP INDEX uq_field_tasks_task_no;
ALTER TABLE field_tasks DROP INDEX field_tasks_task_no;

-- 按租户复合唯一
ALTER TABLE field_tasks
	ADD CONSTRAINT uq_field_task_no_tenant UNIQUE (tenant_id, task_no);
