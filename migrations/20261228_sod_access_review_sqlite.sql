-- SOD 权限复核与 users 令牌吊销/强制改密字段（SQLite）
-- SQLite 不支持 ADD COLUMN IF NOT EXISTS；重复执行时若列已存在会报 duplicate column，可忽略。

ALTER TABLE users ADD COLUMN token_revoked_at DATETIME NULL;
ALTER TABLE users ADD COLUMN must_change_password BOOLEAN DEFAULT 0;

CREATE TABLE IF NOT EXISTS sod_conflict_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER,
    rule_code VARCHAR(64) NOT NULL,
    rule_name VARCHAR(200) NOT NULL,
    left_perm_codes TEXT NOT NULL,
    right_perm_codes TEXT NOT NULL,
    left_role_codes TEXT,
    right_role_codes TEXT,
    description TEXT,
    is_system BOOLEAN DEFAULT 0 NOT NULL,
    is_active BOOLEAN DEFAULT 1 NOT NULL,
    severity VARCHAR(20) DEFAULT 'HIGH' NOT NULL,
    created_at DATETIME,
    updated_at DATETIME,
    UNIQUE (tenant_id, rule_code)
);

CREATE TABLE IF NOT EXISTS sod_exemption_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER,
    user_id INTEGER NOT NULL,
    rule_id INTEGER NOT NULL,
    reason TEXT NOT NULL,
    approved_by INTEGER NOT NULL,
    expires_at DATETIME,
    created_at DATETIME NOT NULL
);

CREATE TABLE IF NOT EXISTS sod_access_review_campaigns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER,
    period_type VARCHAR(20) NOT NULL,
    period_label VARCHAR(32) NOT NULL,
    status VARCHAR(20) DEFAULT 'draft' NOT NULL,
    started_at DATETIME,
    due_at DATETIME,
    completed_at DATETIME,
    created_by INTEGER,
    created_at DATETIME,
    updated_at DATETIME
);

CREATE TABLE IF NOT EXISTS sod_access_review_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    role_ids TEXT,
    permission_codes TEXT,
    sod_conflicts TEXT,
    status VARCHAR(20) DEFAULT 'pending' NOT NULL,
    reviewed_by INTEGER,
    reviewed_at DATETIME,
    remark TEXT,
    created_at DATETIME,
    updated_at DATETIME
);

CREATE TABLE IF NOT EXISTS sod_handover_audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER,
    from_user_id INTEGER NOT NULL,
    to_user_id INTEGER NOT NULL,
    employee_id INTEGER,
    items_summary TEXT,
    created_by INTEGER,
    created_at DATETIME NOT NULL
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
