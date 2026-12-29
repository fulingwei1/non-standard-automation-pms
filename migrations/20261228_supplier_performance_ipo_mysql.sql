-- 供应商交期质量绩效与 IPO 集中度核查（MySQL）

CREATE TABLE IF NOT EXISTS supplier_perf_profiles (
    id INT AUTO_INCREMENT PRIMARY KEY COMMENT '主键ID',
    tenant_id INT NOT NULL COMMENT '租户ID',
    vendor_id INT NOT NULL COMMENT '供应商ID',
    admission_status VARCHAR(20) NOT NULL DEFAULT 'PENDING' COMMENT '准入状态',
    cooperation_status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE' COMMENT '合作状态',
    is_related_party TINYINT(1) NOT NULL DEFAULT 0 COMMENT '是否关联方',
    related_party_type VARCHAR(40) NULL COMMENT '关联方类型',
    related_party_note TEXT NULL COMMENT '关联方核查备注',
    business_license_expiry DATE NULL COMMENT '营业执照有效期',
    iso_cert_expiry DATE NULL COMMENT 'ISO认证到期日',
    industry_cert_expiry DATE NULL COMMENT '行业认证到期日',
    qualification_remark TEXT NULL COMMENT '资质备注',
    last_annual_review_date DATE NULL COMMENT '最近年审日期',
    next_annual_review_date DATE NULL COMMENT '下次年审日期',
    approved_by INT NULL COMMENT '准入审批人',
    approved_at DATETIME NULL COMMENT '准入审批时间',
    created_by INT NULL COMMENT '创建人',
    remark TEXT NULL COMMENT '备注',
    created_at DATETIME NULL,
    updated_at DATETIME NULL,
    UNIQUE KEY uq_supplier_perf_profile (tenant_id, vendor_id),
    KEY idx_supplier_perf_profile_tenant (tenant_id),
    KEY idx_supplier_perf_profile_vendor (vendor_id),
    KEY idx_supplier_perf_profile_related (is_related_party),
    KEY idx_supplier_perf_profile_coop (cooperation_status)
) COMMENT='供应商绩效准入资质档案';

CREATE TABLE IF NOT EXISTS supplier_perf_weight_configs (
    id INT AUTO_INCREMENT PRIMARY KEY COMMENT '主键ID',
    tenant_id INT NOT NULL COMMENT '租户ID',
    otd_weight DECIMAL(5, 2) NOT NULL DEFAULT 30 COMMENT 'OTD权重',
    iqc_weight DECIMAL(5, 2) NOT NULL DEFAULT 30 COMMENT 'IQC权重',
    price_weight DECIMAL(5, 2) NOT NULL DEFAULT 20 COMMENT '价格权重',
    response_weight DECIMAL(5, 2) NOT NULL DEFAULT 20 COMMENT '响应权重',
    grade_a_min DECIMAL(5, 2) NOT NULL DEFAULT 85 COMMENT 'A级下限',
    grade_b_min DECIMAL(5, 2) NOT NULL DEFAULT 70 COMMENT 'B级下限',
    grade_c_min DECIMAL(5, 2) NOT NULL DEFAULT 55 COMMENT 'C级下限',
    single_vendor_redline_pct DECIMAL(5, 2) NOT NULL DEFAULT 30 COMMENT '单家集中度红线%',
    top5_redline_pct DECIMAL(5, 2) NOT NULL DEFAULT 70 COMMENT '前五集中度红线%',
    cert_warn_days INT NOT NULL DEFAULT 30 COMMENT '资质预警天数',
    price_anomaly_ratio DECIMAL(5, 2) NOT NULL DEFAULT 1.30 COMMENT '单价异常波动倍率',
    updated_by INT NULL COMMENT '更新人',
    remark TEXT NULL COMMENT '备注',
    created_at DATETIME NULL,
    updated_at DATETIME NULL,
    UNIQUE KEY uq_supplier_perf_weight_tenant (tenant_id),
    KEY idx_supplier_perf_weight_tenant (tenant_id)
) COMMENT='供应商绩效权重与IPO红线配置';

CREATE TABLE IF NOT EXISTS supplier_perf_period_scores (
    id INT AUTO_INCREMENT PRIMARY KEY COMMENT '主键ID',
    tenant_id INT NOT NULL COMMENT '租户ID',
    vendor_id INT NOT NULL COMMENT '供应商ID',
    period_type VARCHAR(10) NOT NULL DEFAULT 'MONTH' COMMENT '期间类型',
    period_key VARCHAR(20) NOT NULL COMMENT '期间键',
    period_start DATE NOT NULL COMMENT '期间开始',
    period_end DATE NOT NULL COMMENT '期间结束',
    total_orders INT NOT NULL DEFAULT 0 COMMENT '订单数',
    on_time_orders INT NOT NULL DEFAULT 0 COMMENT '准时订单数',
    late_orders INT NOT NULL DEFAULT 0 COMMENT '延误订单数',
    otd_rate DECIMAL(7, 4) NOT NULL DEFAULT 0 COMMENT '准时交货率',
    avg_delay_days DECIMAL(8, 2) NOT NULL DEFAULT 0 COMMENT '平均延误天',
    qualified_qty DECIMAL(14, 4) NOT NULL DEFAULT 0 COMMENT '合格数量',
    rejected_qty DECIMAL(14, 4) NOT NULL DEFAULT 0 COMMENT '不合格数量',
    iqc_pass_rate DECIMAL(7, 4) NOT NULL DEFAULT 0 COMMENT '来料合格率',
    claim_count INT NOT NULL DEFAULT 0 COMMENT '质量索赔次数',
    rework_count INT NOT NULL DEFAULT 0 COMMENT '返工次数',
    price_score DECIMAL(7, 2) NOT NULL DEFAULT 0 COMMENT '价格得分',
    response_score DECIMAL(7, 2) NOT NULL DEFAULT 0 COMMENT '响应得分',
    overall_score DECIMAL(7, 2) NOT NULL DEFAULT 0 COMMENT '综合得分',
    grade VARCHAR(1) NOT NULL DEFAULT 'D' COMMENT '等级',
    rank_no INT NULL COMMENT '排名',
    status VARCHAR(20) NOT NULL DEFAULT 'CALCULATED' COMMENT '状态',
    calculated_at DATETIME NULL COMMENT '计算时间',
    calculated_by INT NULL COMMENT '计算人',
    created_at DATETIME NULL,
    updated_at DATETIME NULL,
    UNIQUE KEY uq_supplier_perf_period_score (tenant_id, vendor_id, period_type, period_key),
    KEY idx_supplier_perf_score_tenant (tenant_id),
    KEY idx_supplier_perf_score_period (period_type, period_key),
    KEY idx_supplier_perf_score_grade (grade)
) COMMENT='供应商期间绩效评分快照';

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'supplier_performance:read','供应商绩效与IPO核查查看','supplier_performance','READ',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='supplier_performance:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'supplier_performance:write','供应商绩效与IPO核查维护','supplier_performance','WRITE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='supplier_performance:write');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'supplier_performance:evaluate','供应商绩效评分计算','supplier_performance','EVALUATE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='supplier_performance:evaluate');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'supplier_performance:export','供应商IPO尽调导出','supplier_performance','EXPORT',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='supplier_performance:export');
