-- 项目毛利动态预警与成本红线：阈值配置与处置记录（MySQL）

CREATE TABLE IF NOT EXISTS margin_cost_redline_thresholds (
    id INT AUTO_INCREMENT PRIMARY KEY COMMENT '主键ID',
    tenant_id INT NOT NULL COMMENT '租户ID',
    project_id INT NULL COMMENT '项目ID（空=租户默认）',
    budget_burn_yellow_pct DECIMAL(5, 2) NOT NULL DEFAULT 85 COMMENT '预算消耗率黄灯阈值(%)',
    progress_lag_pct DECIMAL(5, 2) NOT NULL DEFAULT 10 COMMENT '进度落后判定百分点',
    forecast_margin_yellow_pct DECIMAL(5, 2) NOT NULL DEFAULT 20 COMMENT '预计毛利率黄灯(%)',
    forecast_margin_red_pct DECIMAL(5, 2) NOT NULL DEFAULT 10 COMMENT '预计毛利率红灯(%)',
    loss_margin_red_pct DECIMAL(5, 2) NOT NULL DEFAULT 0 COMMENT '亏本红灯毛利率(%)',
    is_active TINYINT(1) NOT NULL DEFAULT 1 COMMENT '是否启用',
    remark TEXT NULL COMMENT '备注',
    updated_by INT NULL COMMENT '更新人',
    created_at DATETIME NULL,
    updated_at DATETIME NULL,
    UNIQUE KEY uq_margin_redline_threshold_tenant_project (tenant_id, project_id),
    KEY idx_margin_redline_threshold_tenant (tenant_id)
) COMMENT='毛利成本红线阈值配置';

CREATE TABLE IF NOT EXISTS margin_cost_redline_dispositions (
    id INT AUTO_INCREMENT PRIMARY KEY COMMENT '主键ID',
    tenant_id INT NOT NULL COMMENT '租户ID',
    project_id INT NOT NULL COMMENT '项目ID',
    risk_level VARCHAR(20) NOT NULL COMMENT '风险等级',
    status VARCHAR(20) NOT NULL DEFAULT 'OPEN' COMMENT '处置状态',
    root_causes TEXT NULL COMMENT '风险原因',
    suggested_actions TEXT NULL COMMENT '建议动作',
    management_note TEXT NULL COMMENT '管理层批示',
    handled_by INT NULL COMMENT '处置人',
    handled_at DATETIME NULL COMMENT '处置时间',
    created_at DATETIME NULL,
    updated_at DATETIME NULL,
    KEY idx_margin_redline_disp_tenant (tenant_id),
    KEY idx_margin_redline_disp_project (project_id),
    KEY idx_margin_redline_disp_status (status)
) COMMENT='毛利成本红线处置记录';
