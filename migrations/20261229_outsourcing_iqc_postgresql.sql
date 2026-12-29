-- 外协机加进度 / IQC 质检 / 供应商绩效。请先备份并在维护窗口执行。

CREATE TABLE IF NOT EXISTS outsourcing_machining_tracks (
	id SERIAL NOT NULL,
	tenant_id INTEGER,
	track_no VARCHAR(50) NOT NULL UNIQUE,
	order_id INTEGER NOT NULL,
	order_item_id INTEGER,
	project_id INTEGER NOT NULL,
	vendor_id INTEGER NOT NULL,
	part_name VARCHAR(200),
	drawing_no VARCHAR(100),
	drawing_version VARCHAR(40),
	quantity NUMERIC(14, 4) DEFAULT 0,
	current_stage VARCHAR(40) NOT NULL DEFAULT 'MATERIAL_PREP',
	promised_date DATE NOT NULL,
	alert_level VARCHAR(10) NOT NULL DEFAULT 'NONE',
	delay_reason TEXT,
	status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
	created_by INTEGER,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(order_id) REFERENCES outsourcing_orders (id),
	FOREIGN KEY(order_item_id) REFERENCES outsourcing_order_items (id),
	FOREIGN KEY(project_id) REFERENCES projects (id),
	FOREIGN KEY(vendor_id) REFERENCES vendors (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_os_machining_track_order
	ON outsourcing_machining_tracks (tenant_id, order_id);
CREATE INDEX IF NOT EXISTS idx_os_machining_track_tenant
	ON outsourcing_machining_tracks (tenant_id, alert_level);
CREATE INDEX IF NOT EXISTS idx_os_machining_track_vendor
	ON outsourcing_machining_tracks (vendor_id);
CREATE INDEX IF NOT EXISTS idx_os_machining_track_stage
	ON outsourcing_machining_tracks (current_stage);

CREATE TABLE IF NOT EXISTS outsourcing_machining_stage_logs (
	id SERIAL NOT NULL,
	tenant_id INTEGER,
	track_id INTEGER NOT NULL,
	stage_code VARCHAR(40) NOT NULL,
	stage_seq INTEGER NOT NULL,
	promised_at DATE,
	completed_at TIMESTAMP WITHOUT TIME ZONE,
	delay_reason TEXT,
	remark TEXT,
	reported_by INTEGER,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(track_id) REFERENCES outsourcing_machining_tracks (id),
	FOREIGN KEY(reported_by) REFERENCES users (id)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_os_machining_stage
	ON outsourcing_machining_stage_logs (track_id, stage_code);
CREATE INDEX IF NOT EXISTS idx_os_machining_stage_track
	ON outsourcing_machining_stage_logs (track_id);
CREATE INDEX IF NOT EXISTS idx_os_machining_stage_tenant
	ON outsourcing_machining_stage_logs (tenant_id);

CREATE TABLE IF NOT EXISTS outsourcing_iqc_inspections (
	id SERIAL NOT NULL,
	tenant_id INTEGER,
	inspection_no VARCHAR(50) NOT NULL,
	order_id INTEGER NOT NULL,
	delivery_id INTEGER,
	track_id INTEGER,
	project_id INTEGER NOT NULL,
	vendor_id INTEGER NOT NULL,
	drawing_no VARCHAR(100),
	drawing_version VARCHAR(40),
	inspect_qty NUMERIC(14, 4) NOT NULL DEFAULT 0,
	qualified_qty NUMERIC(14, 4) NOT NULL DEFAULT 0,
	rejected_qty NUMERIC(14, 4) NOT NULL DEFAULT 0,
	defect_category VARCHAR(40),
	defect_description TEXT,
	inspect_result VARCHAR(20) NOT NULL DEFAULT 'PENDING',
	is_first_pass BOOLEAN NOT NULL DEFAULT TRUE,
	inspector_id INTEGER,
	inspected_at TIMESTAMP WITHOUT TIME ZONE,
	status VARCHAR(20) NOT NULL DEFAULT 'DRAFT',
	remark TEXT,
	created_by INTEGER,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(order_id) REFERENCES outsourcing_orders (id),
	FOREIGN KEY(delivery_id) REFERENCES outsourcing_deliveries (id),
	FOREIGN KEY(track_id) REFERENCES outsourcing_machining_tracks (id),
	FOREIGN KEY(project_id) REFERENCES projects (id),
	FOREIGN KEY(vendor_id) REFERENCES vendors (id),
	FOREIGN KEY(inspector_id) REFERENCES users (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_os_iqc_no
	ON outsourcing_iqc_inspections (tenant_id, inspection_no);
CREATE INDEX IF NOT EXISTS idx_os_iqc_tenant_result
	ON outsourcing_iqc_inspections (tenant_id, inspect_result);
CREATE INDEX IF NOT EXISTS idx_os_iqc_order ON outsourcing_iqc_inspections (order_id);
CREATE INDEX IF NOT EXISTS idx_os_iqc_vendor ON outsourcing_iqc_inspections (vendor_id);
CREATE INDEX IF NOT EXISTS idx_os_iqc_project ON outsourcing_iqc_inspections (project_id);

CREATE TABLE IF NOT EXISTS outsourcing_iqc_dispositions (
	id SERIAL NOT NULL,
	tenant_id INTEGER,
	disposition_no VARCHAR(50) NOT NULL,
	inspection_id INTEGER NOT NULL,
	disposition_type VARCHAR(30) NOT NULL,
	deviation_note TEXT,
	engineering_approver_id INTEGER,
	engineering_approved_at TIMESTAMP WITHOUT TIME ZONE,
	engineering_sign VARCHAR(120),
	rework_requirement TEXT,
	rework_due_date DATE,
	rework_cost NUMERIC(14, 2) DEFAULT 0,
	urgent_order_no VARCHAR(50),
	urgent_priority VARCHAR(20) DEFAULT 'NORMAL',
	cost_amount NUMERIC(14, 2) DEFAULT 0,
	cost_party VARCHAR(30),
	supplier_share_amount NUMERIC(14, 2) DEFAULT 0,
	status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
	remark TEXT,
	created_by INTEGER,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(inspection_id) REFERENCES outsourcing_iqc_inspections (id),
	FOREIGN KEY(engineering_approver_id) REFERENCES users (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_os_iqc_disp_no
	ON outsourcing_iqc_dispositions (tenant_id, disposition_no);
CREATE UNIQUE INDEX IF NOT EXISTS uq_os_iqc_disp_inspection
	ON outsourcing_iqc_dispositions (inspection_id);
CREATE INDEX IF NOT EXISTS idx_os_iqc_disp_type
	ON outsourcing_iqc_dispositions (tenant_id, disposition_type);
CREATE INDEX IF NOT EXISTS idx_os_iqc_disp_party
	ON outsourcing_iqc_dispositions (cost_party);

CREATE TABLE IF NOT EXISTS outsourcing_vendor_perf_scores (
	id SERIAL NOT NULL,
	tenant_id INTEGER,
	vendor_id INTEGER NOT NULL,
	period_type VARCHAR(10) NOT NULL DEFAULT 'MONTH',
	period_key VARCHAR(20) NOT NULL,
	period_start DATE NOT NULL,
	period_end DATE NOT NULL,
	total_batches INTEGER NOT NULL DEFAULT 0,
	on_time_batches INTEGER NOT NULL DEFAULT 0,
	otd_rate NUMERIC(7, 4) NOT NULL DEFAULT 0,
	total_inspections INTEGER NOT NULL DEFAULT 0,
	first_pass_count INTEGER NOT NULL DEFAULT 0,
	fpy_rate NUMERIC(7, 4) NOT NULL DEFAULT 0,
	quality_loss_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	overall_score NUMERIC(7, 2) NOT NULL DEFAULT 0,
	grade VARCHAR(1) NOT NULL DEFAULT 'D',
	rank_no INTEGER,
	elimination_warn BOOLEAN NOT NULL DEFAULT FALSE,
	calculated_at TIMESTAMP WITHOUT TIME ZONE,
	calculated_by INTEGER,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(vendor_id) REFERENCES vendors (id),
	FOREIGN KEY(calculated_by) REFERENCES users (id)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_os_vendor_perf_period
	ON outsourcing_vendor_perf_scores (tenant_id, vendor_id, period_type, period_key);
CREATE INDEX IF NOT EXISTS idx_os_vendor_perf_grade
	ON outsourcing_vendor_perf_scores (tenant_id, grade);
CREATE INDEX IF NOT EXISTS idx_os_vendor_perf_vendor
	ON outsourcing_vendor_perf_scores (vendor_id);
