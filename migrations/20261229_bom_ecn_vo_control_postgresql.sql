-- F06 BOM 唯一生效版本 + F05 ECN 客户追加费用 VO（PostgreSQL）

ALTER TABLE bom_headers ADD COLUMN IF NOT EXISTS effective_at TIMESTAMP WITHOUT TIME ZONE;
ALTER TABLE bom_headers ADD COLUMN IF NOT EXISTS superseded_by_id INTEGER REFERENCES bom_headers(id);
ALTER TABLE bom_headers ADD COLUMN IF NOT EXISTS superseded_at TIMESTAMP WITHOUT TIME ZONE;
ALTER TABLE bom_headers ADD COLUMN IF NOT EXISTS replaced_from_id INTEGER REFERENCES bom_headers(id);

CREATE INDEX IF NOT EXISTS idx_bom_status ON bom_headers(status);
CREATE INDEX IF NOT EXISTS idx_bom_superseded_by ON bom_headers(superseded_by_id);

CREATE TABLE IF NOT EXISTS bom_change_purchase_impacts (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER REFERENCES tenants(id),
    project_id INTEGER REFERENCES projects(id),
    old_bom_id INTEGER NOT NULL REFERENCES bom_headers(id),
    new_bom_id INTEGER NOT NULL REFERENCES bom_headers(id),
    bom_no VARCHAR(50),
    old_version VARCHAR(20),
    new_version VARCHAR(20),
    purchase_order_id INTEGER REFERENCES purchase_orders(id),
    purchase_order_no VARCHAR(50),
    purchase_order_item_id INTEGER REFERENCES purchase_order_items(id),
    supplier_id INTEGER REFERENCES vendors(id),
    material_id INTEGER REFERENCES materials(id),
    material_code VARCHAR(50),
    material_name VARCHAR(200),
    impact_action VARCHAR(40) NOT NULL,
    change_type VARCHAR(20),
    ordered_qty NUMERIC(10, 4) DEFAULT 0,
    received_qty NUMERIC(10, 4) DEFAULT 0,
    open_qty NUMERIC(10, 4) DEFAULT 0,
    old_quantity NUMERIC(10, 4),
    new_quantity NUMERIC(10, 4),
    potential_obsolete_qty NUMERIC(10, 4) DEFAULT 0,
    potential_obsolete_amount NUMERIC(14, 2) DEFAULT 0,
    status VARCHAR(20) DEFAULT 'OPEN',
    detail TEXT,
    notified_at TIMESTAMP WITHOUT TIME ZONE,
    resolved_at TIMESTAMP WITHOUT TIME ZONE,
    resolved_by INTEGER REFERENCES users(id),
    created_by INTEGER REFERENCES users(id),
    remark TEXT,
    created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_bcpi_new_bom ON bom_change_purchase_impacts(new_bom_id);
CREATE INDEX IF NOT EXISTS idx_bcpi_old_bom ON bom_change_purchase_impacts(old_bom_id);
CREATE INDEX IF NOT EXISTS idx_bcpi_project ON bom_change_purchase_impacts(project_id);
CREATE INDEX IF NOT EXISTS idx_bcpi_po ON bom_change_purchase_impacts(purchase_order_id);
CREATE INDEX IF NOT EXISTS idx_bcpi_status ON bom_change_purchase_impacts(status);

CREATE TABLE IF NOT EXISTS ecn_variation_orders (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER REFERENCES tenants(id),
    ecn_id INTEGER NOT NULL REFERENCES ecn(id),
    assessment_id INTEGER REFERENCES ecn_linked_impact_assessments(id),
    project_id INTEGER REFERENCES projects(id),
    contract_id INTEGER REFERENCES contracts(id),
    vo_no VARCHAR(50) NOT NULL,
    status VARCHAR(40) DEFAULT 'DRAFT',
    responsibility VARCHAR(40),
    material_delta_amount NUMERIC(14, 2) DEFAULT 0,
    labor_delta_amount NUMERIC(14, 2) DEFAULT 0,
    obsolete_loss_amount NUMERIC(14, 2) DEFAULT 0,
    suggested_vo_amount NUMERIC(14, 2) DEFAULT 0,
    schedule_delay_days INTEGER DEFAULT 0,
    critical_path_days INTEGER DEFAULT 0,
    estimated_new_delivery_date DATE,
    contract_delay_warning BOOLEAN DEFAULT FALSE,
    customer_contact VARCHAR(100),
    customer_signed_at TIMESTAMP WITHOUT TIME ZONE,
    rejection_reason TEXT,
    contract_amendment_id INTEGER REFERENCES contract_amendments(id),
    contract_amount_before NUMERIC(14, 2),
    contract_amount_after NUMERIC(14, 2),
    margin_baseline_before NUMERIC(8, 4),
    margin_baseline_after NUMERIC(8, 4),
    created_by INTEGER REFERENCES users(id),
    remark TEXT,
    created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_ecn_vo_no ON ecn_variation_orders(vo_no);
CREATE INDEX IF NOT EXISTS idx_ecn_vo_ecn ON ecn_variation_orders(ecn_id);
CREATE INDEX IF NOT EXISTS idx_ecn_vo_project ON ecn_variation_orders(project_id);
CREATE INDEX IF NOT EXISTS idx_ecn_vo_status ON ecn_variation_orders(status);

CREATE TABLE IF NOT EXISTS ecn_vo_audit_logs (
    id SERIAL PRIMARY KEY,
    vo_id INTEGER NOT NULL REFERENCES ecn_variation_orders(id),
    action VARCHAR(40) NOT NULL,
    from_status VARCHAR(40),
    to_status VARCHAR(40),
    actor_id INTEGER REFERENCES users(id),
    detail TEXT,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_ecn_vo_audit_vo ON ecn_vo_audit_logs(vo_id);
