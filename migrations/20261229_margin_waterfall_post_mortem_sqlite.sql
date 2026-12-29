-- 毛利瀑布穿透 + 终验复盘闭环（SQLite）

CREATE TABLE IF NOT EXISTS project_post_mortems (
	id INTEGER NOT NULL,
	tenant_id INTEGER NOT NULL,
	project_id INTEGER NOT NULL,
	report_no VARCHAR(40) NOT NULL,
	status VARCHAR(20) NOT NULL DEFAULT 'DRAFT',
	contracted_margin_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	contracted_margin_rate NUMERIC(8, 4) NOT NULL DEFAULT 0,
	actual_margin_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	actual_margin_rate NUMERIC(8, 4) NOT NULL DEFAULT 0,
	margin_erosion_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	after_sales_expense NUMERIC(14, 2) NOT NULL DEFAULT 0,
	module_reuse_rate NUMERIC(8, 4),
	waterfall_snapshot_json TEXT,
	top_overrun_items_json TEXT,
	top_delay_reasons_json TEXT,
	leak_attribution_json TEXT,
	lessons_learned TEXT,
	improvement_actions TEXT,
	feed_back_to_presale BOOLEAN NOT NULL DEFAULT 0,
	allocation_scheme VARCHAR(40),
	created_by INTEGER,
	updated_by INTEGER,
	reviewed_by INTEGER,
	reviewed_at DATETIME,
	remark VARCHAR(500),
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_project_post_mortem_report_no UNIQUE (tenant_id, report_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(project_id) REFERENCES projects (id),
	FOREIGN KEY(created_by) REFERENCES users (id),
	FOREIGN KEY(updated_by) REFERENCES users (id),
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_project_post_mortem_tenant_project
	ON project_post_mortems (tenant_id, project_id);
CREATE INDEX IF NOT EXISTS ix_project_post_mortem_status
	ON project_post_mortems (tenant_id, status);

INSERT OR IGNORE INTO api_permissions (
	tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system
) VALUES
(NULL, 'finance:margin_waterfall:read', '查看毛利瀑布穿透', 'FINANCE', 'VIEW', 'API', 1, 1),
(NULL, 'project:post_mortem:read', '查看项目复盘报告', 'PROJECT', 'VIEW', 'API', 1, 1),
(NULL, 'project:post_mortem:write', '编写项目复盘报告', 'PROJECT', 'EDIT', 'API', 1, 1),
(NULL, 'project:post_mortem:approve', '定稿项目复盘报告', 'PROJECT', 'APPROVE', 'API', 1, 1);
