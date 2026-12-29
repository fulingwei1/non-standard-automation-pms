-- 验收签署证据结构化字段、证据审计日志，以及终验后工单/领料例外通道字段。
-- MySQL 幂等：列已存在时跳过 ALTER。

SET @dbname = DATABASE();

-- ========== acceptance_orders.evidence_type ==========
SET @preparedStatement = (
  SELECT IF(
    (
      SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS
      WHERE TABLE_SCHEMA = @dbname
        AND TABLE_NAME = 'acceptance_orders'
        AND COLUMN_NAME = 'evidence_type'
    ) > 0,
    'SELECT 1',
    'ALTER TABLE acceptance_orders ADD COLUMN evidence_type VARCHAR(50) NULL COMMENT ''证据类型'''
  )
);
SET @preparedStatement = IFNULL(@preparedStatement, 'SELECT 1');
PREPARE alterIfNotExists FROM @preparedStatement;
EXECUTE alterIfNotExists;
DEALLOCATE PREPARE alterIfNotExists;

-- ========== acceptance_orders.seal_type ==========
SET @preparedStatement = (
  SELECT IF(
    (
      SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS
      WHERE TABLE_SCHEMA = @dbname
        AND TABLE_NAME = 'acceptance_orders'
        AND COLUMN_NAME = 'seal_type'
    ) > 0,
    'SELECT 1',
    'ALTER TABLE acceptance_orders ADD COLUMN seal_type VARCHAR(50) NULL COMMENT ''盖章类型'''
  )
);
SET @preparedStatement = IFNULL(@preparedStatement, 'SELECT 1');
PREPARE alterIfNotExists FROM @preparedStatement;
EXECUTE alterIfNotExists;
DEALLOCATE PREPARE alterIfNotExists;

-- ========== acceptance_orders.pending_signed_document ==========
SET @preparedStatement = (
  SELECT IF(
    (
      SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS
      WHERE TABLE_SCHEMA = @dbname
        AND TABLE_NAME = 'acceptance_orders'
        AND COLUMN_NAME = 'pending_signed_document'
    ) > 0,
    'SELECT 1',
    'ALTER TABLE acceptance_orders ADD COLUMN pending_signed_document TINYINT(1) NOT NULL DEFAULT 0 COMMENT ''是否待补客户签署件'''
  )
);
SET @preparedStatement = IFNULL(@preparedStatement, 'SELECT 1');
PREPARE alterIfNotExists FROM @preparedStatement;
EXECUTE alterIfNotExists;
DEALLOCATE PREPARE alterIfNotExists;

-- ========== acceptance_evidence_audit_logs ==========
CREATE TABLE IF NOT EXISTS acceptance_evidence_audit_logs (
  id INT NOT NULL AUTO_INCREMENT,
  tenant_id INT NULL,
  order_id INT NOT NULL,
  operator_id INT NULL,
  action VARCHAR(50) NOT NULL,
  evidence_type VARCHAR(50) NULL,
  seal_type VARCHAR(50) NULL,
  customer_signed_at DATETIME NULL,
  file_path VARCHAR(500) NULL,
  detail TEXT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  INDEX idx_evidence_audit_order (order_id),
  INDEX idx_evidence_audit_operator (operator_id),
  CONSTRAINT fk_evidence_audit_order FOREIGN KEY (order_id) REFERENCES acceptance_orders (id),
  CONSTRAINT fk_evidence_audit_operator FOREIGN KEY (operator_id) REFERENCES users (id),
  CONSTRAINT fk_evidence_audit_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='验收签署证据审计日志';

-- ========== material_requisition exception fields ==========
SET @preparedStatement = (
  SELECT IF(
    (
      SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS
      WHERE TABLE_SCHEMA = @dbname
        AND TABLE_NAME = 'material_requisition'
        AND COLUMN_NAME = 'exception_type'
    ) > 0,
    'SELECT 1',
    'ALTER TABLE material_requisition ADD COLUMN exception_type VARCHAR(50) NULL COMMENT ''终验后例外类型'''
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
        AND TABLE_NAME = 'material_requisition'
        AND COLUMN_NAME = 'special_approval_no'
    ) > 0,
    'SELECT 1',
    'ALTER TABLE material_requisition ADD COLUMN special_approval_no VARCHAR(100) NULL COMMENT ''特批/返工审批单号'''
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
        AND TABLE_NAME = 'material_requisition'
        AND COLUMN_NAME = 'exception_reason'
    ) > 0,
    'SELECT 1',
    'ALTER TABLE material_requisition ADD COLUMN exception_reason VARCHAR(200) NULL COMMENT ''终验后领料例外原因'''
  )
);
SET @preparedStatement = IFNULL(@preparedStatement, 'SELECT 1');
PREPARE alterIfNotExists FROM @preparedStatement;
EXECUTE alterIfNotExists;
DEALLOCATE PREPARE alterIfNotExists;

-- ========== work_order exception fields ==========
SET @preparedStatement = (
  SELECT IF(
    (
      SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS
      WHERE TABLE_SCHEMA = @dbname
        AND TABLE_NAME = 'work_order'
        AND COLUMN_NAME = 'special_approval_no'
    ) > 0,
    'SELECT 1',
    'ALTER TABLE work_order ADD COLUMN special_approval_no VARCHAR(100) NULL COMMENT ''特批/返工审批单号'''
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
        AND TABLE_NAME = 'work_order'
        AND COLUMN_NAME = 'exception_reason'
    ) > 0,
    'SELECT 1',
    'ALTER TABLE work_order ADD COLUMN exception_reason VARCHAR(200) NULL COMMENT ''终验后建单例外原因'''
  )
);
SET @preparedStatement = IFNULL(@preparedStatement, 'SELECT 1');
PREPARE alterIfNotExists FROM @preparedStatement;
EXECUTE alterIfNotExists;
DEALLOCATE PREPARE alterIfNotExists;
