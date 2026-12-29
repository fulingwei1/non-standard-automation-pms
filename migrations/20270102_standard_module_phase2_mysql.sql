-- 标准模块库 Phase 2（MySQL）：配置器基线 / 复用门禁 / override + 权限种子

CREATE TABLE IF NOT EXISTS module_reuse_gate_settings (
    id INTEGER NOT NULL AUTO_INCREMENT,
    tenant_id INTEGER NOT NULL COMMENT '租户ID',
    enabled TINYINT(1) NOT NULL DEFAULT 0 COMMENT '是否启用门禁',
    station_threshold_pct DECIMAL(5,2) NOT NULL DEFAULT 40 COMMENT '工位复用率阈值(%)',
    amount_threshold_pct DECIMAL(5,2) NOT NULL DEFAULT 40 COMMENT '金额复用率阈值(%)',
    require_reason_for_custom_new TINYINT(1) NOT NULL DEFAULT 1 COMMENT '全新定制是否必须填原因',
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_mrg_tenant (tenant_id),
    CONSTRAINT fk_mrg_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS module_selection_baselines (
    id INTEGER NOT NULL AUTO_INCREMENT,
    tenant_id INTEGER NOT NULL COMMENT '租户ID',
    flow_id INTEGER NOT NULL COMMENT '售前流程ID',
    project_id INTEGER NULL COMMENT '关联项目',
    status VARCHAR(24) NOT NULL DEFAULT 'ACTIVE' COMMENT 'ACTIVE/SUPERSEDED',
    snapshot_json JSON NULL COMMENT '工位+模块版本+成本快照',
    reuse_rate_station DECIMAL(8,4) NULL COMMENT '工位复用率',
    reuse_rate_amount DECIMAL(8,4) NULL COMMENT '金额复用率',
    total_cost DECIMAL(14,2) NULL COMMENT '估算总成本',
    max_lead_days INTEGER NULL COMMENT '最大交期天数',
    pending_quote_count INTEGER NULL COMMENT '待询价行数',
    frozen_by INTEGER NULL COMMENT '冻结人',
    frozen_at DATETIME NULL COMMENT '冻结时间',
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    KEY ix_msb_tenant_flow_status (tenant_id, flow_id, status),
    CONSTRAINT fk_msb_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
    CONSTRAINT fk_msb_project FOREIGN KEY (project_id) REFERENCES projects (id),
    CONSTRAINT fk_msb_frozen_by FOREIGN KEY (frozen_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS module_reuse_override_requests (
    id INTEGER NOT NULL AUTO_INCREMENT,
    tenant_id INTEGER NOT NULL COMMENT '租户ID',
    project_id INTEGER NOT NULL COMMENT '项目ID',
    bom_id INTEGER NULL COMMENT 'BOM头ID',
    machine_id INTEGER NULL COMMENT '机台ID',
    status VARCHAR(24) NOT NULL DEFAULT 'DRAFT' COMMENT '审批状态',
    reuse_rate_station DECIMAL(8,4) NULL COMMENT '提交时工位复用率',
    reuse_rate_amount DECIMAL(8,4) NULL COMMENT '提交时金额复用率',
    threshold_station DECIMAL(5,2) NULL COMMENT '工位阈值快照',
    threshold_amount DECIMAL(5,2) NULL COMMENT '金额阈值快照',
    custom_new_count INTEGER NULL COMMENT '全新定制工位数',
    technical_reason TEXT NOT NULL COMMENT '技术原因说明',
    approval_instance_id INTEGER NULL COMMENT '审批实例ID',
    submitted_by INTEGER NULL COMMENT '提交人',
    submitted_at DATETIME NULL COMMENT '提交时间',
    decided_by INTEGER NULL COMMENT '决裁人',
    decided_at DATETIME NULL COMMENT '决裁时间',
    gate_snapshot_json JSON NULL COMMENT '门禁计算快照',
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    KEY ix_mror_tenant_project (tenant_id, project_id),
    KEY ix_mror_tenant_status (tenant_id, status),
    CONSTRAINT fk_mror_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
    CONSTRAINT fk_mror_project FOREIGN KEY (project_id) REFERENCES projects (id),
    CONSTRAINT fk_mror_machine FOREIGN KEY (machine_id) REFERENCES machines (id),
    CONSTRAINT fk_mror_approval FOREIGN KEY (approval_instance_id) REFERENCES approval_instances (id),
    CONSTRAINT fk_mror_submitted_by FOREIGN KEY (submitted_by) REFERENCES users (id),
    CONSTRAINT fk_mror_decided_by FOREIGN KEY (decided_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'presale_configurator:read','查看售前模块配置器','STANDARD_MODULE','VIEW',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='presale_configurator:read');
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'presale_configurator:write','维护售前模块配置器','STANDARD_MODULE','EDIT',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='presale_configurator:write');
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'standard_module:reuse_override','模块复用率放行审批','STANDARD_MODULE','APPROVE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='standard_module:reuse_override');

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE LOWER(r.role_code) IN ('admin','gm','pm','pmo_director','pmo_dir','engineer','me','ee','sw')
  AND p.perm_code IN ('presale_configurator:read','presale_configurator:write')
  AND NOT EXISTS(
    SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id
  );

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE LOWER(r.role_code) IN ('admin','gm','pmo_director','pmo_dir')
  AND p.perm_code IN ('standard_module:reuse_override')
  AND NOT EXISTS(
    SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id
  );