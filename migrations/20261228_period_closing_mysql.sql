-- 月度财务关账：会计期间、自检清单、审计日志、总账凭证、跨期红冲（MySQL）

CREATE TABLE IF NOT EXISTS accounting_periods (
	id INT NOT NULL AUTO_INCREMENT COMMENT '主键ID',
	tenant_id INT NOT NULL COMMENT '租户ID',
	period VARCHAR(7) NOT NULL COMMENT '会计期间 YYYY-MM',
	status VARCHAR(24) NOT NULL DEFAULT 'OPEN' COMMENT 'OPEN/CLOSING_CHECK/CLOSED/REOPENED',
	start_date DATE NOT NULL COMMENT '期间开始日',
	end_date DATE NOT NULL COMMENT '期间结束日',
	closed_at DATETIME NULL COMMENT '关账时间',
	closed_by INT NULL COMMENT '关账人',
	reopen_reason VARCHAR(600) NULL COMMENT '反关账原因',
	reopen_approver_id INT NULL COMMENT '反关账审批人',
	reopen_approved_at DATETIME NULL COMMENT '反关账审批时间',
	force_close_note VARCHAR(600) NULL COMMENT '强制关账意见',
	revision INT NOT NULL DEFAULT 0 COMMENT '乐观锁版本',
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	UNIQUE KEY uq_accounting_period (tenant_id, period),
	KEY ix_accounting_periods_tenant_status (tenant_id, status),
	CONSTRAINT fk_ap_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_ap_closed_by FOREIGN KEY (closed_by) REFERENCES users (id),
	CONSTRAINT fk_ap_reopen_approver FOREIGN KEY (reopen_approver_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='会计期间与关账状态';

CREATE TABLE IF NOT EXISTS period_closing_checklist_items (
	id INT NOT NULL AUTO_INCREMENT COMMENT '主键ID',
	tenant_id INT NOT NULL COMMENT '租户ID',
	period_id INT NOT NULL COMMENT '会计期间ID',
	category VARCHAR(64) NOT NULL COMMENT '检查类别',
	title VARCHAR(200) NOT NULL COMMENT '检查项标题',
	severity VARCHAR(16) NOT NULL DEFAULT 'WARNING' COMMENT 'BLOCKER/WARNING/INFO',
	status VARCHAR(16) NOT NULL DEFAULT 'OPEN' COMMENT 'OPEN/PASSED/WAIVED',
	ref_type VARCHAR(64) NULL COMMENT '关联单据类型',
	ref_id INT NULL COMMENT '关联单据ID',
	ref_no VARCHAR(64) NULL COMMENT '关联单据号',
	detail TEXT NULL COMMENT '明细说明',
	count INT NOT NULL DEFAULT 0 COMMENT '命中数量',
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	KEY ix_pc_checklist_period (tenant_id, period_id),
	CONSTRAINT fk_pcci_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_pcci_period FOREIGN KEY (period_id) REFERENCES accounting_periods (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='关账截止性自检清单';

CREATE TABLE IF NOT EXISTS period_closing_audit_logs (
	id INT NOT NULL AUTO_INCREMENT COMMENT '主键ID',
	tenant_id INT NOT NULL COMMENT '租户ID',
	period_id INT NOT NULL COMMENT '会计期间ID',
	actor_id INT NOT NULL COMMENT '操作人',
	action VARCHAR(48) NOT NULL COMMENT '动作',
	from_status VARCHAR(24) NULL COMMENT '原状态',
	to_status VARCHAR(24) NULL COMMENT '新状态',
	reason VARCHAR(600) NOT NULL DEFAULT '' COMMENT '原因/意见',
	request_id VARCHAR(36) NOT NULL COMMENT '幂等请求ID',
	payload_digest VARCHAR(64) NOT NULL DEFAULT '' COMMENT '内容摘要',
	approver_id INT NULL COMMENT '审批人',
	approved_at DATETIME NULL COMMENT '审批时间',
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	UNIQUE KEY uq_pc_audit_request (tenant_id, request_id),
	KEY ix_pc_audit_period (tenant_id, period_id, created_at),
	CONSTRAINT fk_pcal_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_pcal_period FOREIGN KEY (period_id) REFERENCES accounting_periods (id),
	CONSTRAINT fk_pcal_actor FOREIGN KEY (actor_id) REFERENCES users (id),
	CONSTRAINT fk_pcal_approver FOREIGN KEY (approver_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='关账审计日志';

CREATE TABLE IF NOT EXISTS gl_vouchers (
	id INT NOT NULL AUTO_INCREMENT COMMENT '主键ID',
	tenant_id INT NOT NULL COMMENT '租户ID',
	period_id INT NOT NULL COMMENT '会计期间ID',
	voucher_no VARCHAR(32) NOT NULL COMMENT '凭证号',
	voucher_date DATE NOT NULL COMMENT '凭证日期',
	source_type VARCHAR(48) NOT NULL COMMENT '来源类型',
	summary VARCHAR(200) NOT NULL DEFAULT '' COMMENT '摘要',
	total_debit DECIMAL(14,2) NOT NULL DEFAULT 0 COMMENT '借方合计',
	total_credit DECIMAL(14,2) NOT NULL DEFAULT 0 COMMENT '贷方合计',
	is_balanced TINYINT(1) NOT NULL DEFAULT 1 COMMENT '是否借贷平衡',
	is_adjustment TINYINT(1) NOT NULL DEFAULT 0 COMMENT '是否跨期调整',
	export_format VARCHAR(24) NULL COMMENT '最近导出格式',
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	UNIQUE KEY uq_gl_voucher_no (tenant_id, voucher_no),
	KEY ix_gl_vouchers_period (tenant_id, period_id),
	CONSTRAINT fk_glv_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_glv_period FOREIGN KEY (period_id) REFERENCES accounting_periods (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='总账凭证头';

CREATE TABLE IF NOT EXISTS gl_voucher_lines (
	id INT NOT NULL AUTO_INCREMENT COMMENT '主键ID',
	tenant_id INT NOT NULL COMMENT '租户ID',
	voucher_id INT NOT NULL COMMENT '凭证头ID',
	line_no INT NOT NULL COMMENT '行号',
	account_code VARCHAR(32) NOT NULL COMMENT '科目代码',
	account_name VARCHAR(100) NOT NULL COMMENT '科目名称',
	summary VARCHAR(200) NOT NULL DEFAULT '' COMMENT '摘要',
	debit DECIMAL(14,2) NOT NULL DEFAULT 0 COMMENT '借方',
	credit DECIMAL(14,2) NOT NULL DEFAULT 0 COMMENT '贷方',
	project_code VARCHAR(32) NULL COMMENT '辅助核算-项目号',
	customer_name VARCHAR(100) NULL COMMENT '辅助核算-客户',
	supplier_name VARCHAR(100) NULL COMMENT '辅助核算-供应商',
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	KEY ix_gl_voucher_lines_voucher (voucher_id),
	CONSTRAINT fk_glvl_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_glvl_voucher FOREIGN KEY (voucher_id) REFERENCES gl_vouchers (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='总账凭证分录行';

CREATE TABLE IF NOT EXISTS period_adjustment_entries (
	id INT NOT NULL AUTO_INCREMENT COMMENT '主键ID',
	tenant_id INT NOT NULL COMMENT '租户ID',
	closed_period_id INT NOT NULL COMMENT '原关闭期间',
	open_period_id INT NOT NULL COMMENT '当前开放期间',
	voucher_id INT NULL COMMENT '关联凭证',
	adjustment_type VARCHAR(32) NOT NULL DEFAULT 'RED_REVERSAL' COMMENT '调整类型',
	reason VARCHAR(600) NOT NULL COMMENT '调整原因',
	created_by INT NOT NULL COMMENT '创建人',
	detail LONGTEXT NULL COMMENT '明细 JSON',
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	KEY ix_pc_adj_tenant_period (tenant_id, open_period_id),
	CONSTRAINT fk_pae_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
	CONSTRAINT fk_pae_closed FOREIGN KEY (closed_period_id) REFERENCES accounting_periods (id),
	CONSTRAINT fk_pae_open FOREIGN KEY (open_period_id) REFERENCES accounting_periods (id),
	CONSTRAINT fk_pae_voucher FOREIGN KEY (voucher_id) REFERENCES gl_vouchers (id),
	CONSTRAINT fk_pae_creator FOREIGN KEY (created_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='跨期红冲调整凭证';

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'period_closing:read','财务关账查看','period_closing','READ',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='period_closing:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'period_closing:close','财务关账执行','period_closing','EXECUTE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='period_closing:close');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'period_closing:reopen','财务反关账审批','period_closing','APPROVE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='period_closing:reopen');

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE r.role_code IN ('admin','gm','finance_mgr') AND p.perm_code='period_closing:read'
AND NOT EXISTS(SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id);

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE r.role_code IN ('admin','gm','finance_mgr') AND p.perm_code='period_closing:close'
AND NOT EXISTS(SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id);

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE r.role_code IN ('admin','gm','finance_mgr') AND p.perm_code='period_closing:reopen'
AND NOT EXISTS(SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id);
