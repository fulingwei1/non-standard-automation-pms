-- 设备/测试仪器台账、计量校准与研发/生产折旧分摊（PostgreSQL）

CREATE TABLE IF NOT EXISTS ecd_calibration_assets (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	asset_no VARCHAR(64) NOT NULL,
	name VARCHAR(200) NOT NULL,
	category VARCHAR(32) NOT NULL DEFAULT 'INSTRUMENT',
	ownership_type VARCHAR(32) NOT NULL,
	original_value NUMERIC(14, 2) NOT NULL,
	residual_rate NUMERIC(8, 6) NOT NULL DEFAULT 0,
	depreciation_years INTEGER NOT NULL,
	calibration_cycle_days INTEGER NOT NULL DEFAULT 365,
	last_calibration_date DATE,
	calibration_valid_until DATE,
	status VARCHAR(32) NOT NULL DEFAULT 'AVAILABLE',
	is_locked BOOLEAN NOT NULL DEFAULT FALSE,
	remark TEXT,
	is_active BOOLEAN NOT NULL DEFAULT TRUE,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_ecd_asset_no UNIQUE (tenant_id, asset_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id)
);

CREATE INDEX IF NOT EXISTS ix_ecd_assets_tenant_status ON ecd_calibration_assets (tenant_id, status);
CREATE INDEX IF NOT EXISTS ix_ecd_assets_valid_until ON ecd_calibration_assets (tenant_id, calibration_valid_until);

CREATE TABLE IF NOT EXISTS ecd_calibration_certificates (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	asset_id INTEGER NOT NULL,
	certificate_no VARCHAR(100) NOT NULL,
	file_url VARCHAR(500),
	calibrated_at DATE NOT NULL,
	valid_until DATE NOT NULL,
	uploaded_by INTEGER NOT NULL,
	note VARCHAR(500),
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(asset_id) REFERENCES ecd_calibration_assets (id),
	FOREIGN KEY(uploaded_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_ecd_cert_asset ON ecd_calibration_certificates (tenant_id, asset_id);

CREATE TABLE IF NOT EXISTS ecd_calibration_audit_logs (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	asset_id INTEGER NOT NULL,
	actor_id INTEGER,
	action VARCHAR(64) NOT NULL,
	detail TEXT,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(asset_id) REFERENCES ecd_calibration_assets (id),
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_ecd_audit_asset ON ecd_calibration_audit_logs (tenant_id, asset_id, created_at);

CREATE TABLE IF NOT EXISTS ecd_equipment_machine_hours (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	asset_id INTEGER NOT NULL,
	period VARCHAR(7) NOT NULL,
	target_type VARCHAR(32) NOT NULL,
	target_id INTEGER,
	target_code VARCHAR(64) NOT NULL,
	target_name VARCHAR(200),
	hours NUMERIC(14, 4) NOT NULL,
	recorded_by INTEGER NOT NULL,
	note VARCHAR(500),
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(asset_id) REFERENCES ecd_calibration_assets (id),
	FOREIGN KEY(recorded_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_ecd_hours_period ON ecd_equipment_machine_hours (tenant_id, period, asset_id);

CREATE TABLE IF NOT EXISTS ecd_depreciation_allocations (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	asset_id INTEGER NOT NULL,
	period VARCHAR(7) NOT NULL,
	monthly_depreciation NUMERIC(14, 2) NOT NULL,
	rd_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	production_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	rd_hours NUMERIC(14, 4) NOT NULL DEFAULT 0,
	production_hours NUMERIC(14, 4) NOT NULL DEFAULT 0,
	total_hours NUMERIC(14, 4) NOT NULL DEFAULT 0,
	generated_by INTEGER NOT NULL,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_ecd_depr_period UNIQUE (tenant_id, asset_id, period),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(asset_id) REFERENCES ecd_calibration_assets (id),
	FOREIGN KEY(generated_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_ecd_depr_period ON ecd_depreciation_allocations (tenant_id, period);

CREATE TABLE IF NOT EXISTS ecd_depreciation_allocation_lines (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	allocation_id INTEGER NOT NULL,
	target_type VARCHAR(32) NOT NULL,
	target_id INTEGER,
	target_code VARCHAR(64) NOT NULL,
	target_name VARCHAR(200),
	hours NUMERIC(14, 4) NOT NULL DEFAULT 0,
	amount NUMERIC(14, 2) NOT NULL,
	expense_type VARCHAR(32) NOT NULL,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(allocation_id) REFERENCES ecd_depreciation_allocations (id)
);

CREATE INDEX IF NOT EXISTS ix_ecd_depr_line_alloc ON ecd_depreciation_allocation_lines (tenant_id, allocation_id);
