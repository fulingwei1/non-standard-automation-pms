-- 北交所 IPO 内控：关联方及关联交易管控 + 母子公司资金往来红线（ZG-123~129、ZG-157）

CREATE TABLE IF NOT EXISTS related_parties (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NOT NULL,
    party_name VARCHAR(200) NOT NULL COMMENT '关联方名称',
    unified_social_credit_code VARCHAR(32) NULL COMMENT '统一社会信用代码',
    relation_type VARCHAR(50) NOT NULL COMMENT '关联关系类型',
    recognition_date DATE NOT NULL COMMENT '认定日期',
    status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE' COMMENT '生效/失效状态',
    penetration_note TEXT NULL COMMENT '穿透持股或任职说明',
    mapped_customer_id INT NULL COMMENT '关联客户ID映射',
    mapped_supplier_id INT NULL COMMENT '关联供应商ID映射',
    is_controlling_shareholder TINYINT(1) DEFAULT 0 COMMENT '是否控股股东/实控人及其关联方',
    remark TEXT NULL,
    created_at DATETIME NULL,
    updated_at DATETIME NULL,
    CONSTRAINT uq_related_party_uscc UNIQUE (tenant_id, unified_social_credit_code),
    CONSTRAINT fk_rp_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
    INDEX ix_related_parties_tenant_status (tenant_id, status),
    INDEX ix_related_parties_tenant_name (tenant_id, party_name)
) COMMENT='关联方名录主数据';

CREATE TABLE IF NOT EXISTS related_party_reviews (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NOT NULL,
    related_party_id INT NOT NULL,
    review_year INT NOT NULL,
    review_period VARCHAR(20) NOT NULL,
    reviewer_id INT NULL,
    review_date DATE NOT NULL,
    review_result VARCHAR(30) NOT NULL,
    findings TEXT NULL,
    created_at DATETIME NULL,
    updated_at DATETIME NULL,
    CONSTRAINT fk_rpr_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
    CONSTRAINT fk_rpr_party FOREIGN KEY (related_party_id) REFERENCES related_parties (id),
    CONSTRAINT fk_rpr_reviewer FOREIGN KEY (reviewer_id) REFERENCES users (id),
    INDEX ix_rp_reviews_tenant_period (tenant_id, review_year, review_period)
) COMMENT='关联方清单复核记录';

CREATE TABLE IF NOT EXISTS related_party_audit_logs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NOT NULL,
    related_party_id INT NULL,
    actor_id INT NULL,
    action VARCHAR(40) NOT NULL,
    before_snapshot TEXT NULL,
    after_snapshot TEXT NULL,
    note VARCHAR(500) NULL,
    created_at DATETIME NULL,
    updated_at DATETIME NULL,
    CONSTRAINT fk_rpa_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
    CONSTRAINT fk_rpa_party FOREIGN KEY (related_party_id) REFERENCES related_parties (id),
    CONSTRAINT fk_rpa_actor FOREIGN KEY (actor_id) REFERENCES users (id),
    INDEX ix_rp_audit_tenant_party (tenant_id, related_party_id)
) COMMENT='关联方变更审计日志';

CREATE TABLE IF NOT EXISTS related_party_transactions (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NOT NULL,
    related_party_id INT NOT NULL,
    transaction_type VARCHAR(50) NOT NULL,
    contract_no VARCHAR(100) NULL,
    amount_tax_incl DECIMAL(14, 2) NOT NULL,
    amount_tax_excl DECIMAL(14, 2) NOT NULL,
    pricing_basis VARCHAR(50) NOT NULL,
    comparable_avg_price DECIMAL(14, 2) NULL,
    price_variance_pct DECIMAL(8, 4) NULL,
    transaction_date DATE NOT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'DRAFT',
    approval_level VARCHAR(30) NOT NULL DEFAULT 'NONE',
    requires_graded_approval TINYINT(1) DEFAULT 0,
    recused_approvers TEXT NULL,
    approval_passed TINYINT(1) DEFAULT 0,
    settled TINYINT(1) DEFAULT 0,
    remark TEXT NULL,
    created_at DATETIME NULL,
    updated_at DATETIME NULL,
    CONSTRAINT fk_rpt_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
    CONSTRAINT fk_rpt_party FOREIGN KEY (related_party_id) REFERENCES related_parties (id),
    INDEX ix_rpt_tenant_status (tenant_id, status),
    INDEX ix_rpt_tenant_type (tenant_id, transaction_type),
    INDEX ix_rpt_tenant_party (tenant_id, related_party_id)
) COMMENT='关联交易台账';

CREATE TABLE IF NOT EXISTS intercompany_fund_ledgers (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NOT NULL,
    from_entity VARCHAR(100) NOT NULL,
    to_entity VARCHAR(100) NOT NULL,
    business_nature VARCHAR(50) NOT NULL,
    amount DECIMAL(14, 2) NOT NULL,
    settled_amount DECIMAL(14, 2) NOT NULL DEFAULT 0,
    balance DECIMAL(14, 2) NOT NULL,
    start_date DATE NOT NULL,
    end_date DATE NULL,
    interest_rate_note VARCHAR(200) NULL,
    contract_attachment VARCHAR(500) NULL,
    related_party_id INT NULL,
    is_non_operating TINYINT(1) DEFAULT 0,
    status VARCHAR(30) NOT NULL DEFAULT 'OPEN',
    remark TEXT NULL,
    created_at DATETIME NULL,
    updated_at DATETIME NULL,
    CONSTRAINT fk_icf_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
    CONSTRAINT fk_icf_party FOREIGN KEY (related_party_id) REFERENCES related_parties (id),
    INDEX ix_icf_tenant_status (tenant_id, status),
    INDEX ix_icf_tenant_entities (tenant_id, from_entity, to_entity)
) COMMENT='母子公司资金往来台账';

CREATE TABLE IF NOT EXISTS fund_occupation_alerts (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NOT NULL,
    ledger_id INT NULL,
    related_party_id INT NULL,
    alert_level VARCHAR(20) NOT NULL DEFAULT 'CRITICAL',
    alert_type VARCHAR(50) NOT NULL,
    message TEXT NOT NULL,
    blocked TINYINT(1) DEFAULT 1,
    acknowledged TINYINT(1) DEFAULT 0,
    actor_id INT NULL,
    created_at DATETIME NULL,
    updated_at DATETIME NULL,
    CONSTRAINT fk_foa_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
    CONSTRAINT fk_foa_ledger FOREIGN KEY (ledger_id) REFERENCES intercompany_fund_ledgers (id),
    CONSTRAINT fk_foa_party FOREIGN KEY (related_party_id) REFERENCES related_parties (id),
    CONSTRAINT fk_foa_actor FOREIGN KEY (actor_id) REFERENCES users (id),
    INDEX ix_foa_tenant_level (tenant_id, alert_level),
    INDEX ix_foa_tenant_ledger (tenant_id, ledger_id)
) COMMENT='资金占用红线告警';

CREATE TABLE IF NOT EXISTS related_party_control_configs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NOT NULL,
    price_variance_threshold_pct DECIMAL(8, 4) NOT NULL DEFAULT 10,
    material_amount_threshold DECIMAL(14, 2) NOT NULL DEFAULT 1000000,
    board_amount_threshold DECIMAL(14, 2) NOT NULL DEFAULT 5000000,
    shareholders_amount_threshold DECIMAL(14, 2) NOT NULL DEFAULT 30000000,
    created_at DATETIME NULL,
    updated_at DATETIME NULL,
    CONSTRAINT uq_rp_control_config_tenant UNIQUE (tenant_id),
    CONSTRAINT fk_rpcc_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id)
) COMMENT='关联交易管控阈值配置';
