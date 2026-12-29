-- 采购三方比价门禁与历史价格公允性预警（MySQL）
-- 2026-12-28

CREATE TABLE IF NOT EXISTS ppf_configs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NULL COMMENT '租户ID',
    comparison_threshold_amount DECIMAL(14,2) NOT NULL DEFAULT 10000 COMMENT '强制三方比价金额门槛',
    min_quote_count INT NOT NULL DEFAULT 3 COMMENT '最低有效报价家数',
    deviation_ratio_threshold DECIMAL(8,4) NOT NULL DEFAULT 0.10 COMMENT '相对历史均价偏离红线比例',
    require_premium_on_non_lowest TINYINT(1) NOT NULL DEFAULT 1 COMMENT '非最低价中标是否强制溢价说明',
    is_active TINYINT(1) DEFAULT 1 COMMENT '是否启用',
    remark TEXT NULL COMMENT '备注',
    updated_by INT NULL COMMENT '更新人',
    created_at DATETIME NULL,
    updated_at DATETIME NULL,
    UNIQUE KEY uq_ppf_config_tenant (tenant_id),
    KEY idx_ppf_config_tenant (tenant_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='采购比价公允性配置';

CREATE TABLE IF NOT EXISTS ppf_rfqs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NULL COMMENT '租户ID',
    rfq_no VARCHAR(50) NOT NULL COMMENT '询比价单号',
    project_id INT NULL COMMENT '项目ID',
    material_id INT NULL COMMENT '物料ID',
    material_code VARCHAR(50) NOT NULL COMMENT '物料编码',
    material_name VARCHAR(200) NOT NULL COMMENT '物料名称',
    specification VARCHAR(500) NULL COMMENT '规格型号',
    quantity DECIMAL(12,4) NOT NULL DEFAULT 1 COMMENT '采购数量',
    estimated_amount DECIMAL(14,2) NOT NULL DEFAULT 0 COMMENT '预估采购金额',
    status VARCHAR(30) NOT NULL DEFAULT 'DRAFT' COMMENT '状态',
    is_single_source TINYINT(1) NOT NULL DEFAULT 0 COMMENT '是否单一来源',
    single_source_reason TEXT NULL COMMENT '单一来源理由',
    single_source_approval_status VARCHAR(20) NOT NULL DEFAULT 'NONE' COMMENT '单一来源审批状态',
    awarded_quote_id INT NULL COMMENT '定标报价ID',
    premium_reason TEXT NULL COMMENT '溢价说明',
    premium_approval_status VARCHAR(20) NOT NULL DEFAULT 'NONE' COMMENT '溢价审批状态',
    award_unit_price DECIMAL(14,4) NULL COMMENT '定标未税单价',
    award_amount DECIMAL(14,2) NULL COMMENT '定标金额',
    deviation_ratio DECIMAL(8,4) NULL COMMENT '偏离比例',
    is_lowest_award TINYINT(1) NULL COMMENT '是否最低价中标',
    remark TEXT NULL,
    created_by INT NULL,
    awarded_by INT NULL,
    awarded_at DATETIME NULL,
    created_at DATETIME NULL,
    updated_at DATETIME NULL,
    UNIQUE KEY uq_ppf_rfq_tenant_no (tenant_id, rfq_no),
    KEY idx_ppf_rfq_tenant_status (tenant_id, status),
    KEY idx_ppf_rfq_material (material_code),
    KEY idx_ppf_rfq_project (project_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='采购询比价单';

CREATE TABLE IF NOT EXISTS ppf_quotes (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NULL COMMENT '租户ID',
    rfq_id INT NOT NULL COMMENT '询比价单ID',
    supplier_id INT NULL COMMENT '供应商ID',
    supplier_name VARCHAR(200) NOT NULL COMMENT '供应商名称',
    unit_price_untaxed DECIMAL(14,4) NOT NULL DEFAULT 0 COMMENT '未税单价',
    unit_price_taxed DECIMAL(14,4) NOT NULL DEFAULT 0 COMMENT '含税单价',
    tax_rate DECIMAL(5,2) NOT NULL DEFAULT 13 COMMENT '税率',
    delivery_days INT NULL COMMENT '交期天',
    payment_terms VARCHAR(200) NULL COMMENT '付款条件',
    brand_model VARCHAR(200) NULL COMMENT '品牌型号',
    is_valid TINYINT(1) NOT NULL DEFAULT 1 COMMENT '是否有效报价',
    quoted_at DATE NULL COMMENT '报价日期',
    remark TEXT NULL,
    created_at DATETIME NULL,
    updated_at DATETIME NULL,
    KEY idx_ppf_quote_rfq (rfq_id),
    KEY idx_ppf_quote_tenant (tenant_id),
    KEY idx_ppf_quote_supplier (supplier_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='询比价供应商报价';

CREATE TABLE IF NOT EXISTS ppf_history_prices (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NULL COMMENT '租户ID',
    material_id INT NULL COMMENT '物料ID',
    material_code VARCHAR(50) NOT NULL COMMENT '物料编码',
    specification VARCHAR(500) NOT NULL DEFAULT '' COMMENT '规格型号',
    material_name VARCHAR(200) NULL COMMENT '物料名称',
    min_unit_price DECIMAL(14,4) NOT NULL DEFAULT 0 COMMENT '历史最低价',
    weighted_avg_price DECIMAL(14,4) NOT NULL DEFAULT 0 COMMENT '加权均价',
    latest_unit_price DECIMAL(14,4) NOT NULL DEFAULT 0 COMMENT '最近成交价',
    deal_count INT NOT NULL DEFAULT 0 COMMENT '成交笔数',
    total_quantity DECIMAL(14,4) NOT NULL DEFAULT 0 COMMENT '累计数量',
    last_deal_date DATE NULL COMMENT '最近成交日',
    source VARCHAR(30) DEFAULT 'PO_AND_AWARD' COMMENT '汇总来源',
    created_at DATETIME NULL,
    updated_at DATETIME NULL,
    UNIQUE KEY uq_ppf_history_material_spec (tenant_id, material_code, specification),
    KEY idx_ppf_hist_tenant_code (tenant_id, material_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='采购历史成交价格库';

CREATE TABLE IF NOT EXISTS ppf_approvals (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NULL COMMENT '租户ID',
    rfq_id INT NOT NULL COMMENT '询比价单ID',
    approval_type VARCHAR(30) NOT NULL COMMENT 'SINGLE_SOURCE/PREMIUM_DEVIATION',
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING' COMMENT '审批状态',
    reason TEXT NOT NULL COMMENT '申请理由',
    requested_by INT NULL COMMENT '申请人',
    decided_by INT NULL COMMENT '审批人',
    decided_at DATETIME NULL COMMENT '审批时间',
    decision_note TEXT NULL COMMENT '审批意见',
    snapshot_json TEXT NULL COMMENT '提交快照',
    created_at DATETIME NULL,
    updated_at DATETIME NULL,
    KEY idx_ppf_approval_tenant_status (tenant_id, status),
    KEY idx_ppf_approval_rfq (rfq_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='采购比价特批审批';

CREATE TABLE IF NOT EXISTS ppf_audit_logs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NULL COMMENT '租户ID',
    rfq_id INT NULL COMMENT '询比价单ID',
    action VARCHAR(50) NOT NULL COMMENT '动作编码',
    actor_id INT NULL COMMENT '操作人',
    detail TEXT NULL COMMENT '详情',
    created_at DATETIME NOT NULL COMMENT '创建时间',
    KEY idx_ppf_audit_tenant_rfq (tenant_id, rfq_id),
    KEY idx_ppf_audit_action (action)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='采购比价公允性不可变审计日志';
