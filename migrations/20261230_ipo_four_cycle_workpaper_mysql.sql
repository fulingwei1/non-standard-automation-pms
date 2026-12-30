-- IPO 四大循环迎检底稿包 + 发行人整改台账（MySQL）

CREATE TABLE IF NOT EXISTS ipo_workpaper_packages (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NOT NULL,
    package_no VARCHAR(40) NOT NULL,
    report_period VARCHAR(20) NOT NULL,
    period_start DATE NOT NULL,
    period_end DATE NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'READY',
    cycle_summary_json TEXT NOT NULL,
    redlight_count INT NOT NULL DEFAULT 0,
    file_name VARCHAR(200) NULL,
    file_size INT NULL,
    checksum_sha256 VARCHAR(64) NULL,
    generated_by INT NOT NULL,
    generated_at DATETIME NULL,
    error_message TEXT NULL,
    remark TEXT NULL,
    created_at DATETIME NULL,
    updated_at DATETIME NULL,
    UNIQUE KEY uq_ipo_workpaper_pkg_tenant_no (tenant_id, package_no),
    KEY idx_ipo_workpaper_pkg_tenant_period (tenant_id, report_period),
    KEY idx_ipo_workpaper_pkg_tenant_status (tenant_id, status),
    CONSTRAINT fk_ipo_wp_pkg_tenant FOREIGN KEY (tenant_id) REFERENCES tenants(id),
    CONSTRAINT fk_ipo_wp_pkg_user FOREIGN KEY (generated_by) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='IPO四大循环迎检底稿包';

CREATE TABLE IF NOT EXISTS ipo_compliance_findings (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NOT NULL,
    package_id INT NULL,
    finding_no VARCHAR(40) NOT NULL,
    cycle_key VARCHAR(20) NOT NULL,
    anomaly_type VARCHAR(40) NOT NULL,
    severity VARCHAR(20) NOT NULL DEFAULT 'RED',
    project_id INT NULL,
    related_project_id INT NULL,
    title VARCHAR(200) NOT NULL,
    detail_json TEXT NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'OPEN',
    owner_id INT NULL,
    due_date DATE NULL,
    evidence_note TEXT NULL,
    evidence_file_path VARCHAR(500) NULL,
    reviewed_by INT NULL,
    reviewed_at DATETIME NULL,
    review_note TEXT NULL,
    amount_impact DECIMAL(14, 2) NULL,
    created_at DATETIME NULL,
    updated_at DATETIME NULL,
    UNIQUE KEY uq_ipo_compliance_finding_tenant_no (tenant_id, finding_no),
    KEY idx_ipo_finding_tenant_status (tenant_id, status),
    KEY idx_ipo_finding_tenant_cycle (tenant_id, cycle_key),
    KEY idx_ipo_finding_tenant_type (tenant_id, anomaly_type),
    KEY idx_ipo_finding_tenant_project (tenant_id, project_id),
    CONSTRAINT fk_ipo_finding_tenant FOREIGN KEY (tenant_id) REFERENCES tenants(id),
    CONSTRAINT fk_ipo_finding_pkg FOREIGN KEY (package_id) REFERENCES ipo_workpaper_packages(id),
    CONSTRAINT fk_ipo_finding_project FOREIGN KEY (project_id) REFERENCES projects(id),
    CONSTRAINT fk_ipo_finding_related FOREIGN KEY (related_project_id) REFERENCES projects(id),
    CONSTRAINT fk_ipo_finding_owner FOREIGN KEY (owner_id) REFERENCES users(id),
    CONSTRAINT fk_ipo_finding_reviewer FOREIGN KEY (reviewed_by) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='IPO发行人合规整改台账';

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'finance:ipo_workpaper:read','查看IPO四大循环迎检底稿','FINANCE','READ',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='finance:ipo_workpaper:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'finance:ipo_workpaper:write','管理IPO合规整改台账','FINANCE','EDIT',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='finance:ipo_workpaper:write');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'finance:ipo_workpaper:export','导出IPO四大循环迎检底稿包','FINANCE','EXPORT',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='finance:ipo_workpaper:export');

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE r.role_code IN ('admin','gm','finance_mgr','ADMIN','GM','FINANCE','FINANCE_MANAGER','FI')
  AND p.perm_code IN (
    'finance:ipo_workpaper:read','finance:ipo_workpaper:write','finance:ipo_workpaper:export'
  )
  AND NOT EXISTS(SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id);
