-- 飞书研发工作台（RDM）合规红灯告警（PostgreSQL）

CREATE TABLE IF NOT EXISTS erp_rd_compliance_alerts (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL REFERENCES tenants (id),
	batch_id INTEGER NOT NULL REFERENCES erp_sync_batches (id),
	alert_code VARCHAR(40) NOT NULL,
	severity VARCHAR(16) NOT NULL DEFAULT 'RED',
	document_type VARCHAR(32),
	document_no VARCHAR(100),
	project_code VARCHAR(100),
	source_hash VARCHAR(64),
	message VARCHAR(500) NOT NULL,
	detail_json TEXT,
	created_at TIMESTAMP NOT NULL,
	updated_at TIMESTAMP NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_erp_rd_alerts_tenant ON erp_rd_compliance_alerts (tenant_id);
CREATE INDEX IF NOT EXISTS ix_erp_rd_alerts_batch ON erp_rd_compliance_alerts (tenant_id, batch_id);
CREATE INDEX IF NOT EXISTS ix_erp_rd_alerts_code ON erp_rd_compliance_alerts (tenant_id, alert_code);
CREATE INDEX IF NOT EXISTS ix_erp_rd_alerts_project ON erp_rd_compliance_alerts (tenant_id, project_code);
