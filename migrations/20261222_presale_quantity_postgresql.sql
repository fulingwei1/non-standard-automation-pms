-- 为已存在的两张明细表扩展数量精度。保留原整数位、列默认值与约束。
-- 在应用维护窗口内执行。本操作可能获取表锁。已经支持四位的列不会被缩窄。
DO $presale_quantity$
DECLARE
    item record;
    actual record;
BEGIN
    FOR item IN SELECT * FROM (VALUES
        ('presale_solution_cost', 'quantity'),
        ('quote_items', 'qty')
    ) AS target(tbl, col)
    LOOP
        SELECT data_type, numeric_precision, numeric_scale INTO actual
          FROM information_schema.columns
         WHERE table_schema = current_schema() AND table_name = item.tbl
           AND column_name = item.col;
        IF NOT FOUND OR actual.data_type <> 'numeric' THEN
            RAISE EXCEPTION 'Check quantity column %.% before migration', item.tbl, item.col;
        END IF;
        -- 无长度限制的 NUMERIC 已能存储四位小数。
        IF actual.numeric_scale IS NOT NULL AND actual.numeric_scale < 4 THEN
            EXECUTE format(
                'ALTER TABLE %I.%I ALTER COLUMN %I TYPE numeric(%s,4)',
                current_schema(), item.tbl, item.col,
                greatest(8, actual.numeric_precision - actual.numeric_scale) + 4
            );
        END IF;
    END LOOP;
END
$presale_quantity$;
