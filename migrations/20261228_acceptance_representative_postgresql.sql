-- 验收单增加客户代表 / 我方代表字段（与 customer_signer 签字人语义分离）。

ALTER TABLE acceptance_orders ADD COLUMN IF NOT EXISTS customer_representative VARCHAR(100);
ALTER TABLE acceptance_orders ADD COLUMN IF NOT EXISTS our_representative VARCHAR(100);
