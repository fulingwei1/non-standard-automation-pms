-- 供应商交期质量绩效与 IPO 集中度核查（PostgreSQL）

CREATE TABLE IF NOT EXISTS supplier_perf_profiles (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL,
    vendor_id INTEGER NOT NULL,
    admission_status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    cooperation_status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
    is_related_party BOOLEAN NOT NULL DEFAULT FALSE,
    related_party_type VARCHAR(40),
    related_party_note TEXT,
    business_license_expiry DATE,
    iso_cert_expiry DATE,
    industry_cert_expiry DATE,
    qualification_remark TEXT,
    last_annual_review_date DATE,
    next_annual_review_date DATE,
    approved_by INTEGER,
    approved_at TIMESTAMP WITHOUT TIME ZONE,
    created_by INTEGER,
    remark TEXT,
    created_at TIMESTAMP WITHOUT TIME ZONE,
    updated_at TIMESTAMP WITHOUT TIME ZONE,
    CONSTRAINT uq_supplier_perf_profile UNIQUE (tenant_id, vendor_id)
);

CREATE INDEX IF NOT EXISTS idx_supplier_perf_profile_tenant
    ON supplier_perf_profiles (tenant_id);
CREATE INDEX IF NOT EXISTS idx_supplier_perf_profile_vendor
    ON supplier_perf_profiles (vendor_id);
CREATE INDEX IF NOT EXISTS idx_supplier_perf_profile_related
    ON supplier_perf_profiles (is_related_party);
CREATE INDEX IF NOT EXISTS idx_supplier_perf_profile_coop
    ON supplier_perf_profiles (cooperation_status);

CREATE TABLE IF NOT EXISTS supplier_perf_weight_configs (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL,
    otd_weight NUMERIC(5, 2) NOT NULL DEFAULT 30,
    iqc_weight NUMERIC(5, 2) NOT NULL DEFAULT 30,
    price_weight NUMERIC(5, 2) NOT NULL DEFAULT 20,
    response_weight NUMERIC(5, 2) NOT NULL DEFAULT 20,
    grade_a_min NUMERIC(5, 2) NOT NULL DEFAULT 85,
    grade_b_min NUMERIC(5, 2) NOT NULL DEFAULT 70,
    grade_c_min NUMERIC(5, 2) NOT NULL DEFAULT 55,
    single_vendor_redline_pct NUMERIC(5, 2) NOT NULL DEFAULT 30,
    top5_redline_pct NUMERIC(5, 2) NOT NULL DEFAULT 70,
    cert_warn_days INTEGER NOT NULL DEFAULT 30,
    price_anomaly_ratio NUMERIC(5, 2) NOT NULL DEFAULT 1.30,
    updated_by INTEGER,
    remark TEXT,
    created_at TIMESTAMP WITHOUT TIME ZONE,
    updated_at TIMESTAMP WITHOUT TIME ZONE,
    CONSTRAINT uq_supplier_perf_weight_tenant UNIQUE (tenant_id)
);

CREATE INDEX IF NOT EXISTS idx_supplier_perf_weight_tenant
    ON supplier_perf_weight_configs (tenant_id);

CREATE TABLE IF NOT EXISTS supplier_perf_period_scores (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL,
    vendor_id INTEGER NOT NULL,
    period_type VARCHAR(10) NOT NULL DEFAULT 'MONTH',
    period_key VARCHAR(20) NOT NULL,
    period_start DATE NOT NULL,
    period_end DATE NOT NULL,
    total_orders INTEGER NOT NULL DEFAULT 0,
    on_time_orders INTEGER NOT NULL DEFAULT 0,
    late_orders INTEGER NOT NULL DEFAULT 0,
    otd_rate NUMERIC(7, 4) NOT NULL DEFAULT 0,
    avg_delay_days NUMERIC(8, 2) NOT NULL DEFAULT 0,
    qualified_qty NUMERIC(14, 4) NOT NULL DEFAULT 0,
    rejected_qty NUMERIC(14, 4) NOT NULL DEFAULT 0,
    iqc_pass_rate NUMERIC(7, 4) NOT NULL DEFAULT 0,
    claim_count INTEGER NOT NULL DEFAULT 0,
    rework_count INTEGER NOT NULL DEFAULT 0,
    price_score NUMERIC(7, 2) NOT NULL DEFAULT 0,
    response_score NUMERIC(7, 2) NOT NULL DEFAULT 0,
    overall_score NUMERIC(7, 2) NOT NULL DEFAULT 0,
    grade VARCHAR(1) NOT NULL DEFAULT 'D',
    rank_no INTEGER,
    status VARCHAR(20) NOT NULL DEFAULT 'CALCULATED',
    calculated_at TIMESTAMP WITHOUT TIME ZONE,
    calculated_by INTEGER,
    created_at TIMESTAMP WITHOUT TIME ZONE,
    updated_at TIMESTAMP WITHOUT TIME ZONE,
    CONSTRAINT uq_supplier_perf_period_score UNIQUE (tenant_id, vendor_id, period_type, period_key)
);

CREATE INDEX IF NOT EXISTS idx_supplier_perf_score_tenant
    ON supplier_perf_period_scores (tenant_id);
CREATE INDEX IF NOT EXISTS idx_supplier_perf_score_period
    ON supplier_perf_period_scores (period_type, period_key);
CREATE INDEX IF NOT EXISTS idx_supplier_perf_score_grade
    ON supplier_perf_period_scores (grade);

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'supplier_performance:read','供应商绩效与IPO核查查看','supplier_performance','READ','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='supplier_performance:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'supplier_performance:write','供应商绩效与IPO核查维护','supplier_performance','WRITE','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='supplier_performance:write');

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'supplier_performance:evaluate','供应商绩效评分计算','supplier_performance','EVALUATE','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='supplier_performance:evaluate');

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'supplier_performance:export','供应商IPO尽调导出','supplier_performance','EXPORT','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='supplier_performance:export');
