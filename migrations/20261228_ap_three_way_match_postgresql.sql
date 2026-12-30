-- 采购三单匹配（PO-入库-发票-应付付款）独立表结构 + 权限种子（PostgreSQL）

CREATE TABLE IF NOT EXISTS ap_match_configs (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	amount_tolerance_pct NUMERIC(8, 4) NOT NULL DEFAULT 1,
	qty_tolerance NUMERIC(10, 4) NOT NULL DEFAULT 0,
	block_without_receipt BOOLEAN NOT NULL DEFAULT TRUE,
	require_unique_invoice BOOLEAN NOT NULL DEFAULT TRUE,
	is_active BOOLEAN NOT NULL DEFAULT TRUE,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_ap_match_config_tenant UNIQUE (tenant_id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id)
);

CREATE TABLE IF NOT EXISTS ap_vendor_invoices (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	invoice_no VARCHAR(50) NOT NULL,
	invoice_code VARCHAR(50) NOT NULL,
	invoice_number VARCHAR(50) NOT NULL,
	supplier_id INTEGER NOT NULL,
	purchase_order_id INTEGER,
	invoice_date DATE NOT NULL,
	currency VARCHAR(10) NOT NULL DEFAULT 'CNY',
	tax_rate NUMERIC(5, 2) NOT NULL DEFAULT 13,
	amount_untaxed NUMERIC(14, 2) NOT NULL DEFAULT 0,
	tax_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	amount_total NUMERIC(14, 2) NOT NULL DEFAULT 0,
	status VARCHAR(32) NOT NULL DEFAULT 'DRAFT',
	is_prepayment BOOLEAN NOT NULL DEFAULT FALSE,
	remark TEXT,
	created_by INTEGER,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_ap_vendor_invoice_tax_no UNIQUE (tenant_id, invoice_code, invoice_number),
	CONSTRAINT uq_ap_vendor_invoice_no UNIQUE (tenant_id, invoice_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(supplier_id) REFERENCES vendors (id),
	FOREIGN KEY(purchase_order_id) REFERENCES purchase_orders (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS idx_ap_vendor_invoice_supplier ON ap_vendor_invoices (tenant_id, supplier_id);

CREATE INDEX IF NOT EXISTS idx_ap_vendor_invoice_status ON ap_vendor_invoices (tenant_id, status);

CREATE TABLE IF NOT EXISTS ap_vendor_invoice_lines (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	invoice_id INTEGER NOT NULL,
	line_no INTEGER NOT NULL,
	purchase_order_item_id INTEGER,
	material_code VARCHAR(50) NOT NULL,
	material_name VARCHAR(200) NOT NULL,
	quantity NUMERIC(10, 4) NOT NULL,
	unit_price NUMERIC(12, 4) NOT NULL DEFAULT 0,
	tax_rate NUMERIC(5, 2) NOT NULL DEFAULT 13,
	amount_untaxed NUMERIC(14, 2) NOT NULL DEFAULT 0,
	tax_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	amount_total NUMERIC(14, 2) NOT NULL DEFAULT 0,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(invoice_id) REFERENCES ap_vendor_invoices (id),
	FOREIGN KEY(purchase_order_item_id) REFERENCES purchase_order_items (id)
);

CREATE INDEX IF NOT EXISTS idx_ap_invoice_line_invoice ON ap_vendor_invoice_lines (invoice_id);

CREATE TABLE IF NOT EXISTS ap_match_records (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	match_no VARCHAR(50) NOT NULL,
	purchase_order_id INTEGER NOT NULL,
	invoice_id INTEGER NOT NULL,
	supplier_id INTEGER NOT NULL,
	status VARCHAR(32) NOT NULL DEFAULT 'PENDING',
	po_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	receipt_qty NUMERIC(14, 4) NOT NULL DEFAULT 0,
	invoice_qty NUMERIC(14, 4) NOT NULL DEFAULT 0,
	invoice_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	qty_variance NUMERIC(14, 4) NOT NULL DEFAULT 0,
	amount_variance NUMERIC(14, 2) NOT NULL DEFAULT 0,
	amount_variance_pct NUMERIC(8, 4) NOT NULL DEFAULT 0,
	tolerance_pct NUMERIC(8, 4) NOT NULL DEFAULT 1,
	block_reasons TEXT,
	matched_at TIMESTAMP WITHOUT TIME ZONE,
	matched_by INTEGER,
	created_by INTEGER,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_ap_match_no UNIQUE (tenant_id, match_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(purchase_order_id) REFERENCES purchase_orders (id),
	FOREIGN KEY(invoice_id) REFERENCES ap_vendor_invoices (id),
	FOREIGN KEY(supplier_id) REFERENCES vendors (id),
	FOREIGN KEY(matched_by) REFERENCES users (id),
	FOREIGN KEY(created_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS idx_ap_match_status ON ap_match_records (tenant_id, status);

CREATE INDEX IF NOT EXISTS idx_ap_match_po ON ap_match_records (tenant_id, purchase_order_id);

CREATE TABLE IF NOT EXISTS ap_match_variances (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	match_id INTEGER NOT NULL,
	variance_type VARCHAR(32) NOT NULL,
	material_code VARCHAR(50),
	po_qty NUMERIC(10, 4) DEFAULT 0,
	receipt_qty NUMERIC(10, 4) DEFAULT 0,
	invoice_qty NUMERIC(10, 4) DEFAULT 0,
	po_unit_price NUMERIC(12, 4) DEFAULT 0,
	invoice_unit_price NUMERIC(12, 4) DEFAULT 0,
	variance_qty NUMERIC(10, 4) DEFAULT 0,
	variance_amount NUMERIC(14, 2) DEFAULT 0,
	message VARCHAR(500) NOT NULL,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(match_id) REFERENCES ap_match_records (id)
);

CREATE INDEX IF NOT EXISTS idx_ap_match_variance_match ON ap_match_variances (match_id);

CREATE TABLE IF NOT EXISTS ap_exception_approvals (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	match_id INTEGER,
	invoice_id INTEGER,
	exception_type VARCHAR(32) NOT NULL,
	reason TEXT NOT NULL,
	status VARCHAR(24) NOT NULL DEFAULT 'PENDING',
	requested_by INTEGER NOT NULL,
	approved_by INTEGER,
	approved_at TIMESTAMP WITHOUT TIME ZONE,
	approval_note TEXT,
	prepay_offset_done BOOLEAN NOT NULL DEFAULT FALSE,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(match_id) REFERENCES ap_match_records (id),
	FOREIGN KEY(invoice_id) REFERENCES ap_vendor_invoices (id),
	FOREIGN KEY(requested_by) REFERENCES users (id),
	FOREIGN KEY(approved_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS idx_ap_exception_status ON ap_exception_approvals (tenant_id, status);

CREATE TABLE IF NOT EXISTS ap_payable_ledgers (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	ledger_no VARCHAR(50) NOT NULL,
	match_id INTEGER,
	invoice_id INTEGER NOT NULL,
	purchase_order_id INTEGER,
	supplier_id INTEGER NOT NULL,
	original_amount NUMERIC(14, 2) NOT NULL,
	paid_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	open_amount NUMERIC(14, 2) NOT NULL,
	prepay_offset_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	currency VARCHAR(10) NOT NULL DEFAULT 'CNY',
	due_date DATE NOT NULL,
	status VARCHAR(24) NOT NULL DEFAULT 'OPEN',
	is_exception BOOLEAN NOT NULL DEFAULT FALSE,
	posted_at TIMESTAMP WITHOUT TIME ZONE,
	posted_by INTEGER,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_ap_payable_ledger_no UNIQUE (tenant_id, ledger_no),
	CONSTRAINT uq_ap_payable_invoice UNIQUE (tenant_id, invoice_id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(match_id) REFERENCES ap_match_records (id),
	FOREIGN KEY(invoice_id) REFERENCES ap_vendor_invoices (id),
	FOREIGN KEY(purchase_order_id) REFERENCES purchase_orders (id),
	FOREIGN KEY(supplier_id) REFERENCES vendors (id),
	FOREIGN KEY(posted_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS idx_ap_payable_due ON ap_payable_ledgers (tenant_id, due_date, status);

CREATE INDEX IF NOT EXISTS idx_ap_payable_supplier ON ap_payable_ledgers (tenant_id, supplier_id);

CREATE TABLE IF NOT EXISTS ap_payment_requests (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	payment_no VARCHAR(50) NOT NULL,
	supplier_id INTEGER NOT NULL,
	request_amount NUMERIC(14, 2) NOT NULL,
	paid_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
	currency VARCHAR(10) NOT NULL DEFAULT 'CNY',
	status VARCHAR(24) NOT NULL DEFAULT 'DRAFT',
	payment_date DATE,
	is_installment BOOLEAN NOT NULL DEFAULT FALSE,
	remark TEXT,
	requested_by INTEGER NOT NULL,
	approved_by INTEGER,
	approved_at TIMESTAMP WITHOUT TIME ZONE,
	approval_note TEXT,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_ap_payment_no UNIQUE (tenant_id, payment_no),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(supplier_id) REFERENCES vendors (id),
	FOREIGN KEY(requested_by) REFERENCES users (id),
	FOREIGN KEY(approved_by) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS idx_ap_payment_status ON ap_payment_requests (tenant_id, status);

CREATE TABLE IF NOT EXISTS ap_payment_allocations (
	id SERIAL NOT NULL,
	tenant_id INTEGER NOT NULL,
	payment_id INTEGER NOT NULL,
	ledger_id INTEGER NOT NULL,
	allocate_amount NUMERIC(14, 2) NOT NULL,
	is_prepay_offset BOOLEAN NOT NULL DEFAULT FALSE,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	FOREIGN KEY(payment_id) REFERENCES ap_payment_requests (id),
	FOREIGN KEY(ledger_id) REFERENCES ap_payable_ledgers (id)
);

CREATE INDEX IF NOT EXISTS idx_ap_alloc_payment ON ap_payment_allocations (payment_id);

CREATE INDEX IF NOT EXISTS idx_ap_alloc_ledger ON ap_payment_allocations (ledger_id);

-- 权限种子
INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'ap_three_way_match:read','三单匹配只读','ap_three_way_match','READ','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ap_three_way_match:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'ap_three_way_match:write','三单匹配写','ap_three_way_match','WRITE','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ap_three_way_match:write');

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'ap_three_way_match:approve','三单匹配审批','ap_three_way_match','APPROVE','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ap_three_way_match:approve');

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE r.role_code IN ('admin','gm','finance_mgr','procurement_mgr')
  AND p.perm_code IN ('ap_three_way_match:read','ap_three_way_match:write','ap_three_way_match:approve')
  AND NOT EXISTS(SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id);
