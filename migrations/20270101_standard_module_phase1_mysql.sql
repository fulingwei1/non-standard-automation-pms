-- 标准模块库 Phase 1（MySQL）：扩展 ai_standard_modules + 新表 + 权限种子

ALTER TABLE ai_standard_modules ADD COLUMN tenant_id INTEGER NULL COMMENT '租户ID';
ALTER TABLE ai_standard_modules ADD COLUMN module_code VARCHAR(40) NULL COMMENT '模块编码';
ALTER TABLE ai_standard_modules ADD COLUMN owner_id INTEGER NULL COMMENT '负责人';
ALTER TABLE ai_standard_modules ADD COLUMN owner_dept_id INTEGER NULL COMMENT '负责部门';
ALTER TABLE ai_standard_modules ADD COLUMN current_version_id INTEGER NULL COMMENT '当前推荐版本';
ALTER TABLE ai_standard_modules ADD COLUMN replacement_module_id INTEGER NULL COMMENT '替代模块';
ALTER TABLE ai_standard_modules ADD COLUMN usage_count INTEGER NOT NULL DEFAULT 0 COMMENT '引用次数';

UPDATE ai_standard_modules
SET tenant_id = (SELECT id FROM tenants ORDER BY id LIMIT 1)
WHERE tenant_id IS NULL;
UPDATE ai_standard_modules SET tenant_id = 1 WHERE tenant_id IS NULL;

UPDATE ai_standard_modules SET category = '机械' WHERE category = '结构';
UPDATE ai_standard_modules SET category = '上位机' WHERE category = '软件';

DROP INDEX idx_ai_module_name ON ai_standard_modules;
CREATE UNIQUE INDEX idx_ai_module_tenant_name ON ai_standard_modules (tenant_id, module_name);
CREATE UNIQUE INDEX idx_ai_module_tenant_code ON ai_standard_modules (tenant_id, module_code);
CREATE INDEX ix_asm_tenant_category ON ai_standard_modules (tenant_id, category);
CREATE INDEX ix_asm_tenant_owner ON ai_standard_modules (tenant_id, owner_id);

ALTER TABLE ai_standard_modules
    ADD CONSTRAINT fk_asm_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
    ADD CONSTRAINT fk_asm_owner FOREIGN KEY (owner_id) REFERENCES users (id),
    ADD CONSTRAINT fk_asm_owner_dept FOREIGN KEY (owner_dept_id) REFERENCES departments (id),
    ADD CONSTRAINT fk_asm_replacement FOREIGN KEY (replacement_module_id) REFERENCES ai_standard_modules (id);

CREATE TABLE IF NOT EXISTS ai_module_versions (
    id INTEGER NOT NULL AUTO_INCREMENT,
    tenant_id INTEGER NOT NULL COMMENT '租户ID',
    module_id INTEGER NOT NULL COMMENT '模块ID',
    version VARCHAR(20) NOT NULL COMMENT '版本号',
    status VARCHAR(24) NOT NULL DEFAULT 'DRAFT' COMMENT '版本状态',
    submitted_at DATETIME NULL COMMENT '提交时间',
    submitted_by INTEGER NULL COMMENT '提交人',
    interface_spec_json JSON NULL COMMENT '接口规格',
    parameters_json JSON NULL COMMENT '参数定义',
    conditions_json JSON NULL COMMENT '适用条件',
    labor_json JSON NULL COMMENT '工时拆解',
    acceptance_json JSON NULL COMMENT '验收标准',
    child_versions_json JSON NULL COMMENT '子模块版本',
    cost_snapshot_json JSON NULL COMMENT '成本快照',
    change_note TEXT NULL COMMENT '变更说明',
    source_project_id INTEGER NULL COMMENT '来源项目',
    contributors_json JSON NULL COMMENT '贡献者',
    approved_by INTEGER NULL COMMENT '核准人',
    approved_at DATETIME NULL COMMENT '核准时间',
    created_at DATETIME NOT NULL COMMENT '创建时间',
    updated_at DATETIME NOT NULL COMMENT '更新时间',
    PRIMARY KEY (id),
    CONSTRAINT uq_amv_tenant_mod_ver UNIQUE (tenant_id, module_id, version),
    KEY ix_amv_tenant_status (tenant_id, status),
    KEY ix_amv_module (module_id),
    FOREIGN KEY(tenant_id) REFERENCES tenants (id),
    FOREIGN KEY(module_id) REFERENCES ai_standard_modules (id),
    FOREIGN KEY(submitted_by) REFERENCES users (id),
    FOREIGN KEY(source_project_id) REFERENCES projects (id),
    FOREIGN KEY(approved_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

ALTER TABLE ai_standard_modules
    ADD CONSTRAINT fk_asm_current_version FOREIGN KEY (current_version_id) REFERENCES ai_module_versions (id);

CREATE TABLE IF NOT EXISTS ai_module_bom_items (
    id INTEGER NOT NULL AUTO_INCREMENT,
    tenant_id INTEGER NOT NULL COMMENT '租户ID',
    module_version_id INTEGER NOT NULL COMMENT '模块版本ID',
    line_no INTEGER NOT NULL COMMENT '行号',
    parent_line_no INTEGER NULL COMMENT '父行号',
    material_id INTEGER NULL COMMENT '物料ID',
    material_code VARCHAR(64) NULL COMMENT '物料编码',
    quantity DECIMAL(14,4) NULL COMMENT '数量',
    quantity_param VARCHAR(64) NULL COMMENT '数量参数',
    unit VARCHAR(20) NULL COMMENT '单位',
    cost_category VARCHAR(40) NULL COMMENT '成本类别',
    is_optional TINYINT(1) NOT NULL DEFAULT 0 COMMENT '是否可选',
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    KEY ix_ambi_version_line (module_version_id, line_no),
    KEY ix_ambi_tenant_material (tenant_id, material_id),
    FOREIGN KEY(tenant_id) REFERENCES tenants (id),
    FOREIGN KEY(module_version_id) REFERENCES ai_module_versions (id),
    FOREIGN KEY(material_id) REFERENCES materials (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS ai_module_avl_items (
    id INTEGER NOT NULL AUTO_INCREMENT,
    tenant_id INTEGER NOT NULL COMMENT '租户ID',
    module_bom_item_id INTEGER NOT NULL COMMENT 'BOM行ID',
    material_id INTEGER NULL COMMENT '物料ID',
    brand VARCHAR(100) NULL COMMENT '品牌',
    supplier_avl_entry_id INTEGER NULL COMMENT 'AVL条目',
    priority INTEGER NOT NULL DEFAULT 1 COMMENT '优先级',
    valid_from DATE NULL COMMENT '生效日',
    valid_to DATE NULL COMMENT '失效日',
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    KEY ix_amai_bom_item (module_bom_item_id),
    KEY ix_amai_tenant_priority (tenant_id, priority),
    FOREIGN KEY(tenant_id) REFERENCES tenants (id),
    FOREIGN KEY(module_bom_item_id) REFERENCES ai_module_bom_items (id),
    FOREIGN KEY(material_id) REFERENCES materials (id),
    FOREIGN KEY(supplier_avl_entry_id) REFERENCES supplier_avl_entries (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS ai_module_assets (
    id INTEGER NOT NULL AUTO_INCREMENT,
    tenant_id INTEGER NOT NULL COMMENT '租户ID',
    module_version_id INTEGER NOT NULL COMMENT '模块版本ID',
    asset_type VARCHAR(40) NOT NULL COMMENT '资产类型',
    document_id INTEGER NULL COMMENT '文档ID',
    external_type VARCHAR(40) NULL COMMENT '外部类型',
    external_id VARCHAR(128) NULL COMMENT '外部ID',
    asset_revision VARCHAR(40) NULL COMMENT '修订号',
    checksum VARCHAR(64) NULL COMMENT '校验和',
    confidentiality VARCHAR(24) NULL COMMENT '保密级别',
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    KEY ix_ama_version_type (module_version_id, asset_type),
    KEY ix_ama_tenant_doc (tenant_id, document_id),
    FOREIGN KEY(tenant_id) REFERENCES tenants (id),
    FOREIGN KEY(module_version_id) REFERENCES ai_module_versions (id),
    FOREIGN KEY(document_id) REFERENCES project_documents (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS ai_module_candidates (
    id INTEGER NOT NULL AUTO_INCREMENT,
    tenant_id INTEGER NOT NULL COMMENT '租户ID',
    job_id VARCHAR(64) NOT NULL COMMENT '挖掘任务ID',
    candidate_json JSON NULL COMMENT '候选结构',
    source_projects_json JSON NULL COMMENT '来源项目',
    source_bom_items_json JSON NULL COMMENT '来源BOM行',
    support_count INTEGER NOT NULL DEFAULT 0 COMMENT '支持项目数',
    similarity DECIMAL(8,4) NULL COMMENT '相似度',
    status VARCHAR(24) NOT NULL DEFAULT 'PENDING' COMMENT '状态',
    target_module_id INTEGER NULL COMMENT '采纳模块',
    reviewed_by INTEGER NULL COMMENT '评审人',
    reviewed_at DATETIME NULL COMMENT '评审时间',
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    KEY ix_amc_tenant_status (tenant_id, status),
    KEY ix_amc_job (tenant_id, job_id),
    FOREIGN KEY(tenant_id) REFERENCES tenants (id),
    FOREIGN KEY(target_module_id) REFERENCES ai_standard_modules (id),
    FOREIGN KEY(reviewed_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS module_usages (
    id INTEGER NOT NULL AUTO_INCREMENT,
    tenant_id INTEGER NOT NULL COMMENT '租户ID',
    flow_id INTEGER NULL COMMENT '流程ID',
    project_id INTEGER NULL COMMENT '项目ID',
    machine_id INTEGER NULL COMMENT '机台ID',
    station_code VARCHAR(40) NULL COMMENT '工位编码',
    module_id INTEGER NULL COMMENT '模块ID',
    module_version_id INTEGER NULL COMMENT '模块版本ID',
    version_label VARCHAR(40) NULL COMMENT '版本标签',
    quantity DECIMAL(14,4) NULL COMMENT '数量',
    parameters_json JSON NULL COMMENT '实例参数',
    decision VARCHAR(40) NULL COMMENT '选用决策',
    nonreuse_reason TEXT NULL COMMENT '未复用原因',
    candidate_for_library TINYINT(1) NOT NULL DEFAULT 0 COMMENT '候选入库',
    delta_json JSON NULL COMMENT '差异',
    snapshot_json JSON NULL COMMENT '快照',
    risk_ack_json JSON NULL COMMENT '风险确认',
    status VARCHAR(24) NULL COMMENT '状态',
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    KEY ix_mu_tenant_project (tenant_id, project_id),
    KEY ix_mu_tenant_module (tenant_id, module_id),
    KEY ix_mu_machine (machine_id),
    FOREIGN KEY(tenant_id) REFERENCES tenants (id),
    FOREIGN KEY(project_id) REFERENCES projects (id),
    FOREIGN KEY(machine_id) REFERENCES machines (id),
    FOREIGN KEY(module_id) REFERENCES ai_standard_modules (id),
    FOREIGN KEY(module_version_id) REFERENCES ai_module_versions (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS module_usage_history_items (
    id INTEGER NOT NULL AUTO_INCREMENT,
    tenant_id INTEGER NOT NULL COMMENT '租户ID',
    module_usage_id INTEGER NOT NULL COMMENT '用法ID',
    bom_item_id INTEGER NULL COMMENT 'BOM行ID',
    baseline_item_id INTEGER NULL COMMENT '基线行ID',
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    KEY ix_muhi_usage (module_usage_id),
    KEY ix_muhi_bom (bom_item_id),
    FOREIGN KEY(tenant_id) REFERENCES tenants (id),
    FOREIGN KEY(module_usage_id) REFERENCES module_usages (id),
    FOREIGN KEY(bom_item_id) REFERENCES bom_items (id),
    FOREIGN KEY(baseline_item_id) REFERENCES bom_baseline_items (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS module_issue_links (
    id INTEGER NOT NULL AUTO_INCREMENT,
    tenant_id INTEGER NOT NULL COMMENT '租户ID',
    source_type VARCHAR(24) NOT NULL COMMENT '来源类型',
    source_id INTEGER NOT NULL COMMENT '来源ID',
    module_id INTEGER NULL COMMENT '模块ID',
    module_version_id INTEGER NULL COMMENT '模块版本ID',
    module_usage_id INTEGER NULL COMMENT '用法ID',
    cause_code VARCHAR(40) NULL COMMENT '原因代码',
    severity VARCHAR(20) NULL COMMENT '严重度',
    conditions_json JSON NULL COMMENT '复现条件',
    symptom TEXT NULL COMMENT '现象',
    prevention TEXT NULL COMMENT '预防',
    fixed_in_version_id INTEGER NULL COMMENT '修复版本',
    pitfall_id INTEGER NULL COMMENT '踩坑ID',
    status VARCHAR(24) NULL COMMENT '状态',
    verified_by INTEGER NULL COMMENT '验证人',
    verified_at DATETIME NULL COMMENT '验证时间',
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_mil_tenant_source_ver UNIQUE (tenant_id, source_type, source_id, module_version_id),
    KEY ix_mil_tenant_module (tenant_id, module_id),
    KEY ix_mil_source (source_type, source_id),
    FOREIGN KEY(tenant_id) REFERENCES tenants (id),
    FOREIGN KEY(module_id) REFERENCES ai_standard_modules (id),
    FOREIGN KEY(module_version_id) REFERENCES ai_module_versions (id),
    FOREIGN KEY(module_usage_id) REFERENCES module_usages (id),
    FOREIGN KEY(fixed_in_version_id) REFERENCES ai_module_versions (id),
    FOREIGN KEY(pitfall_id) REFERENCES pitfalls (id),
    FOREIGN KEY(verified_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS module_cost_allocations (
    id INTEGER NOT NULL AUTO_INCREMENT,
    tenant_id INTEGER NOT NULL COMMENT '租户ID',
    issue_link_id INTEGER NOT NULL COMMENT '问题关联ID',
    cost_source_type VARCHAR(40) NOT NULL COMMENT '成本来源类型',
    cost_source_id INTEGER NOT NULL COMMENT '成本来源ID',
    canonical_cost_key VARCHAR(80) NOT NULL COMMENT '标准成本键',
    ratio DECIMAL(8,4) NULL COMMENT '分摊比例',
    amount DECIMAL(14,2) NULL COMMENT '分摊金额',
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_mca_issue_key UNIQUE (tenant_id, issue_link_id, canonical_cost_key),
    KEY ix_mca_cost_source (tenant_id, cost_source_type, cost_source_id),
    FOREIGN KEY(tenant_id) REFERENCES tenants (id),
    FOREIGN KEY(issue_link_id) REFERENCES module_issue_links (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'standard_module:read','查看标准模块库','STANDARD_MODULE','VIEW',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='standard_module:read');
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'standard_module:write','维护标准模块库','STANDARD_MODULE','EDIT',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='standard_module:write');
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'standard_module:review','评审标准模块版本','STANDARD_MODULE','APPROVE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='standard_module:review');
INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'standard_module:publish','发布标准模块版本','STANDARD_MODULE','PUBLISH',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='standard_module:publish');

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE LOWER(r.role_code) IN ('admin','gm','pm','pmo_director','pmo_dir','engineer','me','ee','sw')
  AND p.perm_code IN ('standard_module:read','standard_module:write')
  AND NOT EXISTS(
    SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id
  );

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE LOWER(r.role_code) IN ('admin','gm','pm','pmo_director','pmo_dir')
  AND p.perm_code IN ('standard_module:review','standard_module:publish')
  AND NOT EXISTS(
    SELECT 1 FROM role_api_permissions x WHERE x.role_id=r.id AND x.permission_id=p.id
  );