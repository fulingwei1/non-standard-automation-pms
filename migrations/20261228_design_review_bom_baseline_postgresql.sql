-- 设计评审门禁 + BOM 发布基线（PostgreSQL）

CREATE TABLE IF NOT EXISTS design_review_gates (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	review_no VARCHAR(40) NOT NULL,
	title VARCHAR(200) NOT NULL,
	project_id INTEGER NOT NULL,
	machine_id INTEGER,
	bom_id INTEGER,
	status VARCHAR(24) NOT NULL DEFAULT 'DRAFT',
	remark TEXT,
	created_by INTEGER NOT NULL,
	submitted_at TIMESTAMP WITHOUT TIME ZONE,
	completed_at TIMESTAMP WITHOUT TIME ZONE,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_drg_tenant_review_no UNIQUE (tenant_id, review_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(project_id) REFERENCES projects (id),
	FOREIGN KEY(machine_id) REFERENCES machines (id),
	FOREIGN KEY(bom_id) REFERENCES bom_headers (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_drg_tenant_project ON design_review_gates (tenant_id, project_id);
CREATE INDEX IF NOT EXISTS ix_drg_tenant_status ON design_review_gates (tenant_id, status);

CREATE TABLE IF NOT EXISTS design_review_signoffs (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	review_id INTEGER NOT NULL,
	discipline VARCHAR(20) NOT NULL,
	assignee_id INTEGER NOT NULL,
	conclusion VARCHAR(20) NOT NULL DEFAULT 'PENDING',
	comments TEXT,
	signed_by INTEGER,
	signed_at TIMESTAMP WITHOUT TIME ZONE,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_drg_signoff_discipline UNIQUE (review_id, discipline),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(review_id) REFERENCES design_review_gates (id),
	FOREIGN KEY(assignee_id) REFERENCES users (id),
	FOREIGN KEY(signed_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_drg_signoff_assignee ON design_review_signoffs (tenant_id, assignee_id, conclusion);

CREATE TABLE IF NOT EXISTS bom_baselines (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	baseline_no VARCHAR(40) NOT NULL,
	version VARCHAR(20) NOT NULL,
	project_id INTEGER NOT NULL,
	machine_id INTEGER,
	bom_id INTEGER NOT NULL,
	design_review_id INTEGER NOT NULL,
	status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
	bom_no VARCHAR(50) NOT NULL,
	bom_name VARCHAR(200) NOT NULL,
	bom_version VARCHAR(20),
	total_items INTEGER NOT NULL DEFAULT 0,
	total_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	frozen_by INTEGER NOT NULL,
	frozen_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	voided_by INTEGER,
	voided_at TIMESTAMP WITHOUT TIME ZONE,
	void_reason VARCHAR(500),
	remark TEXT,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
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
);

CREATE INDEX IF NOT EXISTS ix_bom_bl_tenant_project ON bom_baselines (tenant_id, project_id);
CREATE INDEX IF NOT EXISTS ix_bom_bl_tenant_status ON bom_baselines (tenant_id, status);
CREATE INDEX IF NOT EXISTS ix_bom_bl_bom ON bom_baselines (tenant_id, bom_id);

CREATE TABLE IF NOT EXISTS bom_baseline_items (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	baseline_id INTEGER NOT NULL,
	item_no INTEGER NOT NULL,
	material_id INTEGER,
	material_code VARCHAR(50) NOT NULL,
	material_name VARCHAR(200) NOT NULL,
	specification VARCHAR(500),
	brand VARCHAR(100),
	drawing_no VARCHAR(100),
	unit VARCHAR(20) DEFAULT '件',
	quantity NUMERIC(10, 4) NOT NULL,
	unit_price NUMERIC(12, 4) NOT NULL DEFAULT 0,
	amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	source_type VARCHAR(20),
	level INTEGER DEFAULT 1,
	sort_order INTEGER DEFAULT 0,
	remark TEXT,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_bom_bl_item_no UNIQUE (baseline_id, item_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(baseline_id) REFERENCES bom_baselines (id),
	FOREIGN KEY(material_id) REFERENCES materials (id)
);

CREATE INDEX IF NOT EXISTS ix_bom_bl_item_code ON bom_baseline_items (baseline_id, material_code);
