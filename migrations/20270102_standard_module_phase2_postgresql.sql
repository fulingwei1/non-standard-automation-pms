-- 标准模块库 Phase 2（PostgreSQL）：配置器基线 / 复用门禁 / override + 权限种子

CREATE TABLE IF NOT EXISTS module_reuse_gate_settings (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL UNIQUE REFERENCES tenants (id),
    enabled BOOLEAN NOT NULL DEFAULT FALSE,
    station_threshold_pct NUMERIC(5, 2) NOT NULL DEFAULT 40,
    amount_threshold_pct NUMERIC(5, 2) NOT NULL DEFAULT 40,
    require_reason_for_custom_new BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS module_selection_baselines (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants (id),
    flow_id INTEGER NOT NULL,
    project_id INTEGER REFERENCES projects (id),
    status VARCHAR(24) NOT NULL DEFAULT 'ACTIVE',
    snapshot_json JSONB,
    reuse_rate_station NUMERIC(8, 4),
    reuse_rate_amount NUMERIC(8, 4),
    total_cost NUMERIC(14, 2),
    max_lead_days INTEGER,
    pending_quote_count INTEGER,
    frozen_by INTEGER REFERENCES users (id),
    frozen_at TIMESTAMP,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_msb_tenant_flow_status
    ON module_selection_baselines (tenant_id, flow_id, status);

CREATE TABLE IF NOT EXISTS module_reuse_override_requests (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants (id),
    project_id INTEGER NOT NULL REFERENCES projects (id),
    bom_id INTEGER,
    machine_id INTEGER REFERENCES machines (id),
    status VARCHAR(24) NOT NULL DEFAULT 'DRAFT',
    reuse_rate_station NUMERIC(8, 4),
    reuse_rate_amount NUMERIC(8, 4),
    threshold_station NUMERIC(5, 2),
    threshold_amount NUMERIC(5, 2),
    custom_new_count INTEGER,
    technical_reason TEXT NOT NULL,
    approval_instance_id INTEGER REFERENCES approval_instances (id),
    submitted_by INTEGER REFERENCES users (id),
    submitted_at TIMESTAMP,
    decided_by INTEGER REFERENCES users (id),
    decided_at TIMESTAMP,
    gate_snapshot_json JSONB,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_mror_tenant_project
    ON module_reuse_override_requests (tenant_id, project_id);
CREATE INDEX IF NOT EXISTS ix_mror_tenant_status
    ON module_reuse_override_requests (tenant_id, status);

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'presale_configurator:read','查看售前模块配置器','STANDARD_MODULE','VIEW','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='presale_configurator:read');
INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'presale_configurator:write','维护售前模块配置器','STANDARD_MODULE','EDIT','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='presale_configurator:write');
INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'standard_module:reuse_override','模块复用率放行审批','STANDARD_MODULE','APPROVE','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='standard_module:reuse_override');

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE lower(r.role_code) IN ('admin','gm','pm','pmo_director','pmo_dir','engineer','me','ee','sw')
  AND p.perm_code IN ('presale_configurator:read','presale_configurator:write')
  AND NOT EXISTS(
    SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id
  );

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE lower(r.role_code) IN ('admin','gm','pmo_director','pmo_dir')
  AND p.perm_code IN ('standard_module:reuse_override')
  AND NOT EXISTS(
    SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id
  );