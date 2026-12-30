-- 毛利瀑布穿透 + 终验复盘闭环（PostgreSQL）

CREATE TABLE IF NOT EXISTS project_post_mortems (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL REFERENCES tenants (id),
	project_id INTEGER NOT NULL REFERENCES projects (id),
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
	feed_back_to_presale BOOLEAN NOT NULL DEFAULT FALSE,
	allocation_scheme VARCHAR(40),
	created_by INTEGER REFERENCES users (id),
	updated_by INTEGER REFERENCES users (id),
	reviewed_by INTEGER REFERENCES users (id),
	reviewed_at TIMESTAMP,
	remark VARCHAR(500),
	created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
	updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
	CONSTRAINT uq_project_post_mortem_report_no UNIQUE (tenant_id, report_no)
);

CREATE INDEX IF NOT EXISTS ix_project_post_mortem_tenant_project
	ON project_post_mortems (tenant_id, project_id);
CREATE INDEX IF NOT EXISTS ix_project_post_mortem_status
	ON project_post_mortems (tenant_id, status);

INSERT INTO api_permissions (
	tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system, created_at, updated_at
) VALUES
(NULL, 'finance:margin_waterfall:read', '查看毛利瀑布穿透', 'FINANCE', 'VIEW', 'API', TRUE, TRUE, NOW(), NOW()),
(NULL, 'project:post_mortem:read', '查看项目复盘报告', 'PROJECT', 'VIEW', 'API', TRUE, TRUE, NOW(), NOW()),
(NULL, 'project:post_mortem:write', '编写项目复盘报告', 'PROJECT', 'EDIT', 'API', TRUE, TRUE, NOW(), NOW()),
(NULL, 'project:post_mortem:approve', '定稿项目复盘报告', 'PROJECT', 'APPROVE', 'API', TRUE, TRUE, NOW(), NOW())
ON CONFLICT DO NOTHING;
