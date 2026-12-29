-- SOD 权限复核与 users 令牌吊销/强制改密字段（PostgreSQL）

ALTER TABLE users ADD COLUMN IF NOT EXISTS token_revoked_at TIMESTAMP NULL;
ALTER TABLE users ADD COLUMN IF NOT EXISTS must_change_password BOOLEAN DEFAULT FALSE;

CREATE TABLE IF NOT EXISTS sod_conflict_rules (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NULL,
    rule_code VARCHAR(64) NOT NULL,
    rule_name VARCHAR(200) NOT NULL,
    left_perm_codes JSONB NOT NULL,
    right_perm_codes JSONB NOT NULL,
    left_role_codes JSONB NULL,
    right_role_codes JSONB NULL,
    description TEXT NULL,
    is_system BOOLEAN NOT NULL DEFAULT FALSE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    severity VARCHAR(20) NOT NULL DEFAULT 'HIGH',
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW(),
    CONSTRAINT uk_sod_rule_tenant_code UNIQUE (tenant_id, rule_code)
);

CREATE TABLE IF NOT EXISTS sod_exemption_records (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NULL,
    user_id INTEGER NOT NULL,
    rule_id INTEGER NOT NULL,
    reason TEXT NOT NULL,
    approved_by INTEGER NOT NULL,
    expires_at TIMESTAMP NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS sod_access_review_campaigns (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NULL,
    period_type VARCHAR(20) NOT NULL,
    period_label VARCHAR(32) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'draft',
    started_at TIMESTAMP NULL,
    due_at TIMESTAMP NULL,
    completed_at TIMESTAMP NULL,
    created_by INTEGER NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS sod_access_review_items (
    id SERIAL PRIMARY KEY,
    campaign_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    role_ids JSONB NULL,
    permission_codes JSONB NULL,
    sod_conflicts JSONB NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    reviewed_by INTEGER NULL,
    reviewed_at TIMESTAMP NULL,
    remark TEXT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS sod_handover_audit_logs (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NULL,
    from_user_id INTEGER NOT NULL,
    to_user_id INTEGER NOT NULL,
    employee_id INTEGER NULL,
    items_summary JSONB NULL,
    created_by INTEGER NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_sod_rule_tenant ON sod_conflict_rules (tenant_id);
CREATE INDEX IF NOT EXISTS idx_sod_rule_active ON sod_conflict_rules (is_active);
CREATE INDEX IF NOT EXISTS idx_sod_exemption_user ON sod_exemption_records (user_id);
CREATE INDEX IF NOT EXISTS idx_sod_exemption_rule ON sod_exemption_records (rule_id);
CREATE INDEX IF NOT EXISTS idx_sod_exemption_tenant ON sod_exemption_records (tenant_id);
CREATE INDEX IF NOT EXISTS idx_sod_campaign_tenant ON sod_access_review_campaigns (tenant_id);
CREATE INDEX IF NOT EXISTS idx_sod_campaign_status ON sod_access_review_campaigns (status);
CREATE INDEX IF NOT EXISTS idx_sod_item_campaign ON sod_access_review_items (campaign_id);
CREATE INDEX IF NOT EXISTS idx_sod_item_user ON sod_access_review_items (user_id);
CREATE INDEX IF NOT EXISTS idx_sod_item_status ON sod_access_review_items (status);
CREATE INDEX IF NOT EXISTS idx_sod_handover_tenant ON sod_handover_audit_logs (tenant_id);
CREATE INDEX IF NOT EXISTS idx_sod_handover_from ON sod_handover_audit_logs (from_user_id);
