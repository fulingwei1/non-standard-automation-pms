-- 车间领料/退料 ↔ 装配完工材料成本桥接（PostgreSQL）
-- 对照 ERPNext Material Issue / Work Order Costing 独立账本设计。

CREATE TABLE IF NOT EXISTS wmc_bom_quotas (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	project_id INTEGER NOT NULL,
	work_order_id INTEGER,
	machine_id INTEGER,
	material_id INTEGER NOT NULL,
	material_code VARCHAR(64) NOT NULL,
	material_name VARCHAR(200) NOT NULL DEFAULT '',
	planned_qty NUMERIC(14, 4) NOT NULL DEFAULT 0,
	unit VARCHAR(20) NOT NULL DEFAULT 'PCS',
	standard_unit_price NUMERIC(14, 4) NOT NULL DEFAULT 0,
	bom_header_id INTEGER,
	bom_item_id INTEGER,
	loss_rate_limit NUMERIC(8, 4) NOT NULL DEFAULT 0.05,
	is_active BOOLEAN NOT NULL DEFAULT TRUE,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_wmc_bom_quota UNIQUE (tenant_id, project_id, work_order_id, material_id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(project_id) REFERENCES projects (id)
);

CREATE TABLE IF NOT EXISTS wmc_issues (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	doc_no VARCHAR(40) NOT NULL,
	project_id INTEGER NOT NULL,
	work_order_id INTEGER,
	machine_id INTEGER,
	workshop_id INTEGER,
	status VARCHAR(32) NOT NULL DEFAULT 'DRAFT',
	issue_date DATE NOT NULL,
	applicant_id INTEGER NOT NULL,
	remark VARCHAR(500) NOT NULL DEFAULT '',
	blocked_reason VARCHAR(64),
	over_issue_id INTEGER,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_wmc_issue_no UNIQUE (tenant_id, doc_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(project_id) REFERENCES projects (id),
	FOREIGN KEY(applicant_id) REFERENCES users (id)
);

CREATE TABLE IF NOT EXISTS wmc_issue_lines (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	issue_id INTEGER NOT NULL,
	material_id INTEGER NOT NULL,
	material_code VARCHAR(64) NOT NULL,
	material_name VARCHAR(200) NOT NULL DEFAULT '',
	qty NUMERIC(14, 4) NOT NULL,
	unit VARCHAR(20) NOT NULL DEFAULT 'PCS',
	unit_price NUMERIC(14, 4) NOT NULL DEFAULT 0,
	amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	batch_no VARCHAR(64) NOT NULL DEFAULT '',
	valuation_method VARCHAR(24) NOT NULL DEFAULT 'MOVING_AVG',
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(issue_id) REFERENCES wmc_issues (id)
);

CREATE TABLE IF NOT EXISTS wmc_returns (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	doc_no VARCHAR(40) NOT NULL,
	project_id INTEGER NOT NULL,
	work_order_id INTEGER,
	machine_id INTEGER,
	status VARCHAR(32) NOT NULL DEFAULT 'DRAFT',
	return_date DATE NOT NULL,
	applicant_id INTEGER NOT NULL,
	remark VARCHAR(500) NOT NULL DEFAULT '',
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_wmc_return_no UNIQUE (tenant_id, doc_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(project_id) REFERENCES projects (id),
	FOREIGN KEY(applicant_id) REFERENCES users (id)
);

CREATE TABLE IF NOT EXISTS wmc_return_lines (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	return_id INTEGER NOT NULL,
	material_id INTEGER NOT NULL,
	material_code VARCHAR(64) NOT NULL,
	material_name VARCHAR(200) NOT NULL DEFAULT '',
	qty NUMERIC(14, 4) NOT NULL,
	unit VARCHAR(20) NOT NULL DEFAULT 'PCS',
	unit_price NUMERIC(14, 4) NOT NULL DEFAULT 0,
	amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	batch_no VARCHAR(64) NOT NULL DEFAULT '',
	source_issue_line_id INTEGER,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(return_id) REFERENCES wmc_returns (id)
);

CREATE TABLE IF NOT EXISTS wmc_over_issues (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	doc_no VARCHAR(40) NOT NULL,
	project_id INTEGER NOT NULL,
	work_order_id INTEGER,
	issue_id INTEGER,
	material_id INTEGER NOT NULL,
	material_code VARCHAR(64) NOT NULL,
	planned_qty NUMERIC(14, 4) NOT NULL,
	net_qty_before NUMERIC(14, 4) NOT NULL,
	request_qty NUMERIC(14, 4) NOT NULL,
	over_qty NUMERIC(14, 4) NOT NULL,
	reason_code VARCHAR(32) NOT NULL,
	reason_note VARCHAR(600) NOT NULL DEFAULT '',
	status VARCHAR(24) NOT NULL DEFAULT 'PENDING',
	applicant_id INTEGER NOT NULL,
	reviewer_id INTEGER,
	reviewed_at TIMESTAMP WITHOUT TIME ZONE,
	review_note VARCHAR(600) NOT NULL DEFAULT '',
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_wmc_over_issue_no UNIQUE (tenant_id, doc_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(project_id) REFERENCES projects (id),
	FOREIGN KEY(issue_id) REFERENCES wmc_issues (id),
	FOREIGN KEY(applicant_id) REFERENCES users (id)
);

CREATE TABLE IF NOT EXISTS wmc_cost_postings (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	posting_no VARCHAR(40) NOT NULL,
	origin_key VARCHAR(96) NOT NULL,
	project_id INTEGER NOT NULL,
	work_order_id INTEGER,
	machine_id INTEGER,
	period VARCHAR(7),
	kind VARCHAR(16) NOT NULL DEFAULT 'POST',
	status VARCHAR(24) NOT NULL DEFAULT 'POSTED',
	amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	cost_date DATE NOT NULL,
	project_cost_id INTEGER,
	original_id INTEGER,
	actor_id INTEGER NOT NULL,
	fingerprint VARCHAR(64) NOT NULL DEFAULT '',
	note VARCHAR(600) NOT NULL DEFAULT '',
	snapshot TEXT NOT NULL DEFAULT '{}',
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_wmc_posting_no UNIQUE (tenant_id, posting_no),
	CONSTRAINT uq_wmc_posting_origin UNIQUE (tenant_id, origin_key, kind),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(project_id) REFERENCES projects (id),
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE IF NOT EXISTS wmc_cost_traces (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	posting_id INTEGER NOT NULL,
	source_type VARCHAR(16) NOT NULL,
	source_doc_id INTEGER NOT NULL,
	source_line_id INTEGER NOT NULL,
	material_id INTEGER NOT NULL,
	qty NUMERIC(14, 4) NOT NULL,
	amount NUMERIC(14, 2) NOT NULL,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_wmc_trace_line UNIQUE (tenant_id, posting_id, source_type, source_line_id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(posting_id) REFERENCES wmc_cost_postings (id)
);

CREATE TABLE IF NOT EXISTS wmc_audit_events (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	actor_id INTEGER NOT NULL,
	action VARCHAR(40) NOT NULL,
	entity_type VARCHAR(40) NOT NULL,
	entity_id INTEGER NOT NULL,
	request_key VARCHAR(64) NOT NULL DEFAULT '',
	detail TEXT NOT NULL DEFAULT '',
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_wmc_audit_request UNIQUE (tenant_id, request_key),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_wmc_quota_project ON wmc_bom_quotas (tenant_id, project_id);
CREATE INDEX IF NOT EXISTS ix_wmc_issue_project ON wmc_issues (tenant_id, project_id, status);
CREATE INDEX IF NOT EXISTS ix_wmc_return_project ON wmc_returns (tenant_id, project_id, status);
CREATE INDEX IF NOT EXISTS ix_wmc_over_status ON wmc_over_issues (tenant_id, status);
CREATE INDEX IF NOT EXISTS ix_wmc_posting_project ON wmc_cost_postings (tenant_id, project_id, status);

INSERT INTO api_permissions(perm_code,perm_name,module,action,description,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'workshop_material:read','车间材料成本只读','workshop_material','VIEW','查看车间领退料与结转','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='workshop_material:read');
INSERT INTO api_permissions(perm_code,perm_name,module,action,description,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'workshop_material:manage','车间材料成本管理','workshop_material','MANAGE','领退料与结转记账','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='workshop_material:manage');
INSERT INTO api_permissions(perm_code,perm_name,module,action,description,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'workshop_material:approve','车间超领审批','workshop_material','APPROVE','超BOM领料审批放行','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='workshop_material:approve');
