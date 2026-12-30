-- 验收止损闭环（PostgreSQL）

CREATE TABLE IF NOT EXISTS acceptance_loss_tenant_configs (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL,
	burn_yellow_pct NUMERIC(5, 2) NOT NULL DEFAULT 80,
	burn_red_pct NUMERIC(5, 2) NOT NULL DEFAULT 100,
	fat_hard_gate_enabled BOOLEAN NOT NULL DEFAULT FALSE,
	default_free_commissioning_man_days NUMERIC(10, 2),
	default_acceptance_cycle_days INTEGER,
	default_deemed_acceptance_trigger_days INTEGER,
	updated_by INTEGER,
	created_at TIMESTAMP NOT NULL,
	updated_at TIMESTAMP NOT NULL,
	CONSTRAINT uq_acceptance_loss_tenant UNIQUE (tenant_id),
	CONSTRAINT fk_alp_cfg_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_alp_cfg_user FOREIGN KEY (updated_by) REFERENCES users (id)
);

CREATE TABLE IF NOT EXISTS project_acceptance_terms (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL,
	project_id INTEGER NOT NULL,
	contract_id INTEGER,
	free_commissioning_man_days NUMERIC(10, 2),
	overage_daily_rate NUMERIC(14, 2),
	acceptance_cycle_days INTEGER,
	deemed_acceptance_trigger_days INTEGER,
	deemed_acceptance_clause TEXT,
	equipment_arrival_date DATE,
	trial_production_date DATE,
	remark TEXT,
	updated_by INTEGER,
	created_at TIMESTAMP NOT NULL,
	updated_at TIMESTAMP NOT NULL,
	CONSTRAINT uq_proj_acceptance_terms UNIQUE (tenant_id, project_id),
	CONSTRAINT fk_pat_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_pat_project FOREIGN KEY (project_id) REFERENCES projects (id),
	CONSTRAINT fk_pat_contract FOREIGN KEY (contract_id) REFERENCES contracts (id),
	CONSTRAINT fk_pat_user FOREIGN KEY (updated_by) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS idx_proj_acceptance_terms_project
	ON project_acceptance_terms (tenant_id, project_id);

CREATE TABLE IF NOT EXISTS field_standby_records (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL,
	standby_no VARCHAR(50) NOT NULL,
	project_id INTEGER NOT NULL,
	task_id INTEGER,
	machine_id INTEGER,
	reason_code VARCHAR(40) NOT NULL,
	reason_detail TEXT,
	started_at TIMESTAMP NOT NULL,
	ended_at TIMESTAMP,
	standby_hours NUMERIC(10, 2) DEFAULT 0,
	standby_man_days NUMERIC(10, 2) DEFAULT 0,
	travel_expense_amount NUMERIC(14, 2) DEFAULT 0,
	photo_urls TEXT,
	remark TEXT,
	status VARCHAR(20) NOT NULL DEFAULT 'OPEN',
	customer_signer_name VARCHAR(100),
	customer_signed_at TIMESTAMP,
	signature_image TEXT,
	signature_digest VARCHAR(64),
	confirmed_by INTEGER,
	confirmed_at TIMESTAMP,
	is_customer_cause BOOLEAN NOT NULL DEFAULT TRUE,
	excluded_from_internal_overrun BOOLEAN NOT NULL DEFAULT FALSE,
	period_expense_routed BOOLEAN NOT NULL DEFAULT FALSE,
	project_cost_id INTEGER,
	post_acceptance_expense_id INTEGER,
	created_by INTEGER,
	created_at TIMESTAMP NOT NULL,
	updated_at TIMESTAMP NOT NULL,
	CONSTRAINT uq_field_standby_no_tenant UNIQUE (tenant_id, standby_no),
	CONSTRAINT fk_fsr_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_fsr_project FOREIGN KEY (project_id) REFERENCES projects (id),
	CONSTRAINT fk_fsr_task FOREIGN KEY (task_id) REFERENCES field_tasks (id) ON DELETE SET NULL,
	CONSTRAINT fk_fsr_machine FOREIGN KEY (machine_id) REFERENCES machines (id),
	CONSTRAINT fk_fsr_confirmed FOREIGN KEY (confirmed_by) REFERENCES users (id),
	CONSTRAINT fk_fsr_created FOREIGN KEY (created_by) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS idx_field_standby_project
	ON field_standby_records (tenant_id, project_id, status);
CREATE INDEX IF NOT EXISTS idx_field_standby_task ON field_standby_records (task_id);
CREATE INDEX IF NOT EXISTS idx_field_standby_reason
	ON field_standby_records (tenant_id, reason_code);

CREATE TABLE IF NOT EXISTS field_commissioning_burn_alerts (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL,
	project_id INTEGER NOT NULL,
	alert_level VARCHAR(20) NOT NULL,
	burn_rate_pct NUMERIC(8, 2) NOT NULL,
	budget_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	actual_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	predicted_overrun NUMERIC(14, 2) DEFAULT 0,
	customer_standby_ratio_pct NUMERIC(8, 2) DEFAULT 0,
	open_issue_count INTEGER DEFAULT 0,
	budget_source VARCHAR(40),
	status VARCHAR(20) NOT NULL DEFAULT 'OPEN',
	intervention_note TEXT,
	stop_loss_action TEXT,
	handled_by INTEGER,
	handled_at TIMESTAMP,
	alert_record_id INTEGER,
	created_at TIMESTAMP NOT NULL,
	updated_at TIMESTAMP NOT NULL,
	CONSTRAINT fk_fcba_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_fcba_project FOREIGN KEY (project_id) REFERENCES projects (id),
	CONSTRAINT fk_fcba_user FOREIGN KEY (handled_by) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS idx_fc_burn_alert_project
	ON field_commissioning_burn_alerts (tenant_id, project_id, status);
CREATE INDEX IF NOT EXISTS idx_fc_burn_alert_level
	ON field_commissioning_burn_alerts (tenant_id, alert_level, status);

CREATE TABLE IF NOT EXISTS tech_agreement_metrics (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL,
	project_id INTEGER,
	template_id INTEGER,
	metric_code VARCHAR(50) NOT NULL,
	metric_name VARCHAR(200) NOT NULL,
	standard_value VARCHAR(100),
	unit VARCHAR(20),
	premise_text TEXT,
	is_exclusion BOOLEAN NOT NULL DEFAULT FALSE,
	is_core BOOLEAN NOT NULL DEFAULT TRUE,
	acceptance_phase VARCHAR(20) DEFAULT 'FAT',
	sort_order INTEGER NOT NULL DEFAULT 0,
	remark TEXT,
	created_by INTEGER,
	created_at TIMESTAMP NOT NULL,
	updated_at TIMESTAMP NOT NULL,
	CONSTRAINT fk_tam_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_tam_project FOREIGN KEY (project_id) REFERENCES projects (id),
	CONSTRAINT fk_tam_template FOREIGN KEY (template_id) REFERENCES acceptance_templates (id),
	CONSTRAINT fk_tam_user FOREIGN KEY (created_by) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS idx_tech_metric_project
	ON tech_agreement_metrics (tenant_id, project_id);
CREATE INDEX IF NOT EXISTS idx_tech_metric_template
	ON tech_agreement_metrics (tenant_id, template_id);
CREATE INDEX IF NOT EXISTS idx_tech_metric_core
	ON tech_agreement_metrics (tenant_id, is_core, acceptance_phase);

CREATE TABLE IF NOT EXISTS acceptance_reminder_logs (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL,
	project_id INTEGER NOT NULL,
	machine_id INTEGER,
	reminder_type VARCHAR(40) NOT NULL DEFAULT 'OVERDUE_ACCEPTANCE',
	days_running INTEGER,
	risk_level VARCHAR(20) DEFAULT 'HIGH',
	summary_text TEXT NOT NULL,
	action_note TEXT,
	created_by INTEGER,
	created_at TIMESTAMP NOT NULL,
	updated_at TIMESTAMP NOT NULL,
	CONSTRAINT fk_arl_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_arl_project FOREIGN KEY (project_id) REFERENCES projects (id),
	CONSTRAINT fk_arl_machine FOREIGN KEY (machine_id) REFERENCES machines (id),
	CONSTRAINT fk_arl_user FOREIGN KEY (created_by) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS idx_acceptance_reminder_project
	ON acceptance_reminder_logs (tenant_id, project_id);
CREATE INDEX IF NOT EXISTS idx_acceptance_reminder_type
	ON acceptance_reminder_logs (tenant_id, reminder_type);

CREATE TABLE IF NOT EXISTS fat_shipment_gate_overrides (
	id SERIAL PRIMARY KEY,
	tenant_id INTEGER NOT NULL,
	project_id INTEGER NOT NULL,
	delivery_order_id INTEGER,
	reason TEXT NOT NULL,
	conditions TEXT,
	failed_metric_snapshot TEXT,
	submitted_by INTEGER,
	approved_by INTEGER,
	approved_at TIMESTAMP,
	approval_status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
	approval_instance_id INTEGER,
	is_active BOOLEAN NOT NULL DEFAULT FALSE,
	created_at TIMESTAMP NOT NULL,
	updated_at TIMESTAMP NOT NULL,
	CONSTRAINT fk_fsgo_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_fsgo_project FOREIGN KEY (project_id) REFERENCES projects (id),
	CONSTRAINT fk_fsgo_submitter FOREIGN KEY (submitted_by) REFERENCES users (id),
	CONSTRAINT fk_fsgo_user FOREIGN KEY (approved_by) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS idx_fat_gate_override_project
	ON fat_shipment_gate_overrides (tenant_id, project_id, is_active);

ALTER TABLE template_check_items ADD COLUMN IF NOT EXISTS is_tech_agreement_core BOOLEAN DEFAULT FALSE;
ALTER TABLE template_check_items ADD COLUMN IF NOT EXISTS premise_text TEXT;
ALTER TABLE template_check_items ADD COLUMN IF NOT EXISTS is_exclusion BOOLEAN DEFAULT FALSE;
ALTER TABLE acceptance_order_items ADD COLUMN IF NOT EXISTS is_tech_agreement_core BOOLEAN DEFAULT FALSE;
ALTER TABLE acceptance_order_items ADD COLUMN IF NOT EXISTS premise_text TEXT;
ALTER TABLE acceptance_order_items ADD COLUMN IF NOT EXISTS is_exclusion BOOLEAN DEFAULT FALSE;
CREATE INDEX IF NOT EXISTS idx_order_item_tech_core
	ON acceptance_order_items (order_id, is_tech_agreement_core);

ALTER TABLE ecn_variation_orders ADD COLUMN IF NOT EXISTS source_type VARCHAR(40) DEFAULT 'ECN';
ALTER TABLE ecn_variation_orders ADD COLUMN IF NOT EXISTS source_ref_id INTEGER;
ALTER TABLE ecn_variation_orders ADD COLUMN IF NOT EXISTS overage_man_days NUMERIC(10, 2);
ALTER TABLE ecn_variation_orders ALTER COLUMN ecn_id DROP NOT NULL;

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'acceptance_loss:read','查看验收止损台账/预警','ACCEPTANCE_LOSS','VIEW','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='acceptance_loss:read');
INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'acceptance_loss:create','创建窝工单/催签记录/技术协议指标','ACCEPTANCE_LOSS','CREATE','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='acceptance_loss:create');
INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'acceptance_loss:update','更新窝工确认/预警处理/条款配置','ACCEPTANCE_LOSS','UPDATE','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='acceptance_loss:update');
INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'acceptance_loss:manage','管理租户止损阈值与FAT硬门禁','ACCEPTANCE_LOSS','MANAGE','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='acceptance_loss:manage');
INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'acceptance_loss:approve','特批放行/超期驻场VO确认','ACCEPTANCE_LOSS','APPROVE','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='acceptance_loss:approve');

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
