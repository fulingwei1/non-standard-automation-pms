-- 外协闭环：发料、质检入库与对账。请先备份并在维护窗口执行。

CREATE TABLE IF NOT EXISTS outsourcing_material_issues (
	id SERIAL NOT NULL,
	tenant_id INTEGER,
	issue_no VARCHAR(50) NOT NULL UNIQUE,
	order_id INTEGER NOT NULL,
	project_id INTEGER NOT NULL,
	vendor_id INTEGER NOT NULL,
	process_type VARCHAR(30),
	issue_date DATE,
	status VARCHAR(20) DEFAULT 'DRAFT',
	remark TEXT,
	created_by INTEGER,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(order_id) REFERENCES outsourcing_orders (id),
	FOREIGN KEY(project_id) REFERENCES projects (id),
	FOREIGN KEY(vendor_id) REFERENCES vendors (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS idx_os_issue_tenant_status ON outsourcing_material_issues (tenant_id, status);
CREATE INDEX IF NOT EXISTS idx_os_issue_vendor ON outsourcing_material_issues (vendor_id);
CREATE INDEX IF NOT EXISTS idx_os_issue_project ON outsourcing_material_issues (project_id);
CREATE INDEX IF NOT EXISTS idx_os_issue_order ON outsourcing_material_issues (order_id);

CREATE TABLE IF NOT EXISTS outsourcing_material_issue_items (
	id SERIAL NOT NULL,
	tenant_id INTEGER,
	issue_id INTEGER NOT NULL,
	item_no INTEGER NOT NULL,
	material_id INTEGER,
	material_code VARCHAR(50),
	material_name VARCHAR(200),
	drawing_no VARCHAR(100),
	part_no VARCHAR(100),
	unit VARCHAR(20) DEFAULT '件',
	quantity NUMERIC(14, 4) NOT NULL,
	weight NUMERIC(14, 4),
	batch_no VARCHAR(50),
	project_id INTEGER,
	returned_qty NUMERIC(14, 4) DEFAULT 0,
	consumed_qty NUMERIC(14, 4) DEFAULT 0,
	balance_qty NUMERIC(14, 4) DEFAULT 0,
	remark TEXT,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(issue_id) REFERENCES outsourcing_material_issues (id),
	FOREIGN KEY(material_id) REFERENCES materials (id),
	FOREIGN KEY(project_id) REFERENCES projects (id)
);

CREATE INDEX IF NOT EXISTS idx_os_issue_item_issue ON outsourcing_material_issue_items (issue_id);
CREATE INDEX IF NOT EXISTS idx_os_issue_item_project ON outsourcing_material_issue_items (project_id);
CREATE INDEX IF NOT EXISTS idx_os_issue_item_tenant ON outsourcing_material_issue_items (tenant_id);

CREATE TABLE IF NOT EXISTS outsourcing_qc_inbounds (
	id SERIAL NOT NULL,
	tenant_id INTEGER,
	inbound_no VARCHAR(50) NOT NULL UNIQUE,
	order_id INTEGER NOT NULL,
	project_id INTEGER NOT NULL,
	vendor_id INTEGER NOT NULL,
	issue_id INTEGER,
	expected_return_date DATE,
	actual_return_date DATE,
	overdue_days INTEGER DEFAULT 0,
	qualified_qty NUMERIC(14, 4) DEFAULT 0,
	defective_qty NUMERIC(14, 4) DEFAULT 0,
	rework_qty NUMERIC(14, 4) DEFAULT 0,
	scrap_qty NUMERIC(14, 4) DEFAULT 0,
	scrap_deduction NUMERIC(14, 2) DEFAULT 0,
	voucher_path VARCHAR(500),
	inspect_result VARCHAR(20),
	status VARCHAR(20) DEFAULT 'DRAFT',
	remark TEXT,
	created_by INTEGER,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(order_id) REFERENCES outsourcing_orders (id),
	FOREIGN KEY(project_id) REFERENCES projects (id),
	FOREIGN KEY(vendor_id) REFERENCES vendors (id),
	FOREIGN KEY(issue_id) REFERENCES outsourcing_material_issues (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS idx_os_qc_tenant_status ON outsourcing_qc_inbounds (tenant_id, status);
CREATE INDEX IF NOT EXISTS idx_os_qc_vendor ON outsourcing_qc_inbounds (vendor_id);
CREATE INDEX IF NOT EXISTS idx_os_qc_project ON outsourcing_qc_inbounds (project_id);
CREATE INDEX IF NOT EXISTS idx_os_qc_order ON outsourcing_qc_inbounds (order_id);

CREATE TABLE IF NOT EXISTS outsourcing_qc_inbound_items (
	id SERIAL NOT NULL,
	tenant_id INTEGER,
	inbound_id INTEGER NOT NULL,
	issue_item_id INTEGER,
	drawing_no VARCHAR(100),
	part_no VARCHAR(100),
	material_code VARCHAR(50),
	material_name VARCHAR(200),
	received_qty NUMERIC(14, 4) DEFAULT 0,
	qualified_qty NUMERIC(14, 4) DEFAULT 0,
	defective_qty NUMERIC(14, 4) DEFAULT 0,
	rework_qty NUMERIC(14, 4) DEFAULT 0,
	scrap_qty NUMERIC(14, 4) DEFAULT 0,
	scrap_deduction NUMERIC(14, 2) DEFAULT 0,
	writeoff_qty NUMERIC(14, 4) DEFAULT 0,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(inbound_id) REFERENCES outsourcing_qc_inbounds (id),
	FOREIGN KEY(issue_item_id) REFERENCES outsourcing_material_issue_items (id)
);

CREATE INDEX IF NOT EXISTS idx_os_qc_item_inbound ON outsourcing_qc_inbound_items (inbound_id);
CREATE INDEX IF NOT EXISTS idx_os_qc_item_issue_item ON outsourcing_qc_inbound_items (issue_item_id);
CREATE INDEX IF NOT EXISTS idx_os_qc_item_tenant ON outsourcing_qc_inbound_items (tenant_id);

CREATE TABLE IF NOT EXISTS outsourcing_reconciliations (
	id SERIAL NOT NULL,
	tenant_id INTEGER,
	statement_no VARCHAR(50) NOT NULL UNIQUE,
	vendor_id INTEGER NOT NULL,
	project_id INTEGER,
	period_start DATE NOT NULL,
	period_end DATE NOT NULL,
	process_fee NUMERIC(14, 2) DEFAULT 0,
	defect_deduction NUMERIC(14, 2) DEFAULT 0,
	rush_fee NUMERIC(14, 2) DEFAULT 0,
	tax_rate NUMERIC(5, 2) DEFAULT 13,
	tax_amount NUMERIC(14, 2) DEFAULT 0,
	total_amount NUMERIC(14, 2) DEFAULT 0,
	status VARCHAR(20) DEFAULT 'DRAFT',
	locked_at TIMESTAMP WITHOUT TIME ZONE,
	confirmed_by INTEGER,
	confirmed_at TIMESTAMP WITHOUT TIME ZONE,
	remark TEXT,
	created_by INTEGER,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(vendor_id) REFERENCES vendors (id),
	FOREIGN KEY(project_id) REFERENCES projects (id),
	FOREIGN KEY(confirmed_by) REFERENCES users (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS idx_os_recon_tenant_status ON outsourcing_reconciliations (tenant_id, status);
CREATE INDEX IF NOT EXISTS idx_os_recon_vendor ON outsourcing_reconciliations (vendor_id);
CREATE INDEX IF NOT EXISTS idx_os_recon_project ON outsourcing_reconciliations (project_id);

CREATE TABLE IF NOT EXISTS outsourcing_reconciliation_items (
	id SERIAL NOT NULL,
	tenant_id INTEGER,
	reconciliation_id INTEGER NOT NULL,
	order_id INTEGER,
	inbound_id INTEGER,
	description VARCHAR(200),
	process_fee NUMERIC(14, 2) DEFAULT 0,
	defect_deduction NUMERIC(14, 2) DEFAULT 0,
	rush_fee NUMERIC(14, 2) DEFAULT 0,
	tax_amount NUMERIC(14, 2) DEFAULT 0,
	line_total NUMERIC(14, 2) DEFAULT 0,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(reconciliation_id) REFERENCES outsourcing_reconciliations (id),
	FOREIGN KEY(order_id) REFERENCES outsourcing_orders (id),
	FOREIGN KEY(inbound_id) REFERENCES outsourcing_qc_inbounds (id)
);

CREATE INDEX IF NOT EXISTS idx_os_recon_item_recon ON outsourcing_reconciliation_items (reconciliation_id);
CREATE INDEX IF NOT EXISTS idx_os_recon_item_order ON outsourcing_reconciliation_items (order_id);
CREATE INDEX IF NOT EXISTS idx_os_recon_item_tenant ON outsourcing_reconciliation_items (tenant_id);
