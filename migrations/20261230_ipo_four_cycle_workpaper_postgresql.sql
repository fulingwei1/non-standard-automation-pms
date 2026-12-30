-- IPO 四大循环迎检底稿包 + 发行人整改台账（PostgreSQL）

CREATE TABLE IF NOT EXISTS ipo_workpaper_packages (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants(id),
    package_no VARCHAR(40) NOT NULL,
    report_period VARCHAR(20) NOT NULL,
    period_start DATE NOT NULL,
    period_end DATE NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'READY',
    cycle_summary_json TEXT NOT NULL DEFAULT '{}',
    redlight_count INTEGER NOT NULL DEFAULT 0,
    file_name VARCHAR(200),
    file_size INTEGER,
    checksum_sha256 VARCHAR(64),
    generated_by INTEGER NOT NULL REFERENCES users(id),
    generated_at TIMESTAMP,
    error_message TEXT,
    remark TEXT,
    created_at TIMESTAMP,
    updated_at TIMESTAMP,
    CONSTRAINT uq_ipo_workpaper_pkg_tenant_no UNIQUE (tenant_id, package_no)
);
CREATE INDEX IF NOT EXISTS idx_ipo_workpaper_pkg_tenant_period
    ON ipo_workpaper_packages(tenant_id, report_period);
CREATE INDEX IF NOT EXISTS idx_ipo_workpaper_pkg_tenant_status
    ON ipo_workpaper_packages(tenant_id, status);

CREATE TABLE IF NOT EXISTS ipo_compliance_findings (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants(id),
    package_id INTEGER REFERENCES ipo_workpaper_packages(id),
    finding_no VARCHAR(40) NOT NULL,
    cycle_key VARCHAR(20) NOT NULL,
    anomaly_type VARCHAR(40) NOT NULL,
    severity VARCHAR(20) NOT NULL DEFAULT 'RED',
    project_id INTEGER REFERENCES projects(id),
    related_project_id INTEGER REFERENCES projects(id),
    title VARCHAR(200) NOT NULL,
    detail_json TEXT NOT NULL DEFAULT '{}',
    status VARCHAR(20) NOT NULL DEFAULT 'OPEN',
    owner_id INTEGER REFERENCES users(id),
    due_date DATE,
    evidence_note TEXT,
    evidence_file_path VARCHAR(500),
    reviewed_by INTEGER REFERENCES users(id),
    reviewed_at TIMESTAMP,
    review_note TEXT,
    amount_impact NUMERIC(14, 2),
    created_at TIMESTAMP,
    updated_at TIMESTAMP,
    CONSTRAINT uq_ipo_compliance_finding_tenant_no UNIQUE (tenant_id, finding_no)
);
CREATE INDEX IF NOT EXISTS idx_ipo_finding_tenant_status
    ON ipo_compliance_findings(tenant_id, status);
CREATE INDEX IF NOT EXISTS idx_ipo_finding_tenant_cycle
    ON ipo_compliance_findings(tenant_id, cycle_key);
CREATE INDEX IF NOT EXISTS idx_ipo_finding_tenant_type
    ON ipo_compliance_findings(tenant_id, anomaly_type);
CREATE INDEX IF NOT EXISTS idx_ipo_finding_tenant_project
    ON ipo_compliance_findings(tenant_id, project_id);

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'finance:ipo_workpaper:read','查看IPO四大循环迎检底稿','FINANCE','READ','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='finance:ipo_workpaper:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'finance:ipo_workpaper:write','管理IPO合规整改台账','FINANCE','EDIT','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='finance:ipo_workpaper:write');

INSERT INTO api_permissions(perm_code,perm_name,module,action,permission_type,is_active,is_system,created_at,updated_at)
SELECT 'finance:ipo_workpaper:export','导出IPO四大循环迎检底稿包','FINANCE','EXPORT','API',TRUE,FALSE,NOW(),NOW()
WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='finance:ipo_workpaper:export');

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE r.role_code IN ('admin','gm','finance_mgr','ADMIN','GM','FINANCE','FINANCE_MANAGER','FI')
  AND p.perm_code IN (
    'finance:ipo_workpaper:read','finance:ipo_workpaper:write','finance:ipo_workpaper:export'
  )
  AND NOT EXISTS(SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id);
