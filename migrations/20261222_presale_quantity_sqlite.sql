-- SQLite 的 NUMERIC 列不强制小数位，无需重建原表。由 ORM 按四位 Decimal 读取。
-- 两个只读检查确保部署时列名存在，旧值不做任何改写。
SELECT quantity FROM presale_solution_cost LIMIT 0;
SELECT qty FROM quote_items LIMIT 0;
