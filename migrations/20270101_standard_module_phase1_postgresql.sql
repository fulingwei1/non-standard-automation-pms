-- 标准模块库 Phase 1（PostgreSQL）：扩展 ai_standard_modules + 新表 + 权限种子

ALTER TABLE ai_standard_modules ADD COLUMN IF NOT EXISTS tenant_id INTEGER REFERENCES tenants (id);
ALTER TABLE ai_standard_modules ADD COLUMN IF NOT EXISTS module_code VARCHAR(40);
ALTER TABLE ai_standard_modules ADD COLUMN IF NOT EXISTS owner_id INTEGER REFERENCES users (id);
ALTER TABLE ai_standard_modules ADD COLUMN IF NOT EXISTS owner_dept_id INTEGER REFERENCES departments (id);
ALTER TABLE ai_standard_modules ADD COLUMN IF NOT EXISTS current_version_id INTEGER;
ALTER TABLE ai_standard_modules ADD COLUMN IF NOT EXISTS replacement_module_id INTEGER REFERENCES ai_standard_modules (id);
ALTER TABLE ai_standard_modules ADD COLUMN IF NOT EXISTS usage_count INTEGER NOT NULL DEFAULT 0;

UPDATE ai_standard_modules
SET tenant_id = (SELECT id FROM tenants ORDER BY id LIMIT 1)
WHERE tenant_id IS NULL;
UPDATE ai_standard_modules SET tenant_id = 1 WHERE tenant_id IS NULL;

UPDATE ai_standard_modules SET category = '机械' WHERE category = '结构';
UPDATE ai_standard_modules SET category = '上位机' WHERE category = '软件';

DROP INDEX IF EXISTS idx_ai_module_name;
CREATE UNIQUE INDEX IF NOT EXISTS idx_ai_module_tenant_name
    ON ai_standard_modules (tenant_id, module_name);
CREATE UNIQUE INDEX IF NOT EXISTS idx_ai_module_tenant_code
    ON ai_standard_modules (tenant_id, module_code)
    WHERE module_code IS NOT NULL;
CREATE INDEX IF NOT EXISTS ix_asm_tenant_category ON ai_standard_modules (tenant_id, category);
CREATE INDEX IF NOT EXISTS ix_asm_tenant_owner ON ai_standard_modules (tenant_id, owner_id);

CREATE TABLE IF NOT EXISTS ai_module_versions (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants (id),
    module_id INTEGER NOT NULL REFERENCES ai_standard_modules (id),
    version VARCHAR(20) NOT NULL,
    status VARCHAR(24) NOT NULL DEFAULT 'DRAFT',
    submitted_at TIMESTAMP,
    submitted_by INTEGER REFERENCES users (id),
    interface_spec_json JSONB,
    parameters_json JSONB,
    conditions_json JSONB,
    labor_json JSONB,
    acceptance_json JSONB,
    child_versions_json JSONB,
    cost_snapshot_json JSONB,
    change_note TEXT,
    source_project_id INTEGER REFERENCES projects (id),
    contributors_json JSONB,
    approved_by INTEGER REFERENCES users (id),
    approved_at TIMESTAMP,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_amv_tenant_mod_ver UNIQUE (tenant_id, module_id, version)
);
CREATE INDEX IF NOT EXISTS ix_amv_tenant_status ON ai_module_versions (tenant_id, status);
CREATE INDEX IF NOT EXISTS ix_amv_module ON ai_module_versions (module_id);

ALTER TABLE ai_standard_modules
    DROP CONSTRAINT IF EXISTS fk_asm_current_version;
ALTER TABLE ai_standard_modules
    ADD CONSTRAINT fk_asm_current_version
    FOREIGN KEY (current_version_id) REFERENCES ai_module_versions (id);

CREATE TABLE IF NOT EXISTS ai_module_bom_items (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants (id),
    module_version_id INTEGER NOT NULL REFERENCES ai_module_versions (id),
    line_no INTEGER NOT NULL,
    parent_line_no INTEGER,
    material_id INTEGER REFERENCES materials (id),
    material_code VARCHAR(64),
    quantity NUMERIC(14, 4),
    quantity_param VARCHAR(64),
    unit VARCHAR(20),
    cost_category VARCHAR(40),
    is_optional BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_ambi_version_line
    ON ai_module_bom_items (module_version_id, line_no);
CREATE INDEX IF NOT EXISTS ix_ambi_tenant_material
    ON ai_module_bom_items (tenant_id, material_id);

CREATE TABLE IF NOT EXISTS ai_module_avl_items (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants (id),
    module_bom_item_id INTEGER NOT NULL REFERENCES ai_module_bom_items (id),
    material_id INTEGER REFERENCES materials (id),
    brand VARCHAR(100),
    supplier_avl_entry_id INTEGER REFERENCES supplier_avl_entries (id),
    priority INTEGER NOT NULL DEFAULT 1,
    valid_from DATE,
    valid_to DATE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_amai_bom_item ON ai_module_avl_items (module_bom_item_id);
CREATE INDEX IF NOT EXISTS ix_amai_tenant_priority ON ai_module_avl_items (tenant_id, priority);

CREATE TABLE IF NOT EXISTS ai_module_assets (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants (id),
    module_version_id INTEGER NOT NULL REFERENCES ai_module_versions (id),
    asset_type VARCHAR(40) NOT NULL,
    document_id INTEGER REFERENCES project_documents (id),
    external_type VARCHAR(40),
    external_id VARCHAR(128),
    asset_revision VARCHAR(40),
    checksum VARCHAR(64),
    confidentiality VARCHAR(24),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_ama_version_type
    ON ai_module_assets (module_version_id, asset_type);
CREATE INDEX IF NOT EXISTS ix_ama_tenant_doc ON ai_module_assets (tenant_id, document_id);

CREATE TABLE IF NOT EXISTS ai_module_candidates (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants (id),
    job_id VARCHAR(64) NOT NULL,
    candidate_json JSONB,
    source_projects_json JSONB,
    source_bom_items_json JSONB,
    support_count INTEGER NOT NULL DEFAULT 0,
    similarity NUMERIC(8, 4),
    status VARCHAR(24) NOT NULL DEFAULT 'PENDING',
    target_module_id INTEGER REFERENCES ai_standard_modules (id),
    reviewed_by INTEGER REFERENCES users (id),
    reviewed_at TIMESTAMP,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_amc_tenant_status ON ai_module_candidates (tenant_id, status);
CREATE INDEX IF NOT EXISTS ix_amc_job ON ai_module_candidates (tenant_id, job_id);

CREATE TABLE IF NOT EXISTS module_usages (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants (id),
    flow_id INTEGER,
    project_id INTEGER REFERENCES projects (id),
    machine_id INTEGER REFERENCES machines (id),
    station_code VARCHAR(40),
    module_id INTEGER REFERENCES ai_standard_modules (id),
    module_version_id INTEGER REFERENCES ai_module_versions (id),
    version_label VARCHAR(40),
    quantity NUMERIC(14, 4),
    parameters_json JSONB,
    decision VARCHAR(40),
    nonreuse_reason TEXT,
    candidate_for_library BOOLEAN NOT NULL DEFAULT FALSE,
    delta_json JSONB,
    snapshot_json JSONB,
    risk_ack_json JSONB,
    status VARCHAR(24),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_mu_tenant_project ON module_usages (tenant_id, project_id);
CREATE INDEX IF NOT EXISTS ix_mu_tenant_module ON module_usages (tenant_id, module_id);
CREATE INDEX IF NOT EXISTS ix_mu_machine ON module_usages (machine_id);

CREATE TABLE IF NOT EXISTS module_usage_history_items (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants (id),
    module_usage_id INTEGER NOT NULL REFERENCES module_usages (id),
    bom_item_id INTEGER REFERENCES bom_items (id),
    baseline_item_id INTEGER REFERENCES bom_baseline_items (id),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_muhi_usage ON module_usage_history_items (module_usage_id);
CREATE INDEX IF NOT EXISTS ix_muhi_bom ON module_usage_history_items (bom_item_id);

CREATE TABLE IF NOT EXISTS module_issue_links (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants (id),
    source_type VARCHAR(24) NOT NULL,
    source_id INTEGER NOT NULL,
    module_id INTEGER REFERENCES ai_standard_modules (id),
    module_version_id INTEGER REFERENCES ai_module_versions (id),
    module_usage_id INTEGER REFERENCES module_usages (id),
    cause_code VARCHAR(40),
    severity VARCHAR(20),
    conditions_json JSONB,
    symptom TEXT,
    prevention TEXT,
    fixed_in_version_id INTEGER REFERENCES ai_module_versions (id),
    pitfall_id INTEGER REFERENCES pitfalls (id),
    status VARCHAR(24),
    verified_by INTEGER REFERENCES users (id),
    verified_at TIMESTAMP,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_mil_tenant_source_ver UNIQUE (tenant_id, source_type, source_id, module_version_id)
);
CREATE INDEX IF NOT EXISTS ix_mil_tenant_module ON module_issue_links (tenant_id, module_id);
CREATE INDEX IF NOT EXISTS ix_mil_source ON module_issue_links (source_type, source_id);

CREATE TABLE IF NOT EXISTS module_cost_allocations (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants (id),
    issue_link_id INTEGER NOT NULL REFERENCES module_issue_links (id),
    cost_source_type VARCHAR(40) NOT NULL,
    cost_source_id INTEGER NOT NULL,
    canonical_cost_key VARCHAR(80) NOT NULL,
    ratio NUMERIC(8, 4),
    amount NUMERIC(14, 2),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_mca_issue_key UNIQUE (tenant_id, issue_link_id, canonical_cost_key)
);
CREATE INDEX IF NOT EXISTS ix_mca_cost_source
    ON module_cost_allocations (tenant_id, cost_source_type, cost_source_id);

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'standard_module:read','查看标准模块库','STANDARD_MODULE','VIEW','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='standard_module:read');
INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'standard_module:write','维护标准模块库','STANDARD_MODULE','EDIT','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='standard_module:write');
INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'standard_module:review','评审标准模块版本','STANDARD_MODULE','APPROVE','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='standard_module:review');
INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'standard_module:publish','发布标准模块版本','STANDARD_MODULE','PUBLISH','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='standard_module:publish');

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE lower(r.role_code) IN ('admin','gm','pm','pmo_director','pmo_dir','engineer','me','ee','sw')
  AND p.perm_code IN ('standard_module:read','standard_module:write')
  AND NOT EXISTS(
    SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id
  );

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE lower(r.role_code) IN ('admin','gm','pm','pmo_director','pmo_dir')
  AND p.perm_code IN ('standard_module:review','standard_module:publish')
  AND NOT EXISTS(
    SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id
  );