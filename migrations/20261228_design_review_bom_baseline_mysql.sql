-- 设计评审门禁 + BOM 发布基线（MySQL）

CREATE TABLE IF NOT EXISTS design_review_gates (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL COMMENT '租户ID',
	review_no VARCHAR(40) NOT NULL COMMENT '评审单号',
	title VARCHAR(200) NOT NULL COMMENT '标题',
	project_id INTEGER NOT NULL COMMENT '项目ID',
	machine_id INTEGER COMMENT '设备ID',
	bom_id INTEGER COMMENT '关联草稿BOM',
	status VARCHAR(24) NOT NULL DEFAULT 'DRAFT' COMMENT '状态',
	remark TEXT COMMENT '备注',
	created_by INTEGER NOT NULL COMMENT '创建人',
	submitted_at DATETIME COMMENT '提交会签时间',
	completed_at DATETIME COMMENT '会签完成时间',
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_drg_tenant_review_no UNIQUE (tenant_id, review_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(project_id) REFERENCES projects (id),
	FOREIGN KEY(machine_id) REFERENCES machines (id),
	FOREIGN KEY(bom_id) REFERENCES bom_headers (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='设计评审门禁单';

CREATE INDEX ix_drg_tenant_project ON design_review_gates (tenant_id, project_id);
CREATE INDEX ix_drg_tenant_status ON design_review_gates (tenant_id, status);

CREATE TABLE IF NOT EXISTS design_review_signoffs (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL COMMENT '租户ID',
	review_id INTEGER NOT NULL COMMENT '评审单ID',
	discipline VARCHAR(20) NOT NULL COMMENT '专业',
	assignee_id INTEGER NOT NULL COMMENT '责任人',
	conclusion VARCHAR(20) NOT NULL DEFAULT 'PENDING' COMMENT '会签结论',
	comments TEXT COMMENT '整改意见',
	signed_by INTEGER COMMENT '实际签署人',
	signed_at DATETIME COMMENT '签署时间',
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_drg_signoff_discipline UNIQUE (review_id, discipline),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(review_id) REFERENCES design_review_gates (id),
	FOREIGN KEY(assignee_id) REFERENCES users (id),
	FOREIGN KEY(signed_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='设计评审三方会签';

CREATE INDEX ix_drg_signoff_assignee ON design_review_signoffs (tenant_id, assignee_id, conclusion);

CREATE TABLE IF NOT EXISTS bom_baselines (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL COMMENT '租户ID',
	baseline_no VARCHAR(40) NOT NULL COMMENT '基线编号',
	version VARCHAR(20) NOT NULL COMMENT '版本号',
	project_id INTEGER NOT NULL COMMENT '项目ID',
	machine_id INTEGER COMMENT '设备ID',
	bom_id INTEGER NOT NULL COMMENT '来源BOM',
	design_review_id INTEGER NOT NULL COMMENT '关联设计评审',
	status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE' COMMENT '状态',
	bom_no VARCHAR(50) NOT NULL COMMENT 'BOM编号快照',
	bom_name VARCHAR(200) NOT NULL COMMENT 'BOM名称快照',
	bom_version VARCHAR(20) COMMENT 'BOM版本快照',
	total_items INTEGER NOT NULL DEFAULT 0 COMMENT '明细行数',
	total_amount NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '总金额',
	frozen_by INTEGER NOT NULL COMMENT '冻结人',
	frozen_at DATETIME NOT NULL COMMENT '冻结时间',
	voided_by INTEGER COMMENT '作废人',
	voided_at DATETIME COMMENT '作废时间',
	void_reason VARCHAR(500) COMMENT '作废原因',
	remark TEXT COMMENT '备注',
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_bom_bl_tenant_no UNIQUE (tenant_id, baseline_no),
	CONSTRAINT uq_bom_bl_scope_ver UNIQUE (tenant_id, project_id, machine_id, version),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(project_id) REFERENCES projects (id),
	FOREIGN KEY(machine_id) REFERENCES machines (id),
	FOREIGN KEY(bom_id) REFERENCES bom_headers (id),
	FOREIGN KEY(design_review_id) REFERENCES design_review_gates (id),
	FOREIGN KEY(frozen_by) REFERENCES users (id),
	FOREIGN KEY(voided_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='BOM发布基线头';

CREATE INDEX ix_bom_bl_tenant_project ON bom_baselines (tenant_id, project_id);
CREATE INDEX ix_bom_bl_tenant_status ON bom_baselines (tenant_id, status);
CREATE INDEX ix_bom_bl_bom ON bom_baselines (tenant_id, bom_id);

CREATE TABLE IF NOT EXISTS bom_baseline_items (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL COMMENT '租户ID',
	baseline_id INTEGER NOT NULL COMMENT '基线ID',
	item_no INTEGER NOT NULL COMMENT '行号',
	material_id INTEGER COMMENT '物料ID',
	material_code VARCHAR(50) NOT NULL COMMENT '物料编码',
	material_name VARCHAR(200) NOT NULL COMMENT '物料名称',
	specification VARCHAR(500) COMMENT '规格型号',
	brand VARCHAR(100) COMMENT '品牌',
	drawing_no VARCHAR(100) COMMENT '图号',
	unit VARCHAR(20) DEFAULT '件' COMMENT '单位',
	quantity NUMERIC(10, 4) NOT NULL COMMENT '数量',
	unit_price NUMERIC(12, 4) NOT NULL DEFAULT 0 COMMENT '单价',
	amount NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '金额',
	source_type VARCHAR(20) COMMENT '来源类型',
	level INTEGER DEFAULT 1 COMMENT '层级',
	sort_order INTEGER DEFAULT 0 COMMENT '排序',
	remark TEXT COMMENT '备注',
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_bom_bl_item_no UNIQUE (baseline_id, item_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(baseline_id) REFERENCES bom_baselines (id),
	FOREIGN KEY(material_id) REFERENCES materials (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='BOM发布基线明细快照';

CREATE INDEX ix_bom_bl_item_code ON bom_baseline_items (baseline_id, material_code);
