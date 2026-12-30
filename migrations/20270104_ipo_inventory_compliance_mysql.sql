-- IPO 存货账实核查（MySQL）
-- 2027-01-04

CREATE TABLE IF NOT EXISTS ipo_inventory_tenant_configs (
	id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
	tenant_id INT NOT NULL,
	overdue_days_threshold INT NOT NULL DEFAULT 180 COMMENT '发出商品超期天数阈值',
	over_bom_pct_threshold DECIMAL(8, 4) NOT NULL DEFAULT 0.15 COMMENT '领料超BOM阈值',
	stale_days_180 INT NOT NULL DEFAULT 180 COMMENT '呆滞无动销天数(短期)',
	stale_days_365 INT NOT NULL DEFAULT 365 COMMENT '呆滞无动销天数(长期)',
	is_active TINYINT(1) NOT NULL DEFAULT 1 COMMENT '是否启用',
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	UNIQUE KEY uq_ipo_inv_cfg_tenant (tenant_id),
	CONSTRAINT fk_ipo_inv_cfg_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='IPO存货合规租户阈值';

CREATE TABLE IF NOT EXISTS ipo_inventory_audit_snapshots (
	id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
	tenant_id INT NOT NULL,
	snapshot_no VARCHAR(40) NOT NULL COMMENT '快照编号',
	as_of_date DATE NOT NULL COMMENT '核查截止日',
	status VARCHAR(24) NOT NULL DEFAULT 'READY' COMMENT '状态',
	shipped_balance DECIMAL(14, 2) NOT NULL DEFAULT 0 COMMENT '发出商品余额',
	overdue_count INT NOT NULL DEFAULT 0 COMMENT '发出商品超期项数',
	stale_ratio DECIMAL(8, 4) NOT NULL DEFAULT 0 COMMENT '呆滞存货金额占比',
	variance_count INT NOT NULL DEFAULT 0 COMMENT '账实差异项数',
	consumption_alert_count INT NOT NULL DEFAULT 0 COMMENT '项目异常耗用红灯数',
	finding_count INT NOT NULL DEFAULT 0 COMMENT '核查发现总行数',
	notes LONGTEXT NULL COMMENT '备注',
	created_by INT NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	UNIQUE KEY uq_ipo_inv_snap_no (tenant_id, snapshot_no),
	KEY ix_ipo_inv_snap_as_of (tenant_id, as_of_date),
	KEY ix_ipo_inv_snap_status (tenant_id, status),
	CONSTRAINT fk_ipo_inv_snap_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_ipo_inv_snap_creator FOREIGN KEY (created_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='IPO存货合规核查快照';

CREATE TABLE IF NOT EXISTS ipo_inventory_audit_findings (
	id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
	tenant_id INT NOT NULL,
	snapshot_id INT NOT NULL,
	category VARCHAR(40) NOT NULL COMMENT '核查类别',
	aging_bucket VARCHAR(16) NULL COMMENT '库龄段',
	project_id INT NULL,
	customer_id INT NULL,
	material_id INT NULL,
	ref_type VARCHAR(40) NULL,
	ref_id INT NULL,
	ref_no VARCHAR(80) NULL,
	title VARCHAR(300) NOT NULL,
	project_code VARCHAR(40) NULL,
	customer_name VARCHAR(200) NULL,
	material_code VARCHAR(50) NULL,
	material_name VARCHAR(200) NULL,
	qty DECIMAL(14, 4) NULL,
	amount DECIMAL(14, 2) NOT NULL DEFAULT 0,
	aging_days INT NULL,
	is_red_flag TINYINT(1) NOT NULL DEFAULT 0,
	impairment_hint DECIMAL(14, 2) NULL,
	detail LONGTEXT NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	KEY ix_ipo_inv_find_snap (tenant_id, snapshot_id),
	KEY ix_ipo_inv_find_cat (tenant_id, category),
	KEY ix_ipo_inv_find_red (tenant_id, is_red_flag),
	CONSTRAINT fk_ipo_inv_find_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_ipo_inv_find_snap FOREIGN KEY (snapshot_id) REFERENCES ipo_inventory_audit_snapshots (id),
	CONSTRAINT fk_ipo_inv_find_project FOREIGN KEY (project_id) REFERENCES projects (id),
	CONSTRAINT fk_ipo_inv_find_customer FOREIGN KEY (customer_id) REFERENCES customers (id),
	CONSTRAINT fk_ipo_inv_find_material FOREIGN KEY (material_id) REFERENCES materials (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='IPO存货合规核查发现';

CREATE TABLE IF NOT EXISTS ipo_stocktake_variances (
	id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
	tenant_id INT NOT NULL,
	variance_no VARCHAR(40) NOT NULL COMMENT '差异单号',
	snapshot_id INT NULL,
	material_id INT NULL,
	material_code VARCHAR(50) NOT NULL,
	material_name VARCHAR(200) NOT NULL,
	location VARCHAR(100) NULL,
	book_qty DECIMAL(14, 4) NOT NULL DEFAULT 0,
	count_qty DECIMAL(14, 4) NOT NULL DEFAULT 0,
	diff_qty DECIMAL(14, 4) NOT NULL DEFAULT 0,
	unit_price DECIMAL(12, 4) NOT NULL DEFAULT 0,
	diff_amount DECIMAL(14, 2) NOT NULL DEFAULT 0,
	reason LONGTEXT NULL,
	status VARCHAR(24) NOT NULL DEFAULT 'OPEN',
	count_date DATE NULL,
	closed_at DATETIME NULL,
	created_by INT NULL,
	notes LONGTEXT NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	UNIQUE KEY uq_ipo_stk_var_no (tenant_id, variance_no),
	KEY ix_ipo_stk_var_status (tenant_id, status),
	KEY ix_ipo_stk_var_material (tenant_id, material_id),
	CONSTRAINT fk_ipo_stk_var_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_ipo_stk_var_snap FOREIGN KEY (snapshot_id) REFERENCES ipo_inventory_audit_snapshots (id),
	CONSTRAINT fk_ipo_stk_var_material FOREIGN KEY (material_id) REFERENCES materials (id),
	CONSTRAINT fk_ipo_stk_var_creator FOREIGN KEY (created_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='IPO存货盘点账实差异';

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'finance:inventory_compliance:read','查看IPO存货账实核查','FINANCE','VIEW',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='finance:inventory_compliance:read');
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'finance:inventory_compliance:write','维护IPO存货账实核查','FINANCE','UPDATE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='finance:inventory_compliance:write');

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE LOWER(r.role_code) IN ('admin','gm','finance','finance_manager','fi','cfo','accounting')
  AND p.perm_code IN (
    'finance:inventory_compliance:read','finance:inventory_compliance:write'
  )
  AND NOT EXISTS(
    SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id
  );
