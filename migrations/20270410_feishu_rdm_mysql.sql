-- 飞书研发工作台（RDM）合规红灯告警（MySQL）

CREATE TABLE IF NOT EXISTS erp_rd_compliance_alerts (
	id INT NOT NULL AUTO_INCREMENT,
	tenant_id INT NOT NULL,
	batch_id INT NOT NULL,
	alert_code VARCHAR(40) NOT NULL COMMENT '研发合规红灯编码',
	severity VARCHAR(16) NOT NULL DEFAULT 'RED' COMMENT '严重度',
	document_type VARCHAR(32) NULL COMMENT '单据类型',
	document_no VARCHAR(100) NULL COMMENT '单据号',
	project_code VARCHAR(100) NULL COMMENT '项目编码',
	source_hash VARCHAR(64) NULL COMMENT '关联清洗记录幂等键',
	message VARCHAR(500) NOT NULL COMMENT '告警说明',
	detail_json TEXT NULL COMMENT '明细 JSON',
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	KEY ix_erp_rd_alerts_tenant (tenant_id),
	KEY ix_erp_rd_alerts_batch (tenant_id, batch_id),
	KEY ix_erp_rd_alerts_code (tenant_id, alert_code),
	KEY ix_erp_rd_alerts_project (tenant_id, project_code),
	CONSTRAINT fk_erp_rd_alerts_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_erp_rd_alerts_batch FOREIGN KEY (batch_id) REFERENCES erp_sync_batches (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='飞书 RDM 研发合规红灯告警';
