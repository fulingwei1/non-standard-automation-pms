-- 验收签署证据结构化字段、证据审计日志，以及终验后工单/领料例外通道字段。
-- PostgreSQL：ADD COLUMN IF NOT EXISTS / CREATE TABLE IF NOT EXISTS 幂等。

ALTER TABLE acceptance_orders ADD COLUMN IF NOT EXISTS evidence_type VARCHAR(50);
ALTER TABLE acceptance_orders ADD COLUMN IF NOT EXISTS seal_type VARCHAR(50);
ALTER TABLE acceptance_orders ADD COLUMN IF NOT EXISTS pending_signed_document BOOLEAN NOT NULL DEFAULT FALSE;

CREATE TABLE IF NOT EXISTS acceptance_evidence_audit_logs (
  id SERIAL PRIMARY KEY,
  tenant_id INTEGER NULL REFERENCES tenants (id),
  order_id INTEGER NOT NULL REFERENCES acceptance_orders (id),
  operator_id INTEGER NULL REFERENCES users (id),
  action VARCHAR(50) NOT NULL,
  evidence_type VARCHAR(50) NULL,
  seal_type VARCHAR(50) NULL,
  customer_signed_at TIMESTAMP WITHOUT TIME ZONE NULL,
  file_path VARCHAR(500) NULL,
  detail TEXT NULL,
  created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_evidence_audit_order
  ON acceptance_evidence_audit_logs (order_id);
CREATE INDEX IF NOT EXISTS idx_evidence_audit_operator
  ON acceptance_evidence_audit_logs (operator_id);

ALTER TABLE material_requisition ADD COLUMN IF NOT EXISTS exception_type VARCHAR(50);
ALTER TABLE material_requisition ADD COLUMN IF NOT EXISTS special_approval_no VARCHAR(100);
ALTER TABLE material_requisition ADD COLUMN IF NOT EXISTS exception_reason VARCHAR(200);

ALTER TABLE work_order ADD COLUMN IF NOT EXISTS special_approval_no VARCHAR(100);
ALTER TABLE work_order ADD COLUMN IF NOT EXISTS exception_reason VARCHAR(200);
