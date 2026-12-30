-- IPO 收入确认规则引擎 + 先备货后签合同治理 + 六单穿行底稿（北交所财务核查）

CREATE TABLE IF NOT EXISTS revenue_recognition_rules (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	rule_no VARCHAR(40) NOT NULL COMMENT '规则编号',
	contract_id INTEGER COMMENT '合同ID',
	project_id INTEGER COMMENT '项目ID',
	business_type VARCHAR(40) NOT NULL DEFAULT 'NON_STANDARD_EQUIPMENT' COMMENT '业务类型',
	recognition_mode VARCHAR(40) NOT NULL DEFAULT 'FINAL_ACCEPTANCE' COMMENT '确认模式',
	milestone_splits_json LONGTEXT COMMENT '里程碑拆分比例JSON',
	over_time_basis VARCHAR(40) DEFAULT 'PROJECT_PROGRESS' COMMENT '履约进度确认口径',
	amount_variance_threshold NUMERIC(8, 4) NOT NULL DEFAULT 1.0 COMMENT '金额偏差告警阈值(%)',
	is_active TINYINT(1) NOT NULL DEFAULT 1 COMMENT '是否启用',
	remark VARCHAR(500) COMMENT '备注',
	created_by INTEGER,
	updated_by INTEGER,
	created_at DATETIME NOT NULL COMMENT '创建时间',
	updated_at DATETIME NOT NULL COMMENT '更新时间',
	PRIMARY KEY (id),
	CONSTRAINT uq_rrr_tenant_rule_no UNIQUE (tenant_id, rule_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_rrr_tenant_contract ON revenue_recognition_rules (tenant_id, contract_id);
CREATE INDEX ix_rrr_tenant_mode ON revenue_recognition_rules (tenant_id, recognition_mode);
CREATE INDEX ix_rrr_tenant_active ON revenue_recognition_rules (tenant_id, is_active);

CREATE TABLE IF NOT EXISTS revenue_recognition_records (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	record_no VARCHAR(40) NOT NULL COMMENT '确认单号',
	rule_id INTEGER COMMENT '规则ID',
	contract_id INTEGER NOT NULL COMMENT '合同ID',
	project_id INTEGER COMMENT '项目ID',
	recognition_mode VARCHAR(40) NOT NULL COMMENT '确认模式',
	recognized_amount NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '确认金额(不含税)',
	recognized_amount_tax NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '确认税额',
	recognized_amount_gross NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '确认含税金额',
	recognized_date DATE NOT NULL COMMENT '收入确认日',
	recognition_basis VARCHAR(200) COMMENT '确认依据说明',
	milestone_name VARCHAR(100) COMMENT '里程碑名称',
	progress_pct NUMERIC(8, 4) COMMENT '履约进度百分比',
	status VARCHAR(20) NOT NULL DEFAULT 'DRAFT' COMMENT '状态',
	precondition_passed TINYINT(1) NOT NULL DEFAULT 0 COMMENT '前置条件是否通过',
	precondition_detail LONGTEXT COMMENT '前置校验明细JSON',
	cutoff_risk_flag VARCHAR(40) COMMENT '截止性风险标记',
	block_reason VARCHAR(500) COMMENT '拦截原因',
	voucher_batch_no VARCHAR(40) COMMENT '关联财务凭证批次号',
	created_by INTEGER,
	confirmed_by INTEGER,
	confirmed_at DATETIME,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_rrrec_tenant_record_no UNIQUE (tenant_id, record_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_rrrec_tenant_contract ON revenue_recognition_records (tenant_id, contract_id);
CREATE INDEX ix_rrrec_tenant_project ON revenue_recognition_records (tenant_id, project_id);
CREATE INDEX ix_rrrec_tenant_status ON revenue_recognition_records (tenant_id, status);
CREATE INDEX ix_rrrec_tenant_recog_date ON revenue_recognition_records (tenant_id, recognized_date);
CREATE INDEX ix_rrrec_tenant_cutoff ON revenue_recognition_records (tenant_id, cutoff_risk_flag);

CREATE TABLE IF NOT EXISTS pre_contract_stocking_records (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	stocking_no VARCHAR(40) NOT NULL COMMENT '特批单号',
	project_id INTEGER COMMENT '项目ID',
	opportunity_id INTEGER COMMENT '商机ID',
	contract_id INTEGER COMMENT '补签合同ID',
	trigger_type VARCHAR(40) NOT NULL DEFAULT 'STOCKING' COMMENT '触发类型',
	trigger_ref VARCHAR(100) COMMENT '触发单据号',
	first_action_date DATE NOT NULL COMMENT '首次备货/发货日',
	estimated_amount NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '预估金额',
	special_reason TEXT NOT NULL COMMENT '特批原因',
	applicant_id INTEGER NOT NULL COMMENT '申请人',
	approver_id INTEGER NOT NULL COMMENT '审批人',
	approved_at DATETIME COMMENT '审批时间',
	expected_contract_date DATE NOT NULL COMMENT '预计补签截止日',
	actual_contract_date DATE COMMENT '实际补签合同日',
	days_to_contract INTEGER COMMENT '补签间隔天数',
	status VARCHAR(20) NOT NULL DEFAULT 'PENDING' COMMENT '状态',
	is_overdue TINYINT(1) NOT NULL DEFAULT 0 COMMENT '是否逾期未补签',
	revenue_blocked TINYINT(1) NOT NULL DEFAULT 1 COMMENT '禁止收入确认',
	remark VARCHAR(500) COMMENT '备注',
	created_by INTEGER,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_pcs_tenant_stocking_no UNIQUE (tenant_id, stocking_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_pcs_tenant_project ON pre_contract_stocking_records (tenant_id, project_id);
CREATE INDEX ix_pcs_tenant_status ON pre_contract_stocking_records (tenant_id, status);
CREATE INDEX ix_pcs_tenant_due ON pre_contract_stocking_records (tenant_id, expected_contract_date);
CREATE INDEX ix_pcs_tenant_overdue ON pre_contract_stocking_records (tenant_id, is_overdue);
