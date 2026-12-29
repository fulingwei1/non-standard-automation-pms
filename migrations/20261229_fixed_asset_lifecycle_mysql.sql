-- 固定资产全生命周期 + 样机用途转换（MySQL）
-- 北交所 IPO：ZG-019/050/051/081/082/085~087/148

CREATE TABLE IF NOT EXISTS fal_fixed_asset_policies (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL AUTO_INCREMENT,
	policy_code VARCHAR(40) NOT NULL,
	asset_category VARCHAR(80) NOT NULL,
	useful_life_years INTEGER NOT NULL,
	residual_rate NUMERIC(8, 4) NOT NULL DEFAULT 0,
	depreciation_method VARCHAR(32) NOT NULL DEFAULT 'STRAIGHT_LINE',
	notes LONGTEXT,
	is_active TINYINT(1) NOT NULL DEFAULT 1,
	created_by INTEGER,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_fal_policy_category UNIQUE (tenant_id, asset_category),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS ix_fal_policy_tenant ON fal_fixed_asset_policies (tenant_id);

CREATE TABLE IF NOT EXISTS fal_fixed_assets (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL AUTO_INCREMENT,
	asset_code VARCHAR(40) NOT NULL,
	qr_code VARCHAR(80) NOT NULL,
	asset_name VARCHAR(200) NOT NULL,
	asset_category VARCHAR(80) NOT NULL,
	company_entity VARCHAR(100) NOT NULL,
	policy_id INTEGER,
	useful_life_years INTEGER NOT NULL,
	residual_rate NUMERIC(8, 4) NOT NULL,
	depreciation_method VARCHAR(32) NOT NULL DEFAULT 'STRAIGHT_LINE',
	policy_deviation TINYINT(1) NOT NULL DEFAULT 0,
	deviation_approved TINYINT(1) NOT NULL DEFAULT 0,
	acceptance_no VARCHAR(80),
	acceptance_attachment_url VARCHAR(500) NOT NULL,
	custodian VARCHAR(100),
	location VARCHAR(200),
	original_cost NUMERIC(14, 2) NOT NULL,
	accumulated_depreciation NUMERIC(14, 2) NOT NULL DEFAULT 0,
	impairment_provision NUMERIC(14, 2) NOT NULL DEFAULT 0,
	net_book_value NUMERIC(14, 2) NOT NULL,
	status VARCHAR(24) NOT NULL DEFAULT 'IN_USE',
	acquire_date DATE NOT NULL,
	idle_since DATE,
	impairment_tested_at DATE,
	source_type VARCHAR(40) DEFAULT 'PURCHASE',
	notes LONGTEXT,
	created_by INTEGER,
	is_active TINYINT(1) NOT NULL DEFAULT 1,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_fal_asset_code UNIQUE (tenant_id, asset_code),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(policy_id) REFERENCES fal_fixed_asset_policies (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS ix_fal_asset_status ON fal_fixed_assets (tenant_id, status);
CREATE INDEX IF NOT EXISTS ix_fal_asset_company ON fal_fixed_assets (tenant_id, company_entity);
CREATE INDEX IF NOT EXISTS ix_fal_asset_category ON fal_fixed_assets (tenant_id, asset_category);

CREATE TABLE IF NOT EXISTS fal_fixed_asset_depreciation_runs (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL AUTO_INCREMENT,
	run_no VARCHAR(40) NOT NULL,
	period VARCHAR(7) NOT NULL,
	status VARCHAR(24) NOT NULL DEFAULT 'DRAFT',
	total_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	asset_count INTEGER NOT NULL DEFAULT 0,
	journal_draft LONGTEXT,
	posted_at DATETIME,
	created_by INTEGER,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_fal_depr_run_period UNIQUE (tenant_id, period),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS ix_fal_depr_run_status ON fal_fixed_asset_depreciation_runs (tenant_id, status);

CREATE TABLE IF NOT EXISTS fal_fixed_asset_depreciation_lines (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL AUTO_INCREMENT,
	run_id INTEGER NOT NULL AUTO_INCREMENT,
	asset_id INTEGER NOT NULL AUTO_INCREMENT,
	asset_code VARCHAR(40) NOT NULL,
	amount NUMERIC(14, 2) NOT NULL,
	opening_nbv NUMERIC(14, 2) NOT NULL,
	closing_nbv NUMERIC(14, 2) NOT NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_fal_depr_line_asset UNIQUE (run_id, asset_id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(run_id) REFERENCES fal_fixed_asset_depreciation_runs (id),
	FOREIGN KEY(asset_id) REFERENCES fal_fixed_assets (id)
);
CREATE INDEX IF NOT EXISTS ix_fal_depr_line_run ON fal_fixed_asset_depreciation_lines (tenant_id, run_id);

CREATE TABLE IF NOT EXISTS fal_fixed_asset_inventories (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL AUTO_INCREMENT,
	inventory_no VARCHAR(40) NOT NULL,
	title VARCHAR(200) NOT NULL,
	inventory_date DATE NOT NULL,
	company_entity VARCHAR(100),
	status VARCHAR(24) NOT NULL DEFAULT 'DRAFT',
	surplus_count INTEGER NOT NULL DEFAULT 0,
	deficit_count INTEGER NOT NULL DEFAULT 0,
	notes LONGTEXT,
	created_by INTEGER,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_fal_inventory_no UNIQUE (tenant_id, inventory_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS ix_fal_inventory_status ON fal_fixed_asset_inventories (tenant_id, status);

CREATE TABLE IF NOT EXISTS fal_fixed_asset_inventory_lines (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL AUTO_INCREMENT,
	inventory_id INTEGER NOT NULL AUTO_INCREMENT,
	asset_id INTEGER,
	asset_code VARCHAR(40),
	book_status VARCHAR(24),
	physical_found TINYINT(1) NOT NULL DEFAULT 1,
	physical_location VARCHAR(200),
	qr_scanned VARCHAR(80),
	diff_type VARCHAR(24) NOT NULL DEFAULT 'MATCH',
	note VARCHAR(500),
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(inventory_id) REFERENCES fal_fixed_asset_inventories (id),
	FOREIGN KEY(asset_id) REFERENCES fal_fixed_assets (id)
);
CREATE INDEX IF NOT EXISTS ix_fal_inv_line_task ON fal_fixed_asset_inventory_lines (tenant_id, inventory_id);
CREATE INDEX IF NOT EXISTS ix_fal_inv_line_diff ON fal_fixed_asset_inventory_lines (tenant_id, diff_type);

CREATE TABLE IF NOT EXISTS fal_fixed_asset_disposals (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL AUTO_INCREMENT,
	disposal_no VARCHAR(40) NOT NULL,
	asset_id INTEGER NOT NULL AUTO_INCREMENT,
	asset_code VARCHAR(40) NOT NULL,
	disposal_type VARCHAR(24) NOT NULL,
	disposal_date DATE NOT NULL,
	original_cost NUMERIC(14, 2) NOT NULL,
	accumulated_depreciation NUMERIC(14, 2) NOT NULL,
	impairment_provision NUMERIC(14, 2) NOT NULL DEFAULT 0,
	net_book_value NUMERIC(14, 2) NOT NULL,
	disposal_proceeds NUMERIC(14, 2) NOT NULL DEFAULT 0,
	gain_or_loss NUMERIC(14, 2) NOT NULL DEFAULT 0,
	status VARCHAR(24) NOT NULL DEFAULT 'DRAFT',
	journal_draft LONGTEXT,
	notes LONGTEXT,
	created_by INTEGER,
	approved_by INTEGER,
	approved_at DATETIME,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_fal_disposal_no UNIQUE (tenant_id, disposal_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(asset_id) REFERENCES fal_fixed_assets (id),
	FOREIGN KEY(created_by) REFERENCES users (id),
	FOREIGN KEY(approved_by) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS ix_fal_disposal_status ON fal_fixed_asset_disposals (tenant_id, status);

CREATE TABLE IF NOT EXISTS fal_prototype_asset_conversions (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL AUTO_INCREMENT,
	conversion_no VARCHAR(40) NOT NULL,
	conversion_path VARCHAR(48) NOT NULL,
	source_ref VARCHAR(80) NOT NULL,
	source_name VARCHAR(200) NOT NULL,
	company_entity VARCHAR(100) NOT NULL,
	before_original_cost NUMERIC(14, 2) NOT NULL,
	before_accumulated NUMERIC(14, 2) NOT NULL DEFAULT 0,
	before_net_value NUMERIC(14, 2) NOT NULL,
	after_account VARCHAR(80) NOT NULL,
	after_book_value NUMERIC(14, 2) NOT NULL,
	amortization_months INTEGER,
	sales_revenue NUMERIC(14, 2),
	cogs_amount NUMERIC(14, 2),
	target_asset_id INTEGER,
	pending_asset_category VARCHAR(80),
	pending_acceptance_attachment_url VARCHAR(500),
	pending_custodian VARCHAR(100),
	pending_location VARCHAR(200),
	status VARCHAR(24) NOT NULL DEFAULT 'DRAFT',
	journal_draft LONGTEXT NOT NULL,
	notes LONGTEXT,
	created_by INTEGER,
	approved_by INTEGER,
	approved_at DATETIME,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_fal_conversion_no UNIQUE (tenant_id, conversion_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(target_asset_id) REFERENCES fal_fixed_assets (id),
	FOREIGN KEY(created_by) REFERENCES users (id),
	FOREIGN KEY(approved_by) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS ix_fal_conversion_status ON fal_prototype_asset_conversions (tenant_id, status);
CREATE INDEX IF NOT EXISTS ix_fal_conversion_path ON fal_prototype_asset_conversions (tenant_id, conversion_path);
