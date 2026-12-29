-- 验收签署证据结构化字段、证据审计日志，以及终验后工单/领料例外通道字段。
-- SQLite 不支持 ADD COLUMN IF NOT EXISTS；重复执行时 duplicate column 可忽略。

ALTER TABLE acceptance_orders ADD COLUMN evidence_type VARCHAR(50);
ALTER TABLE acceptance_orders ADD COLUMN seal_type VARCHAR(50);
ALTER TABLE acceptance_orders ADD COLUMN pending_signed_document BOOLEAN DEFAULT 0;

CREATE TABLE IF NOT EXISTS acceptance_evidence_audit_logs (
  id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
  tenant_id INTEGER NULL,
  order_id INTEGER NOT NULL,
  operator_id INTEGER NULL,
  action VARCHAR(50) NOT NULL,
  evidence_type VARCHAR(50) NULL,
  seal_type VARCHAR(50) NULL,
  customer_signed_at DATETIME NULL,
  file_path VARCHAR(500) NULL,
  detail TEXT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (tenant_id) REFERENCES tenants (id),
  FOREIGN KEY (order_id) REFERENCES acceptance_orders (id),
  FOREIGN KEY (operator_id) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS idx_evidence_audit_order
  ON acceptance_evidence_audit_logs (order_id);
CREATE INDEX IF NOT EXISTS idx_evidence_audit_operator
  ON acceptance_evidence_audit_logs (operator_id);

ALTER TABLE material_requisition ADD COLUMN exception_type VARCHAR(50);
ALTER TABLE material_requisition ADD COLUMN special_approval_no VARCHAR(100);
ALTER TABLE material_requisition ADD COLUMN exception_reason VARCHAR(200);

ALTER TABLE work_order ADD COLUMN special_approval_no VARCHAR(100);
ALTER TABLE work_order ADD COLUMN exception_reason VARCHAR(200);
