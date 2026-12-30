-- 标准模块库 Phase 1（SQLite）：扩展 ai_standard_modules + 新表 + 权限种子

-- 扩展既有 ai_standard_modules
ALTER TABLE ai_standard_modules ADD COLUMN tenant_id INTEGER REFERENCES tenants (id);
ALTER TABLE ai_standard_modules ADD COLUMN module_code VARCHAR(40);
ALTER TABLE ai_standard_modules ADD COLUMN owner_id INTEGER REFERENCES users (id);
ALTER TABLE ai_standard_modules ADD COLUMN owner_dept_id INTEGER REFERENCES departments (id);
ALTER TABLE ai_standard_modules ADD COLUMN current_version_id INTEGER;
ALTER TABLE ai_standard_modules ADD COLUMN replacement_module_id INTEGER REFERENCES ai_standard_modules (id);
ALTER TABLE ai_standard_modules ADD COLUMN usage_count INTEGER NOT NULL DEFAULT 0;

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
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL,
    module_id INTEGER NOT NULL,
    version VARCHAR(20) NOT NULL,
    status VARCHAR(24) NOT NULL DEFAULT 'DRAFT',
    submitted_at DATETIME,
    submitted_by INTEGER,
    interface_spec_json JSON,
    parameters_json JSON,
    conditions_json JSON,
    labor_json JSON,
    acceptance_json JSON,
    child_versions_json JSON,
    cost_snapshot_json JSON,
    change_note TEXT,
    source_project_id INTEGER,
    contributors_json JSON,
    approved_by INTEGER,
    approved_at DATETIME,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    FOREIGN KEY(tenant_id) REFERENCES tenants (id),
    FOREIGN KEY(module_id) REFERENCES ai_standard_modules (id),
    FOREIGN KEY(submitted_by) REFERENCES users (id),
    FOREIGN KEY(source_project_id) REFERENCES projects (id),
    FOREIGN KEY(approved_by) REFERENCES users (id)
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_amv_tenant_mod_ver
    ON ai_module_versions (tenant_id, module_id, version);
CREATE INDEX IF NOT EXISTS ix_amv_tenant_status ON ai_module_versions (tenant_id, status);
CREATE INDEX IF NOT EXISTS ix_amv_module ON ai_module_versions (module_id);

CREATE TABLE IF NOT EXISTS ai_module_bom_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL,
    module_version_id INTEGER NOT NULL,
    line_no INTEGER NOT NULL,
    parent_line_no INTEGER,
    material_id INTEGER,
    material_code VARCHAR(64),
    quantity NUMERIC(14, 4),
    quantity_param VARCHAR(64),
    unit VARCHAR(20),
    cost_category VARCHAR(40),
    is_optional INTEGER NOT NULL DEFAULT 0,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    FOREIGN KEY(tenant_id) REFERENCES tenants (id),
    FOREIGN KEY(module_version_id) REFERENCES ai_module_versions (id),
    FOREIGN KEY(material_id) REFERENCES materials (id)
);
CREATE INDEX IF NOT EXISTS ix_ambi_version_line
    ON ai_module_bom_items (module_version_id, line_no);
CREATE INDEX IF NOT EXISTS ix_ambi_tenant_material
    ON ai_module_bom_items (tenant_id, material_id);

CREATE TABLE IF NOT EXISTS ai_module_avl_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL,
    module_bom_item_id INTEGER NOT NULL,
    material_id INTEGER,
    brand VARCHAR(100),
    supplier_avl_entry_id INTEGER,
    priority INTEGER NOT NULL DEFAULT 1,
    valid_from DATE,
    valid_to DATE,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    FOREIGN KEY(tenant_id) REFERENCES tenants (id),
    FOREIGN KEY(module_bom_item_id) REFERENCES ai_module_bom_items (id),
    FOREIGN KEY(material_id) REFERENCES materials (id),
    FOREIGN KEY(supplier_avl_entry_id) REFERENCES supplier_avl_entries (id)
);
CREATE INDEX IF NOT EXISTS ix_amai_bom_item ON ai_module_avl_items (module_bom_item_id);
CREATE INDEX IF NOT EXISTS ix_amai_tenant_priority ON ai_module_avl_items (tenant_id, priority);

CREATE TABLE IF NOT EXISTS ai_module_assets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL,
    module_version_id INTEGER NOT NULL,
    asset_type VARCHAR(40) NOT NULL,
    document_id INTEGER,
    external_type VARCHAR(40),
    external_id VARCHAR(128),
    asset_revision VARCHAR(40),
    checksum VARCHAR(64),
    confidentiality VARCHAR(24),
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    FOREIGN KEY(tenant_id) REFERENCES tenants (id),
    FOREIGN KEY(module_version_id) REFERENCES ai_module_versions (id),
    FOREIGN KEY(document_id) REFERENCES project_documents (id)
);
CREATE INDEX IF NOT EXISTS ix_ama_version_type
    ON ai_module_assets (module_version_id, asset_type);
CREATE INDEX IF NOT EXISTS ix_ama_tenant_doc ON ai_module_assets (tenant_id, document_id);

CREATE TABLE IF NOT EXISTS ai_module_candidates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL,
    job_id VARCHAR(64) NOT NULL,
    candidate_json JSON,
    source_projects_json JSON,
    source_bom_items_json JSON,
    support_count INTEGER NOT NULL DEFAULT 0,
    similarity NUMERIC(8, 4),
    status VARCHAR(24) NOT NULL DEFAULT 'PENDING',
    target_module_id INTEGER,
    reviewed_by INTEGER,
    reviewed_at DATETIME,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    FOREIGN KEY(tenant_id) REFERENCES tenants (id),
    FOREIGN KEY(target_module_id) REFERENCES ai_standard_modules (id),
    FOREIGN KEY(reviewed_by) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS ix_amc_tenant_status ON ai_module_candidates (tenant_id, status);
CREATE INDEX IF NOT EXISTS ix_amc_job ON ai_module_candidates (tenant_id, job_id);

CREATE TABLE IF NOT EXISTS module_usages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL,
    flow_id INTEGER,
    project_id INTEGER,
    machine_id INTEGER,
    station_code VARCHAR(40),
    module_id INTEGER,
    module_version_id INTEGER,
    version_label VARCHAR(40),
    quantity NUMERIC(14, 4),
    parameters_json JSON,
    decision VARCHAR(40),
    nonreuse_reason TEXT,
    candidate_for_library INTEGER NOT NULL DEFAULT 0,
    delta_json JSON,
    snapshot_json JSON,
    risk_ack_json JSON,
    status VARCHAR(24),
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    FOREIGN KEY(tenant_id) REFERENCES tenants (id),
    FOREIGN KEY(project_id) REFERENCES projects (id),
    FOREIGN KEY(machine_id) REFERENCES machines (id),
    FOREIGN KEY(module_id) REFERENCES ai_standard_modules (id),
    FOREIGN KEY(module_version_id) REFERENCES ai_module_versions (id)
);
CREATE INDEX IF NOT EXISTS ix_mu_tenant_project ON module_usages (tenant_id, project_id);
CREATE INDEX IF NOT EXISTS ix_mu_tenant_module ON module_usages (tenant_id, module_id);
CREATE INDEX IF NOT EXISTS ix_mu_machine ON module_usages (machine_id);

CREATE TABLE IF NOT EXISTS module_usage_history_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL,
    module_usage_id INTEGER NOT NULL,
    bom_item_id INTEGER,
    baseline_item_id INTEGER,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    FOREIGN KEY(tenant_id) REFERENCES tenants (id),
    FOREIGN KEY(module_usage_id) REFERENCES module_usages (id),
    FOREIGN KEY(bom_item_id) REFERENCES bom_items (id),
    FOREIGN KEY(baseline_item_id) REFERENCES bom_baseline_items (id)
);
CREATE INDEX IF NOT EXISTS ix_muhi_usage ON module_usage_history_items (module_usage_id);
CREATE INDEX IF NOT EXISTS ix_muhi_bom ON module_usage_history_items (bom_item_id);

CREATE TABLE IF NOT EXISTS module_issue_links (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL,
    source_type VARCHAR(24) NOT NULL,
    source_id INTEGER NOT NULL,
    module_id INTEGER,
    module_version_id INTEGER,
    module_usage_id INTEGER,
    cause_code VARCHAR(40),
    severity VARCHAR(20),
    conditions_json JSON,
    symptom TEXT,
    prevention TEXT,
    fixed_in_version_id INTEGER,
    pitfall_id INTEGER,
    status VARCHAR(24),
    verified_by INTEGER,
    verified_at DATETIME,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    FOREIGN KEY(tenant_id) REFERENCES tenants (id),
    FOREIGN KEY(module_id) REFERENCES ai_standard_modules (id),
    FOREIGN KEY(module_version_id) REFERENCES ai_module_versions (id),
    FOREIGN KEY(module_usage_id) REFERENCES module_usages (id),
    FOREIGN KEY(fixed_in_version_id) REFERENCES ai_module_versions (id),
    FOREIGN KEY(pitfall_id) REFERENCES pitfalls (id),
    FOREIGN KEY(verified_by) REFERENCES users (id)
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_mil_tenant_source_ver
    ON module_issue_links (tenant_id, source_type, source_id, module_version_id);
CREATE INDEX IF NOT EXISTS ix_mil_tenant_module ON module_issue_links (tenant_id, module_id);
CREATE INDEX IF NOT EXISTS ix_mil_source ON module_issue_links (source_type, source_id);

CREATE TABLE IF NOT EXISTS module_cost_allocations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL,
    issue_link_id INTEGER NOT NULL,
    cost_source_type VARCHAR(40) NOT NULL,
    cost_source_id INTEGER NOT NULL,
    canonical_cost_key VARCHAR(80) NOT NULL,
    ratio NUMERIC(8, 4),
    amount NUMERIC(14, 2),
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    FOREIGN KEY(tenant_id) REFERENCES tenants (id),
    FOREIGN KEY(issue_link_id) REFERENCES module_issue_links (id)
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_mca_issue_key
    ON module_cost_allocations (tenant_id, issue_link_id, canonical_cost_key);
CREATE INDEX IF NOT EXISTS ix_mca_cost_source
    ON module_cost_allocations (tenant_id, cost_source_type, cost_source_id);

-- FK ai_standard_modules.current_version_id -> ai_module_versions（表已创建后）
-- SQLite 无法 ALTER ADD FK；运行时由 ORM/SQLAlchemy use_alter 处理

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'standard_module:read','查看标准模块库','STANDARD_MODULE','VIEW',1,0,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='standard_module:read');
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'standard_module:write','维护标准模块库','STANDARD_MODULE','EDIT',1,0,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='standard_module:write');
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'standard_module:review','评审标准模块版本','STANDARD_MODULE','APPROVE',1,0,datetime('now'),datetime('now')
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='standard_module:review');
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'standard_module:publish','发布标准模块版本','STANDARD_MODULE','PUBLISH',1,0,datetime('now'),datetime('now')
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