-- 研发样机与报废处置台账（IPO 内控 ZG-030/ZG-031）

CREATE TABLE IF NOT EXISTS rd_prototypes (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	prototype_no VARCHAR(50) NOT NULL,
	name VARCHAR(200) NOT NULL,
	spec_model VARCHAR(200),
	source VARCHAR(20) NOT NULL,
	rd_project_id INTEGER,
	material_cost NUMERIC(14, 2) NOT NULL DEFAULT 0,
	status VARCHAR(20) NOT NULL,
	custodian_id INTEGER,
	custodian_name VARCHAR(50),
	storage_location VARCHAR(200),
	inbound_date DATE,
	remark TEXT,
	is_active BOOLEAN NOT NULL DEFAULT TRUE,
	created_by INTEGER,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_rd_prototypes_tenant_no UNIQUE (tenant_id, prototype_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(rd_project_id) REFERENCES rd_project (id),
	FOREIGN KEY(custodian_id) REFERENCES users (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS idx_rd_prototypes_project ON rd_prototypes (rd_project_id);
CREATE INDEX IF NOT EXISTS idx_rd_prototypes_status ON rd_prototypes (status);
CREATE INDEX IF NOT EXISTS idx_rd_prototypes_tenant ON rd_prototypes (tenant_id);

CREATE TABLE IF NOT EXISTS rd_prototype_status_logs (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	prototype_id INTEGER NOT NULL,
	from_status VARCHAR(20),
	to_status VARCHAR(20) NOT NULL,
	changed_by INTEGER NOT NULL,
	changed_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	approval_ref VARCHAR(100),
	basis_note TEXT,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(prototype_id) REFERENCES rd_prototypes (id),
	FOREIGN KEY(changed_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS idx_rd_proto_status_log_proto ON rd_prototype_status_logs (prototype_id);
CREATE INDEX IF NOT EXISTS idx_rd_proto_status_log_tenant ON rd_prototype_status_logs (tenant_id);

CREATE TABLE IF NOT EXISTS rd_prototype_movements (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	prototype_id INTEGER NOT NULL,
	movement_type VARCHAR(30) NOT NULL,
	from_location VARCHAR(200),
	to_location VARCHAR(200),
	from_custodian VARCHAR(50),
	to_custodian VARCHAR(50),
	note TEXT,
	recorded_by INTEGER NOT NULL,
	recorded_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(prototype_id) REFERENCES rd_prototypes (id),
	FOREIGN KEY(recorded_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS idx_rd_proto_movement_proto ON rd_prototype_movements (prototype_id);
CREATE INDEX IF NOT EXISTS idx_rd_proto_movement_tenant ON rd_prototype_movements (tenant_id);

CREATE TABLE IF NOT EXISTS rd_scrap_disposals (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	scrap_no VARCHAR(50) NOT NULL,
	rd_project_id INTEGER,
	prototype_id INTEGER,
	scrap_reason TEXT NOT NULL,
	technical_conclusion TEXT,
	book_cost NUMERIC(14, 2) NOT NULL DEFAULT 0,
	residual_value_assessed NUMERIC(14, 2) NOT NULL DEFAULT 0,
	disposal_method VARCHAR(30),
	residual_received_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	voucher_no VARCHAR(100),
	attachment_refs TEXT,
	status VARCHAR(20) NOT NULL,
	submitted_by INTEGER,
	submitted_at TIMESTAMP WITHOUT TIME ZONE,
	approved_by INTEGER,
	approved_at TIMESTAMP WITHOUT TIME ZONE,
	approval_remark TEXT,
	disposed_by INTEGER,
	disposed_at TIMESTAMP WITHOUT TIME ZONE,
	remark TEXT,
	created_by INTEGER,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_rd_scrap_tenant_no UNIQUE (tenant_id, scrap_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(rd_project_id) REFERENCES rd_project (id),
	FOREIGN KEY(prototype_id) REFERENCES rd_prototypes (id),
	FOREIGN KEY(submitted_by) REFERENCES users (id),
	FOREIGN KEY(approved_by) REFERENCES users (id),
	FOREIGN KEY(disposed_by) REFERENCES users (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS idx_rd_scrap_project ON rd_scrap_disposals (rd_project_id);
CREATE INDEX IF NOT EXISTS idx_rd_scrap_prototype ON rd_scrap_disposals (prototype_id);
CREATE INDEX IF NOT EXISTS idx_rd_scrap_status ON rd_scrap_disposals (status);
CREATE INDEX IF NOT EXISTS idx_rd_scrap_tenant ON rd_scrap_disposals (tenant_id);

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'rd_prototype:read','研发样机台账查看','rd_prototype','READ','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='rd_prototype:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'rd_prototype:write','研发样机台账维护','rd_prototype','WRITE','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='rd_prototype:write');

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'rd_prototype:scrap','研发报废处置','rd_prototype','SCRAP','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='rd_prototype:scrap');

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'rd_prototype:approve','研发报废审批','rd_prototype','APPROVE','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='rd_prototype:approve');

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'rd_prototype:export','研发样机报废导出','rd_prototype','EXPORT','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='rd_prototype:export');
