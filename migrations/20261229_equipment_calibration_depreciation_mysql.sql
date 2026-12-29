-- 设备/测试仪器台账、计量校准与研发/生产折旧分摊（MySQL）

CREATE TABLE IF NOT EXISTS ecd_calibration_assets (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL COMMENT '租户ID',
	asset_no VARCHAR(64) NOT NULL COMMENT '资产编号',
	name VARCHAR(200) NOT NULL COMMENT '名称',
	category VARCHAR(32) NOT NULL DEFAULT 'INSTRUMENT' COMMENT '类别',
	ownership_type VARCHAR(32) NOT NULL COMMENT '归属类型',
	original_value NUMERIC(14, 2) NOT NULL COMMENT '原值',
	residual_rate NUMERIC(8, 6) NOT NULL DEFAULT 0 COMMENT '残值率',
	depreciation_years INTEGER NOT NULL COMMENT '折旧年限',
	calibration_cycle_days INTEGER NOT NULL DEFAULT 365 COMMENT '校准周期天数',
	last_calibration_date DATE NULL COMMENT '上次校准日',
	calibration_valid_until DATE NULL COMMENT '校准有效期至',
	status VARCHAR(32) NOT NULL DEFAULT 'AVAILABLE' COMMENT '状态',
	is_locked TINYINT(1) NOT NULL DEFAULT 0 COMMENT '过期锁定',
	remark TEXT NULL COMMENT '备注',
	is_active TINYINT(1) NOT NULL DEFAULT 1 COMMENT '是否有效',
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_ecd_asset_no UNIQUE (tenant_id, asset_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='计量校准设备台账';

CREATE INDEX ix_ecd_assets_tenant_status ON ecd_calibration_assets (tenant_id, status);
CREATE INDEX ix_ecd_assets_valid_until ON ecd_calibration_assets (tenant_id, calibration_valid_until);

CREATE TABLE IF NOT EXISTS ecd_calibration_certificates (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL COMMENT '租户ID',
	asset_id INTEGER NOT NULL COMMENT '台账设备ID',
	certificate_no VARCHAR(100) NOT NULL COMMENT '证书编号',
	file_url VARCHAR(500) NULL COMMENT '证书文件',
	calibrated_at DATE NOT NULL COMMENT '校准日期',
	valid_until DATE NOT NULL COMMENT '有效期至',
	uploaded_by INTEGER NOT NULL COMMENT '上传人',
	note VARCHAR(500) NULL COMMENT '备注',
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(asset_id) REFERENCES ecd_calibration_assets (id),
	FOREIGN KEY(uploaded_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='校准证书';

CREATE INDEX ix_ecd_cert_asset ON ecd_calibration_certificates (tenant_id, asset_id);

CREATE TABLE IF NOT EXISTS ecd_calibration_audit_logs (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL COMMENT '租户ID',
	asset_id INTEGER NOT NULL COMMENT '台账设备ID',
	actor_id INTEGER NULL COMMENT '操作人',
	action VARCHAR(64) NOT NULL COMMENT '动作',
	detail TEXT NULL COMMENT '详情',
	created_at DATETIME NOT NULL COMMENT '创建时间',
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(asset_id) REFERENCES ecd_calibration_assets (id),
	FOREIGN KEY(actor_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='校准审计日志';

CREATE INDEX ix_ecd_audit_asset ON ecd_calibration_audit_logs (tenant_id, asset_id, created_at);

CREATE TABLE IF NOT EXISTS ecd_equipment_machine_hours (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL COMMENT '租户ID',
	asset_id INTEGER NOT NULL COMMENT '台账设备ID',
	period VARCHAR(7) NOT NULL COMMENT '归属月',
	target_type VARCHAR(32) NOT NULL COMMENT '对象类型',
	target_id INTEGER NULL COMMENT '对象ID',
	target_code VARCHAR(64) NOT NULL COMMENT '对象编码',
	target_name VARCHAR(200) NULL COMMENT '对象名称',
	hours NUMERIC(14, 4) NOT NULL COMMENT '机时',
	recorded_by INTEGER NOT NULL COMMENT '登记人',
	note VARCHAR(500) NULL COMMENT '备注',
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(asset_id) REFERENCES ecd_calibration_assets (id),
	FOREIGN KEY(recorded_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='设备机时登记';

CREATE INDEX ix_ecd_hours_period ON ecd_equipment_machine_hours (tenant_id, period, asset_id);

CREATE TABLE IF NOT EXISTS ecd_depreciation_allocations (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL COMMENT '租户ID',
	asset_id INTEGER NOT NULL COMMENT '台账设备ID',
	period VARCHAR(7) NOT NULL COMMENT '归属月',
	monthly_depreciation NUMERIC(14, 2) NOT NULL COMMENT '月折旧额',
	rd_amount NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '研发折旧费',
	production_amount NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '制造费用-折旧费',
	rd_hours NUMERIC(14, 4) NOT NULL DEFAULT 0 COMMENT '研发机时',
	production_hours NUMERIC(14, 4) NOT NULL DEFAULT 0 COMMENT '生产机时',
	total_hours NUMERIC(14, 4) NOT NULL DEFAULT 0 COMMENT '机时合计',
	generated_by INTEGER NOT NULL COMMENT '生成人',
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_ecd_depr_period UNIQUE (tenant_id, asset_id, period),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(asset_id) REFERENCES ecd_calibration_assets (id),
	FOREIGN KEY(generated_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='月度折旧分摊底稿';

CREATE INDEX ix_ecd_depr_period ON ecd_depreciation_allocations (tenant_id, period);

CREATE TABLE IF NOT EXISTS ecd_depreciation_allocation_lines (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL COMMENT '租户ID',
	allocation_id INTEGER NOT NULL COMMENT '分摊头ID',
	target_type VARCHAR(32) NOT NULL COMMENT '对象类型',
	target_id INTEGER NULL COMMENT '对象ID',
	target_code VARCHAR(64) NOT NULL COMMENT '对象编码',
	target_name VARCHAR(200) NULL COMMENT '对象名称',
	hours NUMERIC(14, 4) NOT NULL DEFAULT 0 COMMENT '机时',
	amount NUMERIC(14, 2) NOT NULL COMMENT '分摊金额',
	expense_type VARCHAR(32) NOT NULL COMMENT '费用类型',
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(allocation_id) REFERENCES ecd_depreciation_allocations (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='月度折旧分摊明细';

CREATE INDEX ix_ecd_depr_line_alloc ON ecd_depreciation_allocation_lines (tenant_id, allocation_id);
