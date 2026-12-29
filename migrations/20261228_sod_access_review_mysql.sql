-- SOD 权限复核与 users 令牌吊销/强制改密字段（MySQL）

SET @dbname = DATABASE();

SET @preparedStatement = (
  SELECT IF(
    (
      SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS
      WHERE TABLE_SCHEMA = @dbname
        AND TABLE_NAME = 'users'
        AND COLUMN_NAME = 'token_revoked_at'
    ) > 0,
    'SELECT 1',
    'ALTER TABLE users ADD COLUMN token_revoked_at DATETIME NULL COMMENT ''令牌吊销时间'''
  )
);
SET @preparedStatement = IFNULL(@preparedStatement, 'SELECT 1');
PREPARE alterIfNotExists FROM @preparedStatement;
EXECUTE alterIfNotExists;
DEALLOCATE PREPARE alterIfNotExists;

SET @preparedStatement = (
  SELECT IF(
    (
      SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS
      WHERE TABLE_SCHEMA = @dbname
        AND TABLE_NAME = 'users'
        AND COLUMN_NAME = 'must_change_password'
    ) > 0,
    'SELECT 1',
    'ALTER TABLE users ADD COLUMN must_change_password TINYINT(1) NOT NULL DEFAULT 0 COMMENT ''是否必须修改密码'''
  )
);
SET @preparedStatement = IFNULL(@preparedStatement, 'SELECT 1');
PREPARE alterIfNotExists FROM @preparedStatement;
EXECUTE alterIfNotExists;
DEALLOCATE PREPARE alterIfNotExists;

CREATE TABLE IF NOT EXISTS sod_conflict_rules (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NULL COMMENT '租户ID，空为全局预置',
    rule_code VARCHAR(64) NOT NULL COMMENT '规则编码',
    rule_name VARCHAR(200) NOT NULL COMMENT '规则名称',
    left_perm_codes JSON NOT NULL COMMENT '左侧互斥权限码列表',
    right_perm_codes JSON NOT NULL COMMENT '右侧互斥权限码列表',
    left_role_codes JSON NULL COMMENT '左侧互斥角色码列表',
    right_role_codes JSON NULL COMMENT '右侧互斥角色码列表',
    description TEXT NULL COMMENT '规则说明',
    is_system TINYINT(1) NOT NULL DEFAULT 0 COMMENT '是否系统预置',
    is_active TINYINT(1) NOT NULL DEFAULT 1 COMMENT '是否启用',
    severity VARCHAR(20) NOT NULL DEFAULT 'HIGH' COMMENT '严重级别',
    created_at DATETIME NULL,
    updated_at DATETIME NULL,
    UNIQUE KEY uk_sod_rule_tenant_code (tenant_id, rule_code),
    KEY idx_sod_rule_tenant (tenant_id),
    KEY idx_sod_rule_active (is_active)
) COMMENT='SOD互斥规则';

CREATE TABLE IF NOT EXISTS sod_exemption_records (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NULL COMMENT '租户ID',
    user_id INT NOT NULL COMMENT '被豁免用户ID',
    rule_id INT NOT NULL COMMENT '规则ID',
    reason TEXT NOT NULL COMMENT '豁免原因',
    approved_by INT NOT NULL COMMENT '批准人用户ID',
    expires_at DATETIME NULL COMMENT '豁免到期时间',
    created_at DATETIME NOT NULL COMMENT '创建时间',
    KEY idx_sod_exemption_user (user_id),
    KEY idx_sod_exemption_rule (rule_id),
    KEY idx_sod_exemption_tenant (tenant_id)
) COMMENT='SOD特批豁免';

CREATE TABLE IF NOT EXISTS sod_access_review_campaigns (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NULL COMMENT '租户ID',
    period_type VARCHAR(20) NOT NULL COMMENT '周期类型',
    period_label VARCHAR(32) NOT NULL COMMENT '周期标签',
    status VARCHAR(20) NOT NULL DEFAULT 'draft' COMMENT '状态',
    started_at DATETIME NULL,
    due_at DATETIME NULL,
    completed_at DATETIME NULL,
    created_by INT NULL,
    created_at DATETIME NULL,
    updated_at DATETIME NULL,
    KEY idx_sod_campaign_tenant (tenant_id),
    KEY idx_sod_campaign_status (status)
) COMMENT='权限复核任务';

CREATE TABLE IF NOT EXISTS sod_access_review_items (
    id INT AUTO_INCREMENT PRIMARY KEY,
    campaign_id INT NOT NULL COMMENT '复核任务ID',
    user_id INT NOT NULL COMMENT '被复核用户ID',
    role_ids JSON NULL,
    permission_codes JSON NULL,
    sod_conflicts JSON NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    reviewed_by INT NULL,
    reviewed_at DATETIME NULL,
    remark TEXT NULL,
    created_at DATETIME NULL,
    updated_at DATETIME NULL,
    KEY idx_sod_item_campaign (campaign_id),
    KEY idx_sod_item_user (user_id),
    KEY idx_sod_item_status (status)
) COMMENT='权限复核清单项';

CREATE TABLE IF NOT EXISTS sod_handover_audit_logs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NULL,
    from_user_id INT NOT NULL,
    to_user_id INT NOT NULL,
    employee_id INT NULL,
    items_summary JSON NULL,
    created_by INT NULL,
    created_at DATETIME NOT NULL,
    KEY idx_sod_handover_tenant (tenant_id),
    KEY idx_sod_handover_from (from_user_id)
) COMMENT='离职交接审计';
