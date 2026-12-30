-- 毛利瀑布穿透 + 终验复盘闭环（MySQL）

CREATE TABLE IF NOT EXISTS project_post_mortems (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	project_id INTEGER NOT NULL COMMENT '项目ID',
	report_no VARCHAR(40) NOT NULL COMMENT '复盘报告编号',
	status VARCHAR(20) NOT NULL DEFAULT 'DRAFT' COMMENT 'DRAFT/IN_REVIEW/APPROVED',
	contracted_margin_amount NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '签约基准毛利',
	contracted_margin_rate NUMERIC(8, 4) NOT NULL DEFAULT 0 COMMENT '签约毛利率(%)',
	actual_margin_amount NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '实际终验毛利',
	actual_margin_rate NUMERIC(8, 4) NOT NULL DEFAULT 0 COMMENT '实际毛利率(%)',
	margin_erosion_amount NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '毛利滑坡金额',
	after_sales_expense NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '终验后售后期间费用(不进COGS)',
	module_reuse_rate NUMERIC(8, 4) NULL COMMENT '模块复用率(%)',
	waterfall_snapshot_json TEXT NULL COMMENT '毛利瀑布完整快照 JSON',
	top_overrun_items_json TEXT NULL COMMENT 'Top5 成本超支项 JSON',
	top_delay_reasons_json TEXT NULL COMMENT 'Top3 延期原因 JSON',
	leak_attribution_json TEXT NULL COMMENT '五大漏损归因 JSON',
	lessons_learned TEXT NULL COMMENT '经验教训',
	improvement_actions TEXT NULL COMMENT '改进动作',
	feed_back_to_presale TINYINT(1) NOT NULL DEFAULT 0 COMMENT '是否反哺售前报价参考',
	allocation_scheme VARCHAR(40) NULL COMMENT '生成时三费分摊口径',
	created_by INTEGER NULL COMMENT '创建人',
	updated_by INTEGER NULL COMMENT '更新人',
	reviewed_by INTEGER NULL COMMENT '评审人',
	reviewed_at DATETIME NULL COMMENT '评审定稿时间',
	remark VARCHAR(500) NULL COMMENT '备注',
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_project_post_mortem_report_no UNIQUE (tenant_id, report_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(project_id) REFERENCES projects (id),
	FOREIGN KEY(created_by) REFERENCES users (id),
	FOREIGN KEY(updated_by) REFERENCES users (id),
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='项目终验复盘报告';

CREATE INDEX ix_project_post_mortem_tenant_project
	ON project_post_mortems (tenant_id, project_id);
CREATE INDEX ix_project_post_mortem_status
	ON project_post_mortems (tenant_id, status);

INSERT IGNORE INTO api_permissions (
	tenant_id, perm_code, perm_name, module, action, permission_type, is_active, is_system
) VALUES
(NULL, 'finance:margin_waterfall:read', '查看毛利瀑布穿透', 'FINANCE', 'VIEW', 'API', 1, 1),
(NULL, 'project:post_mortem:read', '查看项目复盘报告', 'PROJECT', 'VIEW', 'API', 1, 1),
(NULL, 'project:post_mortem:write', '编写项目复盘报告', 'PROJECT', 'EDIT', 'API', 1, 1),
(NULL, 'project:post_mortem:approve', '定稿项目复盘报告', 'PROJECT', 'APPROVE', 'API', 1, 1);
