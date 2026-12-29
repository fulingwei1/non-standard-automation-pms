-- 北交所 IPO 研发成本硬隔离（ZG-088/145/146/160/161）MySQL

CREATE TABLE IF NOT EXISTS rd_contract_boundary_rules (
    id INT AUTO_INCREMENT PRIMARY KEY COMMENT '主键ID',
    tenant_id INT NOT NULL COMMENT '租户ID',
    rule_code VARCHAR(40) NOT NULL COMMENT '规则编码',
    rule_name VARCHAR(100) NOT NULL COMMENT '规则名称',
    project_type VARCHAR(30) NOT NULL COMMENT 'PLATFORM_RD|CUSTOMER_CUSTOMIZED',
    rd_expense_accounts VARCHAR(64) NOT NULL DEFAULT '6604/5301' COMMENT '研发费用科目',
    contract_cost_accounts VARCHAR(64) NOT NULL DEFAULT '1471/5001' COMMENT '合同履约/生产成本科目',
    description TEXT NULL COMMENT '规则说明',
    is_active TINYINT(1) NOT NULL DEFAULT 1 COMMENT '是否启用',
    created_by INT NULL COMMENT '创建人',
    created_at DATETIME NOT NULL COMMENT '创建时间',
    updated_at DATETIME NOT NULL COMMENT '更新时间',
    UNIQUE KEY uq_rd_boundary_rule_code (tenant_id, rule_code),
    KEY idx_rd_boundary_rule_tenant (tenant_id)
) COMMENT='研发与合同履约成本边界规则';

CREATE TABLE IF NOT EXISTS rd_project_classifications (
    id INT AUTO_INCREMENT PRIMARY KEY COMMENT '主键ID',
    tenant_id INT NOT NULL COMMENT '租户ID',
    rd_project_id INT NULL COMMENT '关联研发项目ID',
    project_code VARCHAR(40) NOT NULL COMMENT '项目编码',
    project_name VARCHAR(200) NOT NULL COMMENT '项目名称',
    classification VARCHAR(30) NOT NULL COMMENT 'PLATFORM_RD|CUSTOMER_CUSTOMIZED',
    order_signed_at DATETIME NULL COMMENT '取得客户订单时点',
    contract_cutoff_date DATE NULL COMMENT '合同切分日期',
    linked_sales_order_no VARCHAR(64) NULL COMMENT '销售订单号',
    linked_contract_no VARCHAR(64) NULL COMMENT '销售合同号',
    boundary_rule_id INT NULL COMMENT '边界规则ID',
    status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE' COMMENT 'ACTIVE|CUTOFF_APPLIED',
    notes TEXT NULL COMMENT '备注',
    created_by INT NULL COMMENT '创建人',
    created_at DATETIME NOT NULL COMMENT '创建时间',
    updated_at DATETIME NOT NULL COMMENT '更新时间',
    UNIQUE KEY uq_rd_project_classification_code (tenant_id, project_code),
    KEY idx_rd_proj_class_tenant (tenant_id)
) COMMENT='研发项目分类与订单切分时点';

CREATE TABLE IF NOT EXISTS rd_boundary_intercept_logs (
    id INT AUTO_INCREMENT PRIMARY KEY COMMENT '主键ID',
    tenant_id INT NOT NULL COMMENT '租户ID',
    classification_id INT NOT NULL COMMENT '项目分类ID',
    attempt_type VARCHAR(30) NOT NULL COMMENT 'TIMESHEET|MATERIAL|OUTSOURCING|EXPENSE',
    attempt_at DATETIME NOT NULL COMMENT '尝试归集时间',
    amount DECIMAL(14, 2) NOT NULL DEFAULT 0 COMMENT '金额',
    attempted_account VARCHAR(32) NOT NULL COMMENT '尝试归集科目',
    forced_account VARCHAR(32) NOT NULL COMMENT '强制路由科目',
    source_ref VARCHAR(100) NULL COMMENT '来源单据号',
    description TEXT NULL COMMENT '描述',
    actor_user_id INT NULL COMMENT '操作人',
    is_immutable TINYINT(1) NOT NULL DEFAULT 1 COMMENT '不可篡改',
    payload_json TEXT NULL COMMENT '原始请求快照JSON',
    created_at DATETIME NOT NULL COMMENT '创建时间',
    updated_at DATETIME NOT NULL COMMENT '更新时间',
    KEY idx_rd_intercept_tenant (tenant_id),
    KEY idx_rd_intercept_class (classification_id)
) COMMENT='研发费用越界归集硬拦截日志';

CREATE TABLE IF NOT EXISTS rd_tech_spinoff_approvals (
    id INT AUTO_INCREMENT PRIMARY KEY COMMENT '主键ID',
    tenant_id INT NOT NULL COMMENT '租户ID',
    classification_id INT NOT NULL COMMENT '项目分类ID',
    title VARCHAR(200) NOT NULL COMMENT '审批标题',
    technical_review_basis TEXT NOT NULL COMMENT '技术评审依据',
    finance_review_notes TEXT NULL COMMENT '财务复核意见',
    amount DECIMAL(14, 2) NOT NULL DEFAULT 0 COMMENT '剥离金额',
    status VARCHAR(20) NOT NULL DEFAULT 'DRAFT' COMMENT 'DRAFT|PENDING|APPROVED|REJECTED',
    submitted_by INT NULL COMMENT '提交人',
    approved_by INT NULL COMMENT '审批人',
    approved_at DATETIME NULL COMMENT '审批时间',
    created_at DATETIME NOT NULL COMMENT '创建时间',
    updated_at DATETIME NOT NULL COMMENT '更新时间',
    KEY idx_rd_spinoff_tenant (tenant_id)
) COMMENT='共性技术剥离专项审批';

CREATE TABLE IF NOT EXISTS rd_timesheet_keyword_rules (
    id INT AUTO_INCREMENT PRIMARY KEY COMMENT '主键ID',
    tenant_id INT NOT NULL COMMENT '租户ID',
    keyword VARCHAR(50) NOT NULL COMMENT '敏感词',
    category VARCHAR(40) NOT NULL DEFAULT 'NON_RD' COMMENT '词类',
    target_reclass VARCHAR(40) NOT NULL DEFAULT 'CONTRACT_FULFILLMENT' COMMENT '目标重分类',
    is_active TINYINT(1) NOT NULL DEFAULT 1 COMMENT '是否启用',
    is_builtin TINYINT(1) NOT NULL DEFAULT 0 COMMENT '是否内置',
    created_at DATETIME NOT NULL COMMENT '创建时间',
    updated_at DATETIME NOT NULL COMMENT '更新时间',
    UNIQUE KEY uq_rd_ts_keyword (tenant_id, keyword),
    KEY idx_rd_ts_keyword_tenant (tenant_id)
) COMMENT='研发工时敏感词规则库';

CREATE TABLE IF NOT EXISTS rd_timesheet_compliance_checks (
    id INT AUTO_INCREMENT PRIMARY KEY COMMENT '主键ID',
    tenant_id INT NOT NULL COMMENT '租户ID',
    timesheet_ref VARCHAR(64) NOT NULL COMMENT '工时来源引用',
    employee_name VARCHAR(100) NULL COMMENT '员工姓名',
    work_date DATE NULL COMMENT '工时日期',
    hours DECIMAL(10, 2) NOT NULL DEFAULT 0 COMMENT '工时数',
    description TEXT NULL COMMENT '工时描述',
    hit_keywords TEXT NULL COMMENT '命中关键词JSON',
    original_account VARCHAR(32) NOT NULL DEFAULT '6604' COMMENT '原科目',
    suggested_reclass VARCHAR(40) NULL COMMENT '建议重分类',
    status VARCHAR(20) NOT NULL DEFAULT 'HIT' COMMENT 'HIT|CLEANED|RECLASSIFIED|IGNORED',
    v1_snapshot TEXT NULL COMMENT '清洗前快照JSON',
    v2_snapshot TEXT NULL COMMENT '清洗后快照JSON',
    cleaned_at DATETIME NULL COMMENT '清洗时间',
    cleaned_by INT NULL COMMENT '清洗人',
    created_at DATETIME NOT NULL COMMENT '创建时间',
    updated_at DATETIME NOT NULL COMMENT '更新时间',
    KEY idx_rd_ts_check_tenant (tenant_id)
) COMMENT='研发工时合规检查与清洗';

CREATE TABLE IF NOT EXISTS rd_expense_reclassifications (
    id INT AUTO_INCREMENT PRIMARY KEY COMMENT '主键ID',
    tenant_id INT NOT NULL COMMENT '租户ID',
    expense_ref VARCHAR(64) NOT NULL COMMENT '报销单号',
    employee_name VARCHAR(100) NULL COMMENT '员工姓名',
    expense_date DATE NULL COMMENT '费用日期',
    amount DECIMAL(14, 2) NOT NULL DEFAULT 0 COMMENT '金额',
    expense_type VARCHAR(30) NOT NULL DEFAULT 'TRAVEL' COMMENT 'TRAVEL|REIMBURSEMENT',
    original_account VARCHAR(32) NOT NULL COMMENT '原记账科目',
    expense_nature VARCHAR(40) NOT NULL COMMENT '费用性质',
    suggested_debit_account VARCHAR(32) NULL COMMENT '建议借方科目',
    suggested_credit_account VARCHAR(32) NULL COMMENT '建议贷方科目',
    journal_suggestion TEXT NULL COMMENT '会计分录建议',
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING' COMMENT 'PENDING|RECLASSIFIED|DISMISSED',
    before_rd_amount DECIMAL(14, 2) NULL COMMENT '调整前研发费用',
    after_rd_amount DECIMAL(14, 2) NULL COMMENT '调整后研发费用',
    notes TEXT NULL COMMENT '备注',
    created_by INT NULL COMMENT '创建人',
    processed_by INT NULL COMMENT '处理人',
    processed_at DATETIME NULL COMMENT '处理时间',
    created_at DATETIME NOT NULL COMMENT '创建时间',
    updated_at DATETIME NOT NULL COMMENT '更新时间',
    KEY idx_rd_exp_reclass_tenant (tenant_id)
) COMMENT='研发差旅报销重分类调整';
