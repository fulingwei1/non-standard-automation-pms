-- 研发立项结题、知识产权与加计扣除辅助账（rd_tax_ledger）MySQL

CREATE TABLE IF NOT EXISTS rd_tax_configs (
    id INTEGER NOT NULL AUTO_INCREMENT,
    tenant_id INTEGER NOT NULL COMMENT '租户ID',
    full_time_ratio_threshold NUMERIC(5, 2) NOT NULL DEFAULT 50 COMMENT '专职研发工时占比阈值(%)',
    other_expense_cap_ratio NUMERIC(5, 2) NOT NULL DEFAULT 10 COMMENT '其他相关费用上限占比(%)',
    is_active TINYINT(1) DEFAULT 1 COMMENT '是否启用',
    remark VARCHAR(500) COMMENT '备注',
    created_at DATETIME COMMENT '创建时间',
    updated_at DATETIME COMMENT '更新时间',
    PRIMARY KEY (id),
    CONSTRAINT uq_rd_tax_config_tenant UNIQUE (tenant_id),
    FOREIGN KEY (tenant_id) REFERENCES tenants (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='研发加计扣除辅助账租户配置';

CREATE TABLE IF NOT EXISTS rd_tax_projects (
    id INTEGER NOT NULL AUTO_INCREMENT,
    tenant_id INTEGER NOT NULL COMMENT '租户ID',
    initiation_no VARCHAR(50) NOT NULL COMMENT '立项编号',
    project_name VARCHAR(200) NOT NULL COMMENT '研发项目名称',
    research_goal TEXT COMMENT '研发目标',
    research_content TEXT COMMENT '研发内容',
    budget_amount NUMERIC(14, 2) DEFAULT 0 COMMENT '预算金额',
    planned_start_date DATE NOT NULL COMMENT '计划开始日期',
    planned_end_date DATE NOT NULL COMMENT '计划结束日期',
    actual_start_date DATE COMMENT '实际开始日期',
    actual_end_date DATE COMMENT '实际结束日期',
    project_manager_id INTEGER COMMENT '负责人用户ID',
    project_manager_name VARCHAR(50) COMMENT '负责人姓名',
    approval_status VARCHAR(20) DEFAULT 'PENDING' COMMENT '审批状态',
    approval_comment TEXT COMMENT '审批意见',
    approved_at DATETIME COMMENT '审批通过时间',
    status VARCHAR(20) DEFAULT 'DRAFT' COMMENT '项目状态',
    closure_result TEXT COMMENT '结题成果说明',
    closure_failure_reason TEXT COMMENT '失败/终止说明',
    closed_at DATETIME COMMENT '结题归档时间',
    is_active TINYINT(1) DEFAULT 1 COMMENT '是否有效',
    created_at DATETIME COMMENT '创建时间',
    updated_at DATETIME COMMENT '更新时间',
    PRIMARY KEY (id),
    CONSTRAINT uq_rd_tax_project_no UNIQUE (tenant_id, initiation_no),
    FOREIGN KEY (tenant_id) REFERENCES tenants (id),
    FOREIGN KEY (project_manager_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='研发税务辅助账立项主表';

CREATE INDEX idx_rd_tax_project_tenant ON rd_tax_projects (tenant_id);
CREATE INDEX idx_rd_tax_project_status ON rd_tax_projects (tenant_id, status);

CREATE TABLE IF NOT EXISTS rd_tax_milestone_reviews (
    id INTEGER NOT NULL AUTO_INCREMENT,
    tenant_id INTEGER NOT NULL COMMENT '租户ID',
    project_id INTEGER NOT NULL COMMENT '立项项目ID',
    review_type VARCHAR(20) NOT NULL COMMENT '评审类型',
    review_date DATE NOT NULL COMMENT '评审日期',
    conclusion VARCHAR(20) NOT NULL COMMENT '结论',
    summary TEXT COMMENT '评审摘要',
    attachment_list JSON COMMENT '附件清单',
    reviewer_name VARCHAR(100) COMMENT '评审人',
    created_at DATETIME COMMENT '创建时间',
    updated_at DATETIME COMMENT '更新时间',
    PRIMARY KEY (id),
    FOREIGN KEY (tenant_id) REFERENCES tenants (id),
    FOREIGN KEY (project_id) REFERENCES rd_tax_projects (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='研发阶段里程碑评审记录';

CREATE INDEX idx_rd_tax_milestone_project ON rd_tax_milestone_reviews (tenant_id, project_id);

CREATE TABLE IF NOT EXISTS rd_tax_personnel_hours (
    id INTEGER NOT NULL AUTO_INCREMENT,
    tenant_id INTEGER NOT NULL COMMENT '租户ID',
    user_id INTEGER NOT NULL COMMENT '人员用户ID',
    employee_name VARCHAR(50) NOT NULL COMMENT '姓名',
    year INTEGER NOT NULL COMMENT '年度',
    month INTEGER NOT NULL DEFAULT 0 COMMENT '月份1-12；0=年度汇总',
    rd_hours NUMERIC(10, 2) NOT NULL DEFAULT 0 COMMENT '研发工时',
    total_hours NUMERIC(10, 2) NOT NULL DEFAULT 0 COMMENT '总工时',
    rd_ratio NUMERIC(5, 2) NOT NULL DEFAULT 0 COMMENT '研发工时占比(%)',
    is_full_time TINYINT(1) DEFAULT 0 COMMENT '是否专职研发',
    mix_warning TINYINT(1) DEFAULT 0 COMMENT '生产混同预警',
    warning_reason VARCHAR(500) COMMENT '预警原因',
    created_at DATETIME COMMENT '创建时间',
    updated_at DATETIME COMMENT '更新时间',
    PRIMARY KEY (id),
    CONSTRAINT uq_rd_tax_personnel_period UNIQUE (tenant_id, user_id, year, month),
    FOREIGN KEY (tenant_id) REFERENCES tenants (id),
    FOREIGN KEY (user_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='研发人员工时占比核算表';

CREATE INDEX idx_rd_tax_personnel_tenant_year ON rd_tax_personnel_hours (tenant_id, year);
CREATE INDEX idx_rd_tax_personnel_full_time ON rd_tax_personnel_hours (tenant_id, is_full_time);

CREATE TABLE IF NOT EXISTS rd_tax_ip_assets (
    id INTEGER NOT NULL AUTO_INCREMENT,
    tenant_id INTEGER NOT NULL COMMENT '租户ID',
    ip_type VARCHAR(20) NOT NULL COMMENT '知识产权类型',
    title VARCHAR(200) NOT NULL COMMENT '名称',
    application_no VARCHAR(100) COMMENT '申请号',
    grant_no VARCHAR(100) COMMENT '授权号/登记号',
    application_date DATE COMMENT '申请日',
    grant_date DATE COMMENT '授权日/登记日',
    inventors VARCHAR(500) COMMENT '发明人/创作人',
    legal_status VARCHAR(30) DEFAULT 'PENDING' COMMENT '法律状态',
    project_id INTEGER COMMENT '关联研发立项项目ID',
    linked_product VARCHAR(200) COMMENT '关联销售产品',
    linked_contract_no VARCHAR(100) COMMENT '关联合同编号',
    core_tech_revenue NUMERIC(14, 2) DEFAULT 0 COMMENT '核心技术相关收入',
    is_core_technology TINYINT(1) DEFAULT 0 COMMENT '是否核心技术',
    remark TEXT COMMENT '备注',
    is_active TINYINT(1) DEFAULT 1 COMMENT '是否有效',
    created_at DATETIME COMMENT '创建时间',
    updated_at DATETIME COMMENT '更新时间',
    PRIMARY KEY (id),
    FOREIGN KEY (tenant_id) REFERENCES tenants (id),
    FOREIGN KEY (project_id) REFERENCES rd_tax_projects (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='知识产权与核心技术映射台账';

CREATE INDEX idx_rd_tax_ip_tenant ON rd_tax_ip_assets (tenant_id);
CREATE INDEX idx_rd_tax_ip_type ON rd_tax_ip_assets (tenant_id, ip_type);
CREATE INDEX idx_rd_tax_ip_project ON rd_tax_ip_assets (tenant_id, project_id);

CREATE TABLE IF NOT EXISTS rd_tax_expense_entries (
    id INTEGER NOT NULL AUTO_INCREMENT,
    tenant_id INTEGER NOT NULL COMMENT '租户ID',
    project_id INTEGER NOT NULL COMMENT '立项项目ID',
    fiscal_year INTEGER NOT NULL COMMENT '所属年度',
    expense_date DATE NOT NULL COMMENT '费用发生日期',
    category VARCHAR(30) NOT NULL COMMENT '费用大类',
    amount NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '费用金额',
    deductible_amount NUMERIC(14, 2) NOT NULL DEFAULT 0 COMMENT '可加计扣除金额',
    description VARCHAR(500) COMMENT '费用说明',
    voucher_no VARCHAR(100) COMMENT '凭证号',
    is_active TINYINT(1) DEFAULT 1 COMMENT '是否有效',
    created_at DATETIME COMMENT '创建时间',
    updated_at DATETIME COMMENT '更新时间',
    PRIMARY KEY (id),
    FOREIGN KEY (tenant_id) REFERENCES tenants (id),
    FOREIGN KEY (project_id) REFERENCES rd_tax_projects (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='研发支出辅助账明细（六大类）';

CREATE INDEX idx_rd_tax_expense_project ON rd_tax_expense_entries (tenant_id, project_id);
CREATE INDEX idx_rd_tax_expense_year ON rd_tax_expense_entries (tenant_id, fiscal_year);
CREATE INDEX idx_rd_tax_expense_category ON rd_tax_expense_entries (tenant_id, category);

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'rd_tax_ledger:read','查看研发税务辅助账','RD_TAX_LEDGER','VIEW','API',1,1,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='rd_tax_ledger:read');
INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'rd_tax_ledger:write','编辑研发税务辅助账','RD_TAX_LEDGER','EDIT','API',1,1,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='rd_tax_ledger:write');
INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'rd_tax_ledger:export','导出研发税务辅助账','RD_TAX_LEDGER','EXPORT','API',1,1,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='rd_tax_ledger:export');
INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'rd_tax_ledger:approve','审批研发立项','RD_TAX_LEDGER','APPROVE','API',1,1,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='rd_tax_ledger:approve');
INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE r.role_code IN ('admin','gm') AND p.perm_code LIKE 'rd_tax_ledger:%'
AND NOT EXISTS(SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id);
