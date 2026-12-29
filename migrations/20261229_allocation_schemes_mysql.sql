-- 三费分摊双口径配置、审计与公共费用池（MySQL）

CREATE TABLE IF NOT EXISTS allocation_scheme_settings (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	fiscal_year INTEGER NOT NULL COMMENT '会计年度',
	default_scheme VARCHAR(40) NOT NULL DEFAULT 'STANDARD_SCIENTIFIC' COMMENT '默认分摊口径',
	updated_by INTEGER NULL,
	remark VARCHAR(500) NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_allocation_scheme_tenant_year UNIQUE (tenant_id, fiscal_year),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(updated_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='租户三费分摊默认口径';

CREATE INDEX ix_allocation_scheme_tenant ON allocation_scheme_settings (tenant_id);

CREATE TABLE IF NOT EXISTS allocation_scheme_audit_logs (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	fiscal_year INTEGER NOT NULL COMMENT '会计年度',
	old_scheme VARCHAR(40) NULL COMMENT '旧口径',
	new_scheme VARCHAR(40) NOT NULL COMMENT '新口径',
	change_reason TEXT NOT NULL COMMENT '变更原因',
	changed_by INTEGER NOT NULL,
	changed_at DATE NOT NULL COMMENT '变更日期',
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(changed_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='三费分摊口径变更审计';

CREATE INDEX ix_allocation_scheme_audit_tenant
	ON allocation_scheme_audit_logs (tenant_id, fiscal_year);

CREATE TABLE IF NOT EXISTS common_period_expense_pools (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	period VARCHAR(7) NOT NULL COMMENT '所属期',
	expense_class VARCHAR(30) NOT NULL COMMENT 'SELLING/ADMIN/FINANCE',
	amount NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '公共池金额',
	description TEXT NULL,
	created_by INTEGER NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_common_expense_pool UNIQUE (tenant_id, period, expense_class),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='公共三费池';

CREATE INDEX ix_common_expense_pool_tenant
	ON common_period_expense_pools (tenant_id, period);
