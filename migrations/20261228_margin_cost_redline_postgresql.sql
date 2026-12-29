-- 项目毛利动态预警与成本红线：阈值配置与处置记录（PostgreSQL）

CREATE TABLE IF NOT EXISTS margin_cost_redline_thresholds (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL,
    project_id INTEGER,
    budget_burn_yellow_pct NUMERIC(5, 2) NOT NULL DEFAULT 85,
    progress_lag_pct NUMERIC(5, 2) NOT NULL DEFAULT 10,
    forecast_margin_yellow_pct NUMERIC(5, 2) NOT NULL DEFAULT 20,
    forecast_margin_red_pct NUMERIC(5, 2) NOT NULL DEFAULT 10,
    loss_margin_red_pct NUMERIC(5, 2) NOT NULL DEFAULT 0,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    remark TEXT,
    updated_by INTEGER,
    created_at TIMESTAMP,
    updated_at TIMESTAMP,
    CONSTRAINT uq_margin_redline_threshold_tenant_project UNIQUE (tenant_id, project_id)
);

CREATE INDEX IF NOT EXISTS idx_margin_redline_threshold_tenant
    ON margin_cost_redline_thresholds (tenant_id);

CREATE TABLE IF NOT EXISTS margin_cost_redline_dispositions (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL,
    project_id INTEGER NOT NULL,
    risk_level VARCHAR(20) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'OPEN',
    root_causes TEXT,
    suggested_actions TEXT,
    management_note TEXT,
    handled_by INTEGER,
    handled_at TIMESTAMP,
    created_at TIMESTAMP,
    updated_at TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_margin_redline_disp_tenant
    ON margin_cost_redline_dispositions (tenant_id);
CREATE INDEX IF NOT EXISTS idx_margin_redline_disp_project
    ON margin_cost_redline_dispositions (project_id);
CREATE INDEX IF NOT EXISTS idx_margin_redline_disp_status
    ON margin_cost_redline_dispositions (status);
