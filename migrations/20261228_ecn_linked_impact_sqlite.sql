-- ECN 成本/交期/呆滞料联动影响评估 + 客户签证（SQLite）

CREATE TABLE IF NOT EXISTS ecn_linked_impact_assessments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER REFERENCES tenants(id),
    ecn_id INTEGER NOT NULL REFERENCES ecn(id),
    project_id INTEGER REFERENCES projects(id),
    change_origin VARCHAR(40),
    responsibility_party VARCHAR(40),
    claimable_to_customer BOOLEAN DEFAULT 0,
    added_material_cost NUMERIC(14, 2) DEFAULT 0,
    deducted_material_cost NUMERIC(14, 2) DEFAULT 0,
    rework_hours NUMERIC(10, 2) DEFAULT 0,
    rework_hourly_rate NUMERIC(10, 2) DEFAULT 150,
    rework_cost NUMERIC(14, 2) DEFAULT 0,
    obsolete_cost NUMERIC(14, 2) DEFAULT 0,
    net_cost_change NUMERIC(14, 2) DEFAULT 0,
    margin_impact_pct NUMERIC(8, 4) DEFAULT 0,
    project_contract_amount NUMERIC(14, 2),
    project_budget_amount NUMERIC(14, 2),
    schedule_impact_days INTEGER DEFAULT 0,
    critical_path_affected BOOLEAN DEFAULT 0,
    affected_milestones JSON,
    milestones_synced BOOLEAN DEFAULT 0,
    milestone_sync_detail JSON,
    obsolete_items JSON,
    obsolete_item_count INTEGER DEFAULT 0,
    requires_escalation BOOLEAN DEFAULT 0,
    escalation_reasons JSON,
    cost_threshold NUMERIC(14, 2),
    schedule_threshold_days INTEGER,
    cost_breakdown JSON,
    impact_summary TEXT,
    full_report JSON,
    status VARCHAR(20) DEFAULT 'DRAFT',
    assessed_by INTEGER REFERENCES users(id),
    assessed_at DATETIME,
    remark TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_ecn_lia_ecn ON ecn_linked_impact_assessments(ecn_id);
CREATE INDEX IF NOT EXISTS idx_ecn_lia_project ON ecn_linked_impact_assessments(project_id);
CREATE INDEX IF NOT EXISTS idx_ecn_lia_status ON ecn_linked_impact_assessments(status);
CREATE INDEX IF NOT EXISTS idx_ecn_lia_escalation ON ecn_linked_impact_assessments(requires_escalation);

CREATE TABLE IF NOT EXISTS ecn_customer_visas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER REFERENCES tenants(id),
    ecn_id INTEGER NOT NULL REFERENCES ecn(id),
    assessment_id INTEGER REFERENCES ecn_linked_impact_assessments(id),
    project_id INTEGER REFERENCES projects(id),
    visa_no VARCHAR(50),
    visa_amount NUMERIC(14, 2) DEFAULT 0,
    currency VARCHAR(10) DEFAULT 'CNY',
    status VARCHAR(20) DEFAULT 'PENDING',
    customer_contact VARCHAR(100),
    submitted_at DATETIME,
    signed_at DATETIME,
    signed_date DATE,
    rejection_reason TEXT,
    written_confirmation_ref VARCHAR(200),
    confirmation_note TEXT,
    created_by INTEGER REFERENCES users(id),
    remark TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_ecn_visa_ecn ON ecn_customer_visas(ecn_id);
CREATE INDEX IF NOT EXISTS idx_ecn_visa_assessment ON ecn_customer_visas(assessment_id);
CREATE INDEX IF NOT EXISTS idx_ecn_visa_status ON ecn_customer_visas(status);
