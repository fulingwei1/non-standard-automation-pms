-- 销售费用合规审查（北交所 IPO 销售费用真实性/归属/反商业贿赂核查）

CREATE TABLE IF NOT EXISTS sales_expense_claims (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	claim_no VARCHAR(50) NOT NULL,
	expense_type VARCHAR(30) NOT NULL,
	expense_date DATE NOT NULL,
	amount NUMERIC(14, 2) NOT NULL,
	attendee_count INTEGER,
	project_id INTEGER,
	customer_id INTEGER,
	project_code VARCHAR(50),
	customer_name VARCHAR(200),
	invoice_no VARCHAR(100),
	has_travel_itinerary BOOLEAN NOT NULL DEFAULT FALSE,
	has_travel_approval BOOLEAN NOT NULL DEFAULT FALSE,
	has_intermediary_contract BOOLEAN NOT NULL DEFAULT FALSE,
	has_service_delivery_evidence BOOLEAN NOT NULL DEFAULT FALSE,
	purpose TEXT,
	exception_reason TEXT,
	status VARCHAR(30) NOT NULL,
	has_redline BOOLEAN NOT NULL DEFAULT FALSE,
	submitted_by INTEGER,
	submitted_at TIMESTAMP WITHOUT TIME ZONE,
	approved_by INTEGER,
	approved_at TIMESTAMP WITHOUT TIME ZONE,
	approval_remark TEXT,
	created_by INTEGER,
	is_active BOOLEAN NOT NULL DEFAULT TRUE,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_sec_claim_tenant_no UNIQUE (tenant_id, claim_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(project_id) REFERENCES projects (id),
	FOREIGN KEY(customer_id) REFERENCES customers (id),
	FOREIGN KEY(submitted_by) REFERENCES users (id),
	FOREIGN KEY(approved_by) REFERENCES users (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS idx_sec_claim_tenant ON sales_expense_claims (tenant_id);
CREATE INDEX IF NOT EXISTS idx_sec_claim_type ON sales_expense_claims (expense_type);
CREATE INDEX IF NOT EXISTS idx_sec_claim_status ON sales_expense_claims (status);
CREATE INDEX IF NOT EXISTS idx_sec_claim_date ON sales_expense_claims (expense_date);
CREATE INDEX IF NOT EXISTS idx_sec_claim_invoice ON sales_expense_claims (tenant_id, invoice_no);
CREATE INDEX IF NOT EXISTS idx_sec_claim_customer_date ON sales_expense_claims (tenant_id, customer_id, expense_date);

CREATE TABLE IF NOT EXISTS sales_expense_redline_hits (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	claim_id INTEGER NOT NULL,
	rule_code VARCHAR(50) NOT NULL,
	severity VARCHAR(20) NOT NULL,
	message TEXT NOT NULL,
	threshold_value NUMERIC(14, 2),
	actual_value NUMERIC(14, 2),
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(claim_id) REFERENCES sales_expense_claims (id)
);

CREATE INDEX IF NOT EXISTS idx_sec_redline_claim ON sales_expense_redline_hits (claim_id);
CREATE INDEX IF NOT EXISTS idx_sec_redline_tenant ON sales_expense_redline_hits (tenant_id);
CREATE INDEX IF NOT EXISTS idx_sec_redline_rule ON sales_expense_redline_hits (rule_code);

CREATE TABLE IF NOT EXISTS sales_expense_audit_logs (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	claim_id INTEGER NOT NULL,
	action VARCHAR(40) NOT NULL,
	actor_id INTEGER NOT NULL,
	actor_name VARCHAR(100),
	detail TEXT,
	snapshot_json TEXT,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(claim_id) REFERENCES sales_expense_claims (id),
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS idx_sec_audit_claim ON sales_expense_audit_logs (claim_id);
CREATE INDEX IF NOT EXISTS idx_sec_audit_tenant ON sales_expense_audit_logs (tenant_id);

CREATE TABLE IF NOT EXISTS sales_expense_compliance_rules (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	rule_code VARCHAR(50) NOT NULL,
	rule_name VARCHAR(100) NOT NULL,
	threshold_amount NUMERIC(14, 2),
	threshold_count INTEGER,
	is_enabled BOOLEAN NOT NULL DEFAULT TRUE,
	severity VARCHAR(20) NOT NULL,
	description TEXT,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_sec_rule_tenant_code UNIQUE (tenant_id, rule_code),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id)
);

CREATE INDEX IF NOT EXISTS idx_sec_rule_tenant ON sales_expense_compliance_rules (tenant_id);
