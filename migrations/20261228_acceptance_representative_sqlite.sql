-- 验收单增加客户代表 / 我方代表字段（与 customer_signer 签字人语义分离）。
-- SQLite 不支持 ADD COLUMN IF NOT EXISTS；重复执行时若列已存在会报 duplicate column，可忽略。

ALTER TABLE acceptance_orders ADD COLUMN customer_representative VARCHAR(100);
ALTER TABLE acceptance_orders ADD COLUMN our_representative VARCHAR(100);
