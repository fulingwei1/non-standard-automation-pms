-- 扩大既有数量列的精度。维护窗口内执行，MySQL DDL 可能隐式提交及锁表。
-- 仅处理标准 DECIMAL 列。保留原整数位、可空性、默认值、无符号属性和注释。
-- 对未知结构直接停止，不自动猜测类型。已升级的列不重复 ALTER。
SET @presale_qty_sql = NULL;
SELECT IF(numeric_scale >= 4, 'DO 0', CONCAT(
  'ALTER TABLE presale_solution_cost MODIFY COLUMN quantity DECIMAL(',
  GREATEST(8, numeric_precision - numeric_scale) + 4, ',4)',
  IF(LOCATE('unsigned', column_type), ' UNSIGNED', ''),
  IF(is_nullable = 'YES', ' NULL', ' NOT NULL'),
  IF(column_default IS NULL, '', CONCAT(' DEFAULT ', column_default)),
  ' COMMENT ''', REPLACE(column_comment, '''', ''''''), ''''
)) INTO @presale_qty_sql FROM information_schema.columns
WHERE table_schema = DATABASE() AND table_name = 'presale_solution_cost'
  AND column_name = 'quantity' AND data_type = 'decimal' AND extra = '';

SET @quote_qty_sql = NULL;
SELECT IF(numeric_scale >= 4, 'DO 0', CONCAT(
  'ALTER TABLE quote_items MODIFY COLUMN qty DECIMAL(',
  GREATEST(8, numeric_precision - numeric_scale) + 4, ',4)',
  IF(LOCATE('unsigned', column_type), ' UNSIGNED', ''),
  IF(is_nullable = 'YES', ' NULL', ' NOT NULL'),
  IF(column_default IS NULL, '', CONCAT(' DEFAULT ', column_default)),
  ' COMMENT ''', REPLACE(column_comment, '''', ''''''), ''''
)) INTO @quote_qty_sql FROM information_schema.columns
WHERE table_schema = DATABASE() AND table_name = 'quote_items'
  AND column_name = 'qty' AND data_type = 'decimal' AND extra = '';

SET @presale_qty_sql = IFNULL(@presale_qty_sql, 'SELECT 1');
PREPARE presale_quantity_stmt FROM @presale_qty_sql;
SET @quote_qty_sql = IFNULL(@quote_qty_sql, 'SELECT 1');
PREPARE quote_quantity_stmt FROM @quote_qty_sql;
EXECUTE presale_quantity_stmt;
EXECUTE quote_quantity_stmt;
DEALLOCATE PREPARE presale_quantity_stmt;
DEALLOCATE PREPARE quote_quantity_stmt;
