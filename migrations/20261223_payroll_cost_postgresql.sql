-- 人工核算账期、版本、事件、分录、原单唯一约束。请先备份并在维护窗口执行。

CREATE TABLE IF NOT EXISTS labor_periods (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	period VARCHAR(7) NOT NULL,
	revision INTEGER NOT NULL DEFAULT 0,
	current_id INTEGER,
	status VARCHAR(24) NOT NULL DEFAULT 'OPEN',
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_labor_month UNIQUE (tenant_id, period),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id)
);

CREATE TABLE IF NOT EXISTS labor_runs (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	period_id INTEGER NOT NULL,
	version INTEGER NOT NULL,
	status VARCHAR(24) NOT NULL DEFAULT 'DRAFT',
	maker_id INTEGER NOT NULL,
	reviewer_id INTEGER,
	approval_id INTEGER,
	source VARCHAR(24) NOT NULL,
	fingerprint VARCHAR(64) NOT NULL,
	data TEXT NOT NULL,
	closed_at TIMESTAMP WITHOUT TIME ZONE,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_labor_version UNIQUE (period_id, version),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(period_id) REFERENCES labor_periods (id),
	FOREIGN KEY(maker_id) REFERENCES users (id),
	FOREIGN KEY(reviewer_id) REFERENCES users (id),
	FOREIGN KEY(approval_id) REFERENCES approval_instances (id)
);

CREATE TABLE IF NOT EXISTS labor_events (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	period_id INTEGER NOT NULL,
	run_id INTEGER NOT NULL,
	revision INTEGER NOT NULL,
	actor_id INTEGER NOT NULL,
	action VARCHAR(24) NOT NULL,
	request_id VARCHAR(36) NOT NULL,
	digest VARCHAR(64) NOT NULL,
	note VARCHAR(600) NOT NULL,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_labor_event UNIQUE (period_id, revision),
	CONSTRAINT uq_labor_request UNIQUE (tenant_id, request_id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(period_id) REFERENCES labor_periods (id),
	FOREIGN KEY(run_id) REFERENCES labor_runs (id),
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE IF NOT EXISTS labor_postings (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	run_id INTEGER NOT NULL,
	destination VARCHAR(80) NOT NULL,
	kind VARCHAR(16) NOT NULL,
	amount NUMERIC(14, 2) NOT NULL,
	project_cost_id INTEGER,
	rd_cost_id INTEGER,
	original_id INTEGER,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_labor_posting UNIQUE (run_id, destination, kind),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(run_id) REFERENCES labor_runs (id),
	FOREIGN KEY(project_cost_id) REFERENCES project_costs (id),
	FOREIGN KEY(rd_cost_id) REFERENCES rd_cost (id),
	FOREIGN KEY(original_id) REFERENCES labor_postings (id)
);

CREATE TABLE IF NOT EXISTS cost_origins (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	origin VARCHAR(96) NOT NULL,
	fingerprint VARCHAR(64) NOT NULL,
	actor_id INTEGER,
	record_id INTEGER,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_cost_origin UNIQUE (tenant_id, origin),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id)
);

CREATE INDEX IF NOT EXISTS ix_cost_origin_record ON cost_origins (tenant_id, record_id);

CREATE TABLE IF NOT EXISTS labor_access (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	actor_id INTEGER NOT NULL,
	period VARCHAR(7) NOT NULL,
	run_id INTEGER,
	purpose VARCHAR(24) NOT NULL,
	accessed_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(actor_id) REFERENCES users (id),
	FOREIGN KEY(run_id) REFERENCES labor_runs (id)
);

CREATE INDEX IF NOT EXISTS ix_labor_access_month ON labor_access (tenant_id, period, accessed_at);

CREATE TABLE IF NOT EXISTS labor_time_links (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	timesheet_id INTEGER NOT NULL,
	machine_id INTEGER,
	work_order_id INTEGER,
	start_at VARCHAR(5),
	end_at VARCHAR(5),
	reference VARCHAR(100),
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	UNIQUE (timesheet_id),
	FOREIGN KEY(timesheet_id) REFERENCES timesheet (id) ON DELETE CASCADE,
	FOREIGN KEY(machine_id) REFERENCES machines (id),
	FOREIGN KEY(work_order_id) REFERENCES work_order (id)
);

CREATE INDEX IF NOT EXISTS ix_labor_order ON labor_time_links (tenant_id, work_order_id);

CREATE TABLE IF NOT EXISTS cost_documents (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	actor_id INTEGER NOT NULL,
	project_id INTEGER,
	kind VARCHAR(28) NOT NULL,
	reference VARCHAR(96) NOT NULL,
	fingerprint VARCHAR(64) NOT NULL,
	data TEXT NOT NULL,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_cost_document UNIQUE (tenant_id, kind, reference),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(actor_id) REFERENCES users (id),
	FOREIGN KEY(project_id) REFERENCES projects (id)
);

CREATE INDEX IF NOT EXISTS ix_cost_document_scope ON cost_documents (tenant_id, kind, project_id);

-- 为已存在的两张明细表扩展单位成本精度。保留原整数位、列默认值与约束。
-- 在应用维护窗口内执行。本操作可能获取表锁。已经支持四位的列不会被缩窄。
DO $presale_unit_price$
DECLARE
    item record;
    actual record;
BEGIN
    FOR item IN SELECT * FROM (VALUES
        ('presale_solution_cost', 'unit_price'),
        ('quote_items', 'cost')
    ) AS target(tbl, col)
    LOOP
        SELECT data_type, numeric_precision, numeric_scale INTO actual
          FROM information_schema.columns
         WHERE table_schema = current_schema() AND table_name = item.tbl
           AND column_name = item.col;
        IF NOT FOUND OR actual.data_type <> 'numeric' THEN
            RAISE EXCEPTION 'Check unit_price column %.% before migration', item.tbl, item.col;
        END IF;
        -- 无长度限制的 NUMERIC 已能存储四位小数。
        IF actual.numeric_scale IS NOT NULL AND actual.numeric_scale < 4 THEN
            EXECUTE format(
                'ALTER TABLE %I.%I ALTER COLUMN %I TYPE numeric(%s,4)',
                current_schema(), item.tbl, item.col,
                greatest(10, actual.numeric_precision - actual.numeric_scale) + 4
            );
        END IF;
    END LOOP;
END
$presale_unit_price$;
