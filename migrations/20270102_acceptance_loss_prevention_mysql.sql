-- 验收止损闭环（MySQL）

CREATE TABLE IF NOT EXISTS acceptance_loss_tenant_configs (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	burn_yellow_pct NUMERIC(5, 2) NOT NULL DEFAULT 80 COMMENT '调试预算黄灯阈值(%)',
	burn_red_pct NUMERIC(5, 2) NOT NULL DEFAULT 100 COMMENT '调试预算红灯止损阈值(%)',
	fat_hard_gate_enabled TINYINT(1) NOT NULL DEFAULT 0 COMMENT '是否启用发货前FAT核心指标硬门禁',
	default_free_commissioning_man_days NUMERIC(10, 2) NULL,
	default_acceptance_cycle_days INTEGER NULL,
	default_deemed_acceptance_trigger_days INTEGER NULL,
	updated_by INTEGER NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	UNIQUE KEY uq_acceptance_loss_tenant (tenant_id),
	CONSTRAINT fk_alp_cfg_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_alp_cfg_user FOREIGN KEY (updated_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='验收止损租户配置';

CREATE TABLE IF NOT EXISTS project_acceptance_terms (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	project_id INTEGER NOT NULL,
	contract_id INTEGER NULL,
	free_commissioning_man_days NUMERIC(10, 2) NULL,
	overage_daily_rate NUMERIC(14, 2) NULL,
	acceptance_cycle_days INTEGER NULL,
	deemed_acceptance_trigger_days INTEGER NULL,
	deemed_acceptance_clause TEXT NULL,
	equipment_arrival_date DATE NULL,
	trial_production_date DATE NULL,
	remark TEXT NULL,
	updated_by INTEGER NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	UNIQUE KEY uq_proj_acceptance_terms (tenant_id, project_id),
	KEY idx_proj_acceptance_terms_project (tenant_id, project_id),
	CONSTRAINT fk_pat_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_pat_project FOREIGN KEY (project_id) REFERENCES projects (id),
	CONSTRAINT fk_pat_contract FOREIGN KEY (contract_id) REFERENCES contracts (id),
	CONSTRAINT fk_pat_user FOREIGN KEY (updated_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='项目验收与驻场条款';

CREATE TABLE IF NOT EXISTS field_standby_records (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	standby_no VARCHAR(50) NOT NULL,
	project_id INTEGER NOT NULL,
	task_id INTEGER NULL,
	machine_id INTEGER NULL,
	reason_code VARCHAR(40) NOT NULL,
	reason_detail TEXT NULL,
	started_at DATETIME NOT NULL,
	ended_at DATETIME NULL,
	standby_hours NUMERIC(10, 2) DEFAULT 0,
	standby_man_days NUMERIC(10, 2) DEFAULT 0,
	travel_expense_amount NUMERIC(14, 2) DEFAULT 0,
	photo_urls TEXT NULL,
	remark TEXT NULL,
	status VARCHAR(20) NOT NULL DEFAULT 'OPEN',
	customer_signer_name VARCHAR(100) NULL,
	customer_signed_at DATETIME NULL,
	signature_image TEXT NULL,
	signature_digest VARCHAR(64) NULL,
	confirmed_by INTEGER NULL,
	confirmed_at DATETIME NULL,
	is_customer_cause TINYINT(1) NOT NULL DEFAULT 1,
	excluded_from_internal_overrun TINYINT(1) NOT NULL DEFAULT 0,
	period_expense_routed TINYINT(1) NOT NULL DEFAULT 0,
	project_cost_id INTEGER NULL,
	post_acceptance_expense_id INTEGER NULL,
	created_by INTEGER NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	UNIQUE KEY uq_field_standby_no_tenant (tenant_id, standby_no),
	KEY idx_field_standby_project (tenant_id, project_id, status),
	KEY idx_field_standby_task (task_id),
	KEY idx_field_standby_reason (tenant_id, reason_code),
	CONSTRAINT fk_fsr_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_fsr_project FOREIGN KEY (project_id) REFERENCES projects (id),
	CONSTRAINT fk_fsr_task FOREIGN KEY (task_id) REFERENCES field_tasks (id) ON DELETE SET NULL,
	CONSTRAINT fk_fsr_machine FOREIGN KEY (machine_id) REFERENCES machines (id),
	CONSTRAINT fk_fsr_confirmed FOREIGN KEY (confirmed_by) REFERENCES users (id),
	CONSTRAINT fk_fsr_created FOREIGN KEY (created_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='客户原因窝工/待料单';

CREATE TABLE IF NOT EXISTS field_commissioning_burn_alerts (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	project_id INTEGER NOT NULL,
	alert_level VARCHAR(20) NOT NULL,
	burn_rate_pct NUMERIC(8, 2) NOT NULL,
	budget_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	actual_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	predicted_overrun NUMERIC(14, 2) DEFAULT 0,
	customer_standby_ratio_pct NUMERIC(8, 2) DEFAULT 0,
	open_issue_count INTEGER DEFAULT 0,
	budget_source VARCHAR(40) NULL,
	status VARCHAR(20) NOT NULL DEFAULT 'OPEN',
	intervention_note TEXT NULL,
	stop_loss_action TEXT NULL,
	handled_by INTEGER NULL,
	handled_at DATETIME NULL,
	alert_record_id INTEGER NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	KEY idx_fc_burn_alert_project (tenant_id, project_id, status),
	KEY idx_fc_burn_alert_level (tenant_id, alert_level, status),
	CONSTRAINT fk_fcba_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_fcba_project FOREIGN KEY (project_id) REFERENCES projects (id),
	CONSTRAINT fk_fcba_user FOREIGN KEY (handled_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='现场调试烧钱预警';

CREATE TABLE IF NOT EXISTS tech_agreement_metrics (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	project_id INTEGER NULL,
	template_id INTEGER NULL,
	metric_code VARCHAR(50) NOT NULL,
	metric_name VARCHAR(200) NOT NULL,
	standard_value VARCHAR(100) NULL,
	unit VARCHAR(20) NULL,
	premise_text TEXT NULL,
	is_exclusion TINYINT(1) NOT NULL DEFAULT 0,
	is_core TINYINT(1) NOT NULL DEFAULT 1,
	acceptance_phase VARCHAR(20) DEFAULT 'FAT',
	sort_order INTEGER NOT NULL DEFAULT 0,
	remark TEXT NULL,
	created_by INTEGER NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	KEY idx_tech_metric_project (tenant_id, project_id),
	KEY idx_tech_metric_template (tenant_id, template_id),
	KEY idx_tech_metric_core (tenant_id, is_core, acceptance_phase),
	CONSTRAINT fk_tam_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_tam_project FOREIGN KEY (project_id) REFERENCES projects (id),
	CONSTRAINT fk_tam_template FOREIGN KEY (template_id) REFERENCES acceptance_templates (id),
	CONSTRAINT fk_tam_user FOREIGN KEY (created_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='技术协议核心验收指标';

CREATE TABLE IF NOT EXISTS acceptance_reminder_logs (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	project_id INTEGER NOT NULL,
	machine_id INTEGER NULL,
	reminder_type VARCHAR(40) NOT NULL DEFAULT 'OVERDUE_ACCEPTANCE',
	days_running INTEGER NULL,
	risk_level VARCHAR(20) DEFAULT 'HIGH',
	summary_text TEXT NOT NULL,
	action_note TEXT NULL,
	created_by INTEGER NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	KEY idx_acceptance_reminder_project (tenant_id, project_id),
	KEY idx_acceptance_reminder_type (tenant_id, reminder_type),
	CONSTRAINT fk_arl_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_arl_project FOREIGN KEY (project_id) REFERENCES projects (id),
	CONSTRAINT fk_arl_machine FOREIGN KEY (machine_id) REFERENCES machines (id),
	CONSTRAINT fk_arl_user FOREIGN KEY (created_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='超期未验收催签台账';

CREATE TABLE IF NOT EXISTS fat_shipment_gate_overrides (
	id INTEGER NOT NULL AUTO_INCREMENT,
	tenant_id INTEGER NOT NULL,
	project_id INTEGER NOT NULL,
	delivery_order_id INTEGER NULL,
	reason TEXT NOT NULL,
	conditions TEXT NULL,
	failed_metric_snapshot TEXT NULL,
	submitted_by INTEGER NULL,
	approved_by INTEGER NULL,
	approved_at DATETIME NULL,
	approval_status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
	approval_instance_id INTEGER NULL,
	is_active TINYINT(1) NOT NULL DEFAULT 0,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	KEY idx_fat_gate_override_project (tenant_id, project_id, is_active),
	CONSTRAINT fk_fsgo_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_fsgo_project FOREIGN KEY (project_id) REFERENCES projects (id),
	CONSTRAINT fk_fsgo_submitter FOREIGN KEY (submitted_by) REFERENCES users (id),
	CONSTRAINT fk_fsgo_user FOREIGN KEY (approved_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='FAT发货门禁特批放行';

SET @db := DATABASE();

SET @sql := (SELECT IF(COUNT(*) = 0,
	'ALTER TABLE template_check_items ADD COLUMN is_tech_agreement_core TINYINT(1) DEFAULT 0 COMMENT ''是否技术协议核心验收指标''',
	'SELECT 1') FROM information_schema.COLUMNS
	WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'template_check_items' AND COLUMN_NAME = 'is_tech_agreement_core');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql := (SELECT IF(COUNT(*) = 0,
	'ALTER TABLE template_check_items ADD COLUMN premise_text TEXT NULL COMMENT ''来料公差等前提说明''',
	'SELECT 1') FROM information_schema.COLUMNS
	WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'template_check_items' AND COLUMN_NAME = 'premise_text');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql := (SELECT IF(COUNT(*) = 0,
	'ALTER TABLE template_check_items ADD COLUMN is_exclusion TINYINT(1) DEFAULT 0 COMMENT ''是否明确排除项''',
	'SELECT 1') FROM information_schema.COLUMNS
	WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'template_check_items' AND COLUMN_NAME = 'is_exclusion');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql := (SELECT IF(COUNT(*) = 0,
	'ALTER TABLE acceptance_order_items ADD COLUMN is_tech_agreement_core TINYINT(1) DEFAULT 0 COMMENT ''是否技术协议核心验收指标''',
	'SELECT 1') FROM information_schema.COLUMNS
	WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'acceptance_order_items' AND COLUMN_NAME = 'is_tech_agreement_core');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql := (SELECT IF(COUNT(*) = 0,
	'ALTER TABLE acceptance_order_items ADD COLUMN premise_text TEXT NULL COMMENT ''来料公差等前提说明''',
	'SELECT 1') FROM information_schema.COLUMNS
	WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'acceptance_order_items' AND COLUMN_NAME = 'premise_text');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql := (SELECT IF(COUNT(*) = 0,
	'ALTER TABLE acceptance_order_items ADD COLUMN is_exclusion TINYINT(1) DEFAULT 0 COMMENT ''是否明确排除项''',
	'SELECT 1') FROM information_schema.COLUMNS
	WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'acceptance_order_items' AND COLUMN_NAME = 'is_exclusion');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql := (SELECT IF(COUNT(*) = 0,
	'CREATE INDEX idx_order_item_tech_core ON acceptance_order_items (order_id, is_tech_agreement_core)',
	'SELECT 1') FROM information_schema.STATISTICS
	WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'acceptance_order_items' AND INDEX_NAME = 'idx_order_item_tech_core');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql := (SELECT IF(COUNT(*) = 0,
	'ALTER TABLE ecn_variation_orders ADD COLUMN source_type VARCHAR(40) DEFAULT ''ECN'' COMMENT ''来源: ECN / FIELD_STANDBY_OVERAGE''',
	'SELECT 1') FROM information_schema.COLUMNS
	WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'ecn_variation_orders' AND COLUMN_NAME = 'source_type');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql := (SELECT IF(COUNT(*) = 0,
	'ALTER TABLE ecn_variation_orders ADD COLUMN source_ref_id INTEGER NULL COMMENT ''来源业务ID''',
	'SELECT 1') FROM information_schema.COLUMNS
	WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'ecn_variation_orders' AND COLUMN_NAME = 'source_ref_id');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql := (SELECT IF(COUNT(*) = 0,
	'ALTER TABLE ecn_variation_orders ADD COLUMN overage_man_days NUMERIC(10, 2) NULL COMMENT ''本张VO主张的超期驻场人天''',
	'SELECT 1') FROM information_schema.COLUMNS
	WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'ecn_variation_orders' AND COLUMN_NAME = 'overage_man_days');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- MySQL 无法直接改 NOT NULL→NULL；若 ecn_id 仍为 NOT NULL，用动态 SQL 放宽
SET @sql := (
	SELECT IF(
		COUNT(*) > 0 AND MAX(IS_NULLABLE) = 'NO',
		'ALTER TABLE ecn_variation_orders MODIFY COLUMN ecn_id INTEGER NULL COMMENT ''ECN ID（窝工追费可空）''',
		'SELECT 1'
	)
	FROM information_schema.COLUMNS
	WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'ecn_variation_orders' AND COLUMN_NAME = 'ecn_id'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'acceptance_loss:read','查看验收止损台账/预警','ACCEPTANCE_LOSS','VIEW',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='acceptance_loss:read');
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'acceptance_loss:create','创建窝工单/催签记录/技术协议指标','ACCEPTANCE_LOSS','CREATE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='acceptance_loss:create');
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'acceptance_loss:update','更新窝工确认/预警处理/条款配置','ACCEPTANCE_LOSS','UPDATE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='acceptance_loss:update');
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'acceptance_loss:manage','管理租户止损阈值与FAT硬门禁','ACCEPTANCE_LOSS','MANAGE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='acceptance_loss:manage');
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'acceptance_loss:approve','特批放行/超期驻场VO确认','ACCEPTANCE_LOSS','APPROVE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='acceptance_loss:approve');

INSERT INTO role_api_permissions(role_id, permission_id)
SELECT r.id, p.id FROM roles r, api_permissions p
WHERE lower(r.role_code) IN ('admin', 'gm', 'pm', 'pmo_director', 'pmo_dir', 'sales', 'sales_dir')
  AND p.perm_code IN (
    'acceptance_loss:read', 'acceptance_loss:create', 'acceptance_loss:update',
    'acceptance_loss:manage', 'acceptance_loss:approve'
  )
  AND NOT EXISTS (
    SELECT 1 FROM role_api_permissions x WHERE x.role_id = r.id AND x.permission_id = p.id
  );

INSERT INTO role_api_permissions(role_id, permission_id)
SELECT r.id, p.id FROM roles r, api_permissions p
WHERE lower(r.role_code) IN ('engineer', 'me', 'ee', 'sw')
  AND p.perm_code IN (
    'acceptance_loss:read', 'acceptance_loss:create', 'acceptance_loss:update'
  )
  AND NOT EXISTS (
    SELECT 1 FROM role_api_permissions x WHERE x.role_id = r.id AND x.permission_id = p.id
  );
