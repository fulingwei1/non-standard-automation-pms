-- 飞书研发工作台（RDM）合规红灯告警（MySQL），依赖 20270403_erp_connector

CREATE TABLE IF NOT EXISTS erp_rd_compliance_alerts (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	batch_id INTEGER NOT NULL,
	resolved_batch_id INTEGER,
	alert_code VARCHAR(40) NOT NULL,
	severity VARCHAR(16) NOT NULL DEFAULT 'RED',
	source_key VARCHAR(200) NOT NULL,
	source_hash VARCHAR(64) NOT NULL,
	document_type VARCHAR(32) NOT NULL,
	document_no VARCHAR(100) NOT NULL,
	document_date DATE NOT NULL,
	project_code VARCHAR(100),
	amount_impact NUMERIC(14, 2) NOT NULL DEFAULT 0,
	message VARCHAR(500) NOT NULL,
	detail_json TEXT,
	is_active TINYINT(1) NOT NULL DEFAULT 1,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_erp_rd_alert_record UNIQUE (tenant_id, alert_code, source_hash),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(batch_id) REFERENCES erp_sync_batches (id),
	KEY ix_erp_rd_alerts_batch (tenant_id, batch_id),
	KEY ix_erp_rd_alerts_date (tenant_id, is_active, document_date),
	KEY ix_erp_rd_alerts_project (tenant_id, project_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
