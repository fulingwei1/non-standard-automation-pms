-- 长交期物料齐套红绿灯（PostgreSQL）
-- 2026-12-28

CREATE TABLE IF NOT EXISTS long_lead_kit_configs (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER,
    lead_time_threshold_days INTEGER NOT NULL DEFAULT 21,
    buffer_days INTEGER NOT NULL DEFAULT 5,
    assembly_stage_code VARCHAR(20) NOT NULL DEFAULT 'S5',
    is_active BOOLEAN DEFAULT TRUE,
    remark TEXT,
    updated_by INTEGER,
    created_at TIMESTAMP WITHOUT TIME ZONE,
    updated_at TIMESTAMP WITHOUT TIME ZONE,
    FOREIGN KEY(tenant_id) REFERENCES tenants(id),
    FOREIGN KEY(updated_by) REFERENCES users(id)
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_long_lead_kit_config_tenant ON long_lead_kit_configs(tenant_id);
CREATE INDEX IF NOT EXISTS idx_llk_config_tenant ON long_lead_kit_configs(tenant_id);

CREATE TABLE IF NOT EXISTS long_lead_material_marks (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER,
    material_id INTEGER NOT NULL,
    is_long_lead BOOLEAN NOT NULL DEFAULT TRUE,
    is_critical BOOLEAN NOT NULL DEFAULT TRUE,
    lead_time_days_override INTEGER,
    remark TEXT,
    marked_by INTEGER,
    created_at TIMESTAMP WITHOUT TIME ZONE,
    updated_at TIMESTAMP WITHOUT TIME ZONE,
    FOREIGN KEY(tenant_id) REFERENCES tenants(id),
    FOREIGN KEY(material_id) REFERENCES materials(id),
    FOREIGN KEY(marked_by) REFERENCES users(id)
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_long_lead_material_mark ON long_lead_material_marks(tenant_id, material_id);
CREATE INDEX IF NOT EXISTS idx_llk_mark_material ON long_lead_material_marks(material_id);
CREATE INDEX IF NOT EXISTS idx_llk_mark_tenant ON long_lead_material_marks(tenant_id);

CREATE TABLE IF NOT EXISTS long_lead_kit_snapshots (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER,
    project_id INTEGER NOT NULL,
    traffic_light VARCHAR(10) NOT NULL DEFAULT 'GREEN',
    overall_kit_rate NUMERIC(7,4) NOT NULL DEFAULT 0,
    long_lead_kit_rate NUMERIC(7,4) NOT NULL DEFAULT 0,
    total_bom_items INTEGER DEFAULT 0,
    long_lead_item_count INTEGER DEFAULT 0,
    red_count INTEGER DEFAULT 0,
    yellow_count INTEGER DEFAULT 0,
    green_count INTEGER DEFAULT 0,
    bottleneck_count INTEGER DEFAULT 0,
    assembly_required_date DATE,
    snapshot_date DATE NOT NULL,
    calculated_at TIMESTAMP WITHOUT TIME ZONE,
    remark TEXT,
    created_at TIMESTAMP WITHOUT TIME ZONE,
    updated_at TIMESTAMP WITHOUT TIME ZONE,
    FOREIGN KEY(tenant_id) REFERENCES tenants(id),
    FOREIGN KEY(project_id) REFERENCES projects(id)
);
CREATE INDEX IF NOT EXISTS idx_llk_snap_project ON long_lead_kit_snapshots(project_id);
CREATE INDEX IF NOT EXISTS idx_llk_snap_light ON long_lead_kit_snapshots(traffic_light);
CREATE INDEX IF NOT EXISTS idx_llk_snap_tenant_date ON long_lead_kit_snapshots(tenant_id, snapshot_date);

CREATE TABLE IF NOT EXISTS long_lead_bottleneck_items (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER,
    project_id INTEGER NOT NULL,
    snapshot_id INTEGER,
    bom_item_id INTEGER,
    material_id INTEGER NOT NULL,
    material_code VARCHAR(50) NOT NULL,
    material_name VARCHAR(200) NOT NULL,
    traffic_light VARCHAR(10) NOT NULL DEFAULT 'YELLOW',
    required_qty NUMERIC(12,4) NOT NULL DEFAULT 0,
    available_qty NUMERIC(12,4) NOT NULL DEFAULT 0,
    in_transit_qty NUMERIC(12,4) NOT NULL DEFAULT 0,
    shortage_qty NUMERIC(12,4) NOT NULL DEFAULT 0,
    supplier_id INTEGER,
    supplier_name VARCHAR(200),
    eta DATE,
    promised_date DATE,
    required_date DATE,
    delay_days INTEGER DEFAULT 0,
    buffer_days INTEGER DEFAULT 0,
    assembly_stage_code VARCHAR(20) DEFAULT 'S5',
    purchase_order_id INTEGER,
    purchase_order_no VARCHAR(50),
    buyer_id INTEGER,
    buyer_name VARCHAR(100),
    has_purchase_order BOOLEAN DEFAULT FALSE,
    is_kitted BOOLEAN DEFAULT FALSE,
    alternative_plan TEXT,
    status VARCHAR(20) NOT NULL DEFAULT 'OPEN',
    created_at TIMESTAMP WITHOUT TIME ZONE,
    updated_at TIMESTAMP WITHOUT TIME ZONE,
    FOREIGN KEY(tenant_id) REFERENCES tenants(id),
    FOREIGN KEY(project_id) REFERENCES projects(id),
    FOREIGN KEY(snapshot_id) REFERENCES long_lead_kit_snapshots(id),
    FOREIGN KEY(bom_item_id) REFERENCES bom_items(id),
    FOREIGN KEY(material_id) REFERENCES materials(id),
    FOREIGN KEY(supplier_id) REFERENCES vendors(id),
    FOREIGN KEY(purchase_order_id) REFERENCES purchase_orders(id),
    FOREIGN KEY(buyer_id) REFERENCES users(id)
);
CREATE INDEX IF NOT EXISTS idx_llk_bn_project ON long_lead_bottleneck_items(project_id);
CREATE INDEX IF NOT EXISTS idx_llk_bn_light ON long_lead_bottleneck_items(traffic_light);
CREATE INDEX IF NOT EXISTS idx_llk_bn_buyer ON long_lead_bottleneck_items(buyer_id);
CREATE INDEX IF NOT EXISTS idx_llk_bn_delay ON long_lead_bottleneck_items(delay_days);
CREATE INDEX IF NOT EXISTS idx_llk_bn_tenant_status ON long_lead_bottleneck_items(tenant_id, status);

CREATE TABLE IF NOT EXISTS long_lead_expedite_logs (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER,
    bottleneck_item_id INTEGER NOT NULL,
    project_id INTEGER,
    material_id INTEGER,
    action_type VARCHAR(30) NOT NULL DEFAULT 'FOLLOW_UP',
    content TEXT NOT NULL,
    promised_date DATE,
    previous_promised_date DATE,
    contact_person VARCHAR(100),
    channel VARCHAR(50),
    created_by INTEGER,
    created_by_name VARCHAR(100),
    created_at TIMESTAMP WITHOUT TIME ZONE,
    updated_at TIMESTAMP WITHOUT TIME ZONE,
    FOREIGN KEY(tenant_id) REFERENCES tenants(id),
    FOREIGN KEY(bottleneck_item_id) REFERENCES long_lead_bottleneck_items(id),
    FOREIGN KEY(project_id) REFERENCES projects(id),
    FOREIGN KEY(material_id) REFERENCES materials(id),
    FOREIGN KEY(created_by) REFERENCES users(id)
);
CREATE INDEX IF NOT EXISTS idx_llk_exp_item ON long_lead_expedite_logs(bottleneck_item_id);
CREATE INDEX IF NOT EXISTS idx_llk_exp_project ON long_lead_expedite_logs(project_id);
CREATE INDEX IF NOT EXISTS idx_llk_exp_tenant ON long_lead_expedite_logs(tenant_id);

CREATE TABLE IF NOT EXISTS long_lead_promise_histories (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER,
    bottleneck_item_id INTEGER NOT NULL,
    project_id INTEGER,
    material_id INTEGER,
    supplier_id INTEGER,
    previous_date DATE,
    new_date DATE NOT NULL,
    slip_days INTEGER DEFAULT 0,
    reason TEXT,
    changed_by INTEGER,
    expedite_log_id INTEGER,
    created_at TIMESTAMP WITHOUT TIME ZONE,
    updated_at TIMESTAMP WITHOUT TIME ZONE,
    FOREIGN KEY(tenant_id) REFERENCES tenants(id),
    FOREIGN KEY(bottleneck_item_id) REFERENCES long_lead_bottleneck_items(id),
    FOREIGN KEY(project_id) REFERENCES projects(id),
    FOREIGN KEY(material_id) REFERENCES materials(id),
    FOREIGN KEY(supplier_id) REFERENCES vendors(id),
    FOREIGN KEY(changed_by) REFERENCES users(id),
    FOREIGN KEY(expedite_log_id) REFERENCES long_lead_expedite_logs(id)
);
CREATE INDEX IF NOT EXISTS idx_llk_promise_item ON long_lead_promise_histories(bottleneck_item_id);
CREATE INDEX IF NOT EXISTS idx_llk_promise_supplier ON long_lead_promise_histories(supplier_id);
CREATE INDEX IF NOT EXISTS idx_llk_promise_tenant ON long_lead_promise_histories(tenant_id);

CREATE TABLE IF NOT EXISTS long_lead_alternative_plans (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER,
    bottleneck_item_id INTEGER NOT NULL,
    project_id INTEGER,
    original_material_id INTEGER NOT NULL,
    alternative_material_id INTEGER,
    alternative_material_code VARCHAR(50),
    alternative_material_name VARCHAR(200),
    alternative_supplier VARCHAR(200),
    expected_arrival_date DATE,
    status VARCHAR(20) NOT NULL DEFAULT 'PROPOSED',
    description TEXT,
    created_by INTEGER,
    created_at TIMESTAMP WITHOUT TIME ZONE,
    updated_at TIMESTAMP WITHOUT TIME ZONE,
    FOREIGN KEY(tenant_id) REFERENCES tenants(id),
    FOREIGN KEY(bottleneck_item_id) REFERENCES long_lead_bottleneck_items(id),
    FOREIGN KEY(project_id) REFERENCES projects(id),
    FOREIGN KEY(original_material_id) REFERENCES materials(id),
    FOREIGN KEY(alternative_material_id) REFERENCES materials(id),
    FOREIGN KEY(created_by) REFERENCES users(id)
);
CREATE INDEX IF NOT EXISTS idx_llk_alt_item ON long_lead_alternative_plans(bottleneck_item_id);
CREATE INDEX IF NOT EXISTS idx_llk_alt_project ON long_lead_alternative_plans(project_id);
CREATE INDEX IF NOT EXISTS idx_llk_alt_tenant ON long_lead_alternative_plans(tenant_id);
