-- 人工核算账期、版本、事件、分录、原单唯一约束。请先备份并在维护窗口执行。

CREATE TABLE IF NOT EXISTS labor_periods (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	period VARCHAR(7) NOT NULL COMMENT '工资所属月',
	revision INTEGER NOT NULL DEFAULT 0 COMMENT '并发版本',
	current_id INTEGER COMMENT '当前批次',
	status VARCHAR(24) NOT NULL DEFAULT 'OPEN',
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_labor_month UNIQUE (tenant_id, period),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS labor_runs (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	period_id INTEGER NOT NULL,
	version INTEGER NOT NULL,
	status VARCHAR(24) NOT NULL DEFAULT 'DRAFT',
	maker_id INTEGER NOT NULL,
	reviewer_id INTEGER,
	approval_id INTEGER,
	source VARCHAR(24) NOT NULL,
	fingerprint VARCHAR(64) NOT NULL COMMENT '原始输入、人员映射及已核工时摘要',
	data LONGTEXT NOT NULL COMMENT '薪酬与核对快照密文',
	closed_at DATETIME,
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_labor_version UNIQUE (period_id, version),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(period_id) REFERENCES labor_periods (id),
	FOREIGN KEY(maker_id) REFERENCES users (id),
	FOREIGN KEY(reviewer_id) REFERENCES users (id),
	FOREIGN KEY(approval_id) REFERENCES approval_instances (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS labor_events (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	period_id INTEGER NOT NULL,
	run_id INTEGER NOT NULL,
	revision INTEGER NOT NULL,
	actor_id INTEGER NOT NULL,
	action VARCHAR(24) NOT NULL,
	request_id VARCHAR(36) NOT NULL,
	digest VARCHAR(64) NOT NULL,
	note VARCHAR(600) NOT NULL,
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_labor_event UNIQUE (period_id, revision),
	CONSTRAINT uq_labor_request UNIQUE (tenant_id, request_id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(period_id) REFERENCES labor_periods (id),
	FOREIGN KEY(run_id) REFERENCES labor_runs (id),
	FOREIGN KEY(actor_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS labor_postings (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	run_id INTEGER NOT NULL,
	destination VARCHAR(80) NOT NULL,
	kind VARCHAR(16) NOT NULL,
	amount NUMERIC(14, 2) NOT NULL,
	project_cost_id INTEGER,
	rd_cost_id INTEGER,
	original_id INTEGER,
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_labor_posting UNIQUE (run_id, destination, kind),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(run_id) REFERENCES labor_runs (id),
	FOREIGN KEY(project_cost_id) REFERENCES project_costs (id),
	FOREIGN KEY(rd_cost_id) REFERENCES rd_cost (id),
	FOREIGN KEY(original_id) REFERENCES labor_postings (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS cost_origins (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	origin VARCHAR(96) NOT NULL COMMENT '来源类型及原单标识',
	fingerprint VARCHAR(64) NOT NULL,
	actor_id INTEGER,
	record_id INTEGER,
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_cost_origin UNIQUE (tenant_id, origin),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
 INDEX ix_cost_origin_record (tenant_id, record_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS labor_access (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	actor_id INTEGER NOT NULL,
	period VARCHAR(7) NOT NULL,
	run_id INTEGER,
	purpose VARCHAR(24) NOT NULL,
	accessed_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(actor_id) REFERENCES users (id),
	FOREIGN KEY(run_id) REFERENCES labor_runs (id),
 INDEX ix_labor_access_month (tenant_id, period, accessed_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS labor_time_links (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	timesheet_id INTEGER NOT NULL,
	machine_id INTEGER,
	work_order_id INTEGER,
	start_at VARCHAR(5),
	end_at VARCHAR(5),
	reference VARCHAR(100),
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	UNIQUE (timesheet_id),
	FOREIGN KEY(timesheet_id) REFERENCES timesheet (id) ON DELETE CASCADE,
	FOREIGN KEY(machine_id) REFERENCES machines (id),
	FOREIGN KEY(work_order_id) REFERENCES work_order (id),
 INDEX ix_labor_order (tenant_id, work_order_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS cost_documents (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	actor_id INTEGER NOT NULL,
	project_id INTEGER,
	kind VARCHAR(28) NOT NULL,
	reference VARCHAR(96) NOT NULL,
	fingerprint VARCHAR(64) NOT NULL,
	data LONGTEXT NOT NULL,
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_cost_document UNIQUE (tenant_id, kind, reference),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(actor_id) REFERENCES users (id),
	FOREIGN KEY(project_id) REFERENCES projects (id),
 INDEX ix_cost_document_scope (tenant_id, kind, project_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 扩大既有单位成本列的精度。维护窗口内执行，MySQL DDL 可能隐式提交及锁表。
-- 仅处理标准 DECIMAL 列。保留原整数位、可空性、默认值、无符号属性和注释。
-- 对未知结构直接停止，不自动猜测类型。已升级的列不重复 ALTER。
SET @presale_cost_sql = NULL;
SELECT IF(numeric_scale >= 4, 'DO 0', CONCAT(
  'ALTER TABLE presale_solution_cost MODIFY COLUMN unit_price DECIMAL(',
  GREATEST(10, numeric_precision - numeric_scale) + 4, ',4)',
  IF(LOCATE('unsigned', column_type), ' UNSIGNED', ''),
  IF(is_nullable = 'YES', ' NULL', ' NOT NULL'),
  IF(column_default IS NULL, '', CONCAT(' DEFAULT ', column_default)),
  ' COMMENT ''', REPLACE(column_comment, '''', ''''''), ''''
)) INTO @presale_cost_sql FROM information_schema.columns
WHERE table_schema = DATABASE() AND table_name = 'presale_solution_cost'
  AND column_name = 'unit_price' AND data_type = 'decimal' AND extra = '';

SET @quote_cost_sql = NULL;
SELECT IF(numeric_scale >= 4, 'DO 0', CONCAT(
  'ALTER TABLE quote_items MODIFY COLUMN cost DECIMAL(',
  GREATEST(10, numeric_precision - numeric_scale) + 4, ',4)',
  IF(LOCATE('unsigned', column_type), ' UNSIGNED', ''),
  IF(is_nullable = 'YES', ' NULL', ' NOT NULL'),
  IF(column_default IS NULL, '', CONCAT(' DEFAULT ', column_default)),
  ' COMMENT ''', REPLACE(column_comment, '''', ''''''), ''''
)) INTO @quote_cost_sql FROM information_schema.columns
WHERE table_schema = DATABASE() AND table_name = 'quote_items'
  AND column_name = 'cost' AND data_type = 'decimal' AND extra = '';

SET @presale_cost_sql = IFNULL(@presale_cost_sql, 'SELECT 1');
PREPARE presale_unit_price_stmt FROM @presale_cost_sql;
SET @quote_cost_sql = IFNULL(@quote_cost_sql, 'SELECT 1');
PREPARE quote_unit_price_stmt FROM @quote_cost_sql;
EXECUTE presale_unit_price_stmt;
EXECUTE quote_unit_price_stmt;
DEALLOCATE PREPARE presale_unit_price_stmt;
DEALLOCATE PREPARE quote_unit_price_stmt;
