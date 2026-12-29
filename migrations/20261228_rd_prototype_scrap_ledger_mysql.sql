-- 研发样机与报废处置台账（IPO 内控 ZG-030/ZG-031）

CREATE TABLE IF NOT EXISTS rd_prototypes (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL COMMENT '租户ID',
	prototype_no VARCHAR(50) NOT NULL COMMENT '样机编号',
	name VARCHAR(200) NOT NULL COMMENT '样机名称',
	spec_model VARCHAR(200) COMMENT '规格型号',
	source VARCHAR(20) NOT NULL COMMENT '来源：SELF_MADE/PURCHASED/MODIFIED',
	rd_project_id INTEGER COMMENT '关联研发项目ID',
	material_cost NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '研发物料领用归集成本',
	status VARCHAR(20) NOT NULL COMMENT '状态',
	custodian_id INTEGER COMMENT '保管人ID',
	custodian_name VARCHAR(50) COMMENT '保管人姓名',
	storage_location VARCHAR(200) COMMENT '存放位置',
	inbound_date DATE COMMENT '入库日期',
	remark TEXT COMMENT '备注',
	is_active TINYINT(1) NOT NULL DEFAULT 1 COMMENT '是否有效',
	created_by INTEGER COMMENT '创建人ID',
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_rd_prototypes_tenant_no UNIQUE (tenant_id, prototype_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(rd_project_id) REFERENCES rd_project (id),
	FOREIGN KEY(custodian_id) REFERENCES users (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX idx_rd_prototypes_project ON rd_prototypes (rd_project_id);
CREATE INDEX idx_rd_prototypes_status ON rd_prototypes (status);
CREATE INDEX idx_rd_prototypes_tenant ON rd_prototypes (tenant_id);

CREATE TABLE IF NOT EXISTS rd_prototype_status_logs (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL COMMENT '租户ID',
	prototype_id INTEGER NOT NULL COMMENT '样机ID',
	from_status VARCHAR(20) COMMENT '原状态',
	to_status VARCHAR(20) NOT NULL COMMENT '新状态',
	changed_by INTEGER NOT NULL COMMENT '变更人ID',
	changed_at DATETIME NOT NULL COMMENT '变更时间',
	approval_ref VARCHAR(100) COMMENT '审批/依据编号',
	basis_note TEXT COMMENT '审批/依据说明',
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(prototype_id) REFERENCES rd_prototypes (id),
	FOREIGN KEY(changed_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX idx_rd_proto_status_log_proto ON rd_prototype_status_logs (prototype_id);
CREATE INDEX idx_rd_proto_status_log_tenant ON rd_prototype_status_logs (tenant_id);

CREATE TABLE IF NOT EXISTS rd_prototype_movements (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL COMMENT '租户ID',
	prototype_id INTEGER NOT NULL COMMENT '样机ID',
	movement_type VARCHAR(30) NOT NULL COMMENT '变更类型',
	from_location VARCHAR(200) COMMENT '原存放位置',
	to_location VARCHAR(200) COMMENT '新存放位置',
	from_custodian VARCHAR(50) COMMENT '原保管人',
	to_custodian VARCHAR(50) COMMENT '新保管人',
	note TEXT COMMENT '说明',
	recorded_by INTEGER NOT NULL COMMENT '登记人ID',
	recorded_at DATETIME NOT NULL COMMENT '登记时间',
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(prototype_id) REFERENCES rd_prototypes (id),
	FOREIGN KEY(recorded_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX idx_rd_proto_movement_proto ON rd_prototype_movements (prototype_id);
CREATE INDEX idx_rd_proto_movement_tenant ON rd_prototype_movements (tenant_id);

CREATE TABLE IF NOT EXISTS rd_scrap_disposals (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL COMMENT '租户ID',
	scrap_no VARCHAR(50) NOT NULL COMMENT '报废单号',
	rd_project_id INTEGER COMMENT '关联研发项目ID',
	prototype_id INTEGER COMMENT '关联样机ID',
	scrap_reason TEXT NOT NULL COMMENT '报废原因',
	technical_conclusion TEXT COMMENT '技术鉴定结论',
	book_cost NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '账面成本',
	residual_value_assessed NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '残值评估金额',
	disposal_method VARCHAR(30) COMMENT '处置方式',
	residual_received_amount NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '残值回款金额',
	voucher_no VARCHAR(100) COMMENT '财务入账凭证号',
	attachment_refs TEXT COMMENT '附件记录',
	status VARCHAR(20) NOT NULL COMMENT '状态',
	submitted_by INTEGER COMMENT '提交人ID',
	submitted_at DATETIME COMMENT '提交时间',
	approved_by INTEGER COMMENT '审批人ID',
	approved_at DATETIME COMMENT '审批时间',
	approval_remark TEXT COMMENT '审批意见',
	disposed_by INTEGER COMMENT '处置人ID',
	disposed_at DATETIME COMMENT '处置时间',
	remark TEXT COMMENT '备注',
	created_by INTEGER COMMENT '创建人ID',
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_rd_scrap_tenant_no UNIQUE (tenant_id, scrap_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(rd_project_id) REFERENCES rd_project (id),
	FOREIGN KEY(prototype_id) REFERENCES rd_prototypes (id),
	FOREIGN KEY(submitted_by) REFERENCES users (id),
	FOREIGN KEY(approved_by) REFERENCES users (id),
	FOREIGN KEY(disposed_by) REFERENCES users (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX idx_rd_scrap_project ON rd_scrap_disposals (rd_project_id);
CREATE INDEX idx_rd_scrap_prototype ON rd_scrap_disposals (prototype_id);
CREATE INDEX idx_rd_scrap_status ON rd_scrap_disposals (status);
CREATE INDEX idx_rd_scrap_tenant ON rd_scrap_disposals (tenant_id);

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'rd_prototype:read','研发样机台账查看','rd_prototype','READ',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='rd_prototype:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'rd_prototype:write','研发样机台账维护','rd_prototype','WRITE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='rd_prototype:write');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'rd_prototype:scrap','研发报废处置','rd_prototype','SCRAP',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='rd_prototype:scrap');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'rd_prototype:approve','研发报废审批','rd_prototype','APPROVE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='rd_prototype:approve');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'rd_prototype:export','研发样机报废导出','rd_prototype','EXPORT',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='rd_prototype:export');
