-- 项目毛利润/净利润统一财务口径 + 质保预计负债台账（MySQL）

CREATE TABLE IF NOT EXISTS warranty_provision_rate_configs (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	project_type VARCHAR(50) NULL COMMENT '项目类型；为空表示租户默认比例',
	provision_rate NUMERIC(8, 4) NOT NULL DEFAULT 2.0 COMMENT '计提比例(%)',
	is_active TINYINT(1) NOT NULL DEFAULT 1 COMMENT '是否启用',
	remark VARCHAR(500) NULL COMMENT '备注',
	created_by INTEGER NULL COMMENT '创建人',
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_warranty_provision_rate_tenant_type UNIQUE (tenant_id, project_type),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='产品质量保证预计负债计提比例配置';

CREATE INDEX ix_warranty_provision_rate_tenant
	ON warranty_provision_rate_configs (tenant_id);

CREATE TABLE IF NOT EXISTS project_post_acceptance_expenses (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	project_id INTEGER NOT NULL COMMENT '项目ID',
	expense_type VARCHAR(50) NOT NULL COMMENT 'MATERIAL/LABOR/OUTSOURCING/TRAVEL/REPAIR/OTHER',
	expense_category VARCHAR(50) NULL COMMENT 'AFTER_SALES/WARRANTY/SPARE_PARTS/FIELD_REPAIR',
	accounting_treatment VARCHAR(40) NOT NULL DEFAULT 'SELLING_EXPENSE' COMMENT '会计处理',
	amount NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '金额',
	tax_amount NUMERIC(12, 2) DEFAULT 0 COMMENT '税额',
	expense_date DATE NOT NULL COMMENT '发生日期',
	cutoff_date DATE NULL COMMENT '终验截止日快照',
	source_module VARCHAR(50) NULL,
	source_type VARCHAR(50) NULL,
	source_id INTEGER NULL,
	source_no VARCHAR(100) NULL,
	description TEXT NULL,
	provision_offset_amount NUMERIC(14, 2) DEFAULT 0 COMMENT '已冲减预计负债金额',
	excess_selling_amount NUMERIC(14, 2) DEFAULT 0 COMMENT '超额计入销售费用金额',
	created_by INTEGER NULL,
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(project_id) REFERENCES projects (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='终验后售后/质保期间费用';

CREATE INDEX ix_post_acceptance_project
	ON project_post_acceptance_expenses (tenant_id, project_id);
CREATE INDEX ix_post_acceptance_date
	ON project_post_acceptance_expenses (expense_date);
CREATE INDEX ix_post_acceptance_source
	ON project_post_acceptance_expenses (source_type, source_id);

CREATE TABLE IF NOT EXISTS warranty_provision_ledgers (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	project_id INTEGER NOT NULL COMMENT '项目ID',
	entry_type VARCHAR(20) NOT NULL COMMENT 'ACCRUAL/UTILIZE/REVERSE',
	entry_date DATE NOT NULL COMMENT '入账日期',
	amount NUMERIC(14, 2) NOT NULL COMMENT '金额',
	balance_after NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '入账后余额',
	provision_rate NUMERIC(8, 4) NULL COMMENT '计提比例(%)',
	revenue_base NUMERIC(14, 2) NULL COMMENT '计提基数',
	source_type VARCHAR(50) NULL,
	source_id INTEGER NULL,
	source_no VARCHAR(100) NULL,
	expense_id INTEGER NULL,
	remark TEXT NULL,
	created_by INTEGER NULL,
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(project_id) REFERENCES projects (id),
	FOREIGN KEY(expense_id) REFERENCES project_post_acceptance_expenses (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='产品质量保证预计负债台账';

CREATE INDEX ix_warranty_provision_project
	ON warranty_provision_ledgers (tenant_id, project_id);
CREATE INDEX ix_warranty_provision_type
	ON warranty_provision_ledgers (entry_type);
CREATE INDEX ix_warranty_provision_date
	ON warranty_provision_ledgers (entry_date);

CREATE TABLE IF NOT EXISTS project_period_expense_allocations (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	project_id INTEGER NOT NULL COMMENT '项目ID',
	expense_class VARCHAR(30) NOT NULL COMMENT 'ADMIN/RD/FINANCE/SELLING/TAX_SURCHARGE',
	allocation_method VARCHAR(30) NOT NULL DEFAULT 'MANUAL' COMMENT 'REVENUE/HOURS/LABOR/MANUAL',
	amount NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '分摊金额',
	allocation_period VARCHAR(7) NULL COMMENT '分摊所属月',
	description TEXT NULL,
	created_by INTEGER NULL,
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(project_id) REFERENCES projects (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='项目期间费用分摊';

CREATE INDEX ix_period_alloc_project
	ON project_period_expense_allocations (tenant_id, project_id);
CREATE INDEX ix_period_alloc_class
	ON project_period_expense_allocations (expense_class);

CREATE TABLE IF NOT EXISTS project_profit_snapshots (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	project_id INTEGER NOT NULL COMMENT '项目ID',
	snapshot_date DATE NOT NULL COMMENT '快照日期',
	revenue_ex_tax NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '不含税收入',
	revenue_basis VARCHAR(40) NULL COMMENT 'CONTRACT_NET/GROSS_DERIVED',
	tax_rate NUMERIC(8, 4) NULL COMMENT '适用税率(%)',
	cutoff_date DATE NULL COMMENT '终验截止日',
	cogs_amount NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '主营业务成本',
	gross_profit NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '项目毛利润',
	gross_margin_rate NUMERIC(10, 4) NOT NULL DEFAULT 0 COMMENT '毛利率(%)',
	post_acceptance_expense NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '终验后售后/质保费用',
	warranty_provision_net NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '预计负债净影响',
	selling_expense NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '销售费用',
	allocated_period_expense NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '分摊期间费用',
	tax_surcharge NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '税金及附加',
	net_profit NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '项目净利润',
	net_margin_rate NUMERIC(10, 4) NOT NULL DEFAULT 0 COMMENT '净利率(%)',
	detail_json TEXT NULL COMMENT '瀑布明细 JSON',
	created_by INTEGER NULL,
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(project_id) REFERENCES projects (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='项目利润瀑布快照';

CREATE INDEX ix_profit_snapshot_project
	ON project_profit_snapshots (tenant_id, project_id);
CREATE INDEX ix_profit_snapshot_date
	ON project_profit_snapshots (snapshot_date);
