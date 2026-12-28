-- 验收单增加客户代表 / 我方代表字段（与 customer_signer 签字人语义分离）。

SET @dbname = DATABASE();

SET @preparedStatement = (
  SELECT IF(
    (
      SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS
      WHERE TABLE_SCHEMA = @dbname
        AND TABLE_NAME = 'acceptance_orders'
        AND COLUMN_NAME = 'customer_representative'
    ) > 0,
    'SELECT 1',
    'ALTER TABLE acceptance_orders ADD COLUMN customer_representative VARCHAR(100) NULL COMMENT ''客户代表'''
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
        AND TABLE_NAME = 'acceptance_orders'
        AND COLUMN_NAME = 'our_representative'
    ) > 0,
    'SELECT 1',
    'ALTER TABLE acceptance_orders ADD COLUMN our_representative VARCHAR(100) NULL COMMENT ''我方代表'''
  )
);
SET @preparedStatement = IFNULL(@preparedStatement, 'SELECT 1');
PREPARE alterIfNotExists FROM @preparedStatement;
EXECUTE alterIfNotExists;
DEALLOCATE PREPARE alterIfNotExists;
