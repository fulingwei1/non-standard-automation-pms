-- ECN 进阶闭环：供应商换图签收、旧料处置扩展、横展追溯、执行核销（MySQL）

ALTER TABLE ecn
    ADD COLUMN source_ecn_id INT NULL COMMENT '源ECN ID（横展追溯）' AFTER source_id,
    ADD COLUMN expand_batch_id VARCHAR(50) NULL COMMENT '横展批次号' AFTER source_ecn_id,
    ADD COLUMN is_common_defect TINYINT(1) DEFAULT 0 COMMENT '是否共性缺陷/平台级改进' AFTER expand_batch_id,
    ADD COLUMN platform_module_code VARCHAR(100) NULL COMMENT '关联标准模块/物料编码' AFTER is_common_defect;

CREATE INDEX idx_ecn_source_ecn ON ecn (source_ecn_id);
CREATE INDEX idx_ecn_expand_batch ON ecn (expand_batch_id);
CREATE INDEX idx_ecn_common_defect ON ecn (is_common_defect);

ALTER TABLE ecn_material_dispositions
    ADD COLUMN wip_quantity DECIMAL(10, 4) DEFAULT 0 COMMENT '在制品数量' AFTER affected_quantity,
    ADD COLUMN stock_quantity DECIMAL(10, 4) DEFAULT 0 COMMENT '库存旧料数量' AFTER wip_quantity,
    ADD COLUMN residual_value DECIMAL(14, 2) DEFAULT 0 COMMENT '残值' AFTER disposition_cost,
    ADD COLUMN rework_cost DECIMAL(14, 2) DEFAULT 0 COMMENT '返工费' AFTER residual_value,
    ADD COLUMN return_credit DECIMAL(14, 2) DEFAULT 0 COMMENT '退货冲减额' AFTER rework_cost,
    ADD COLUMN net_pnl DECIMAL(14, 2) DEFAULT 0 COMMENT '净损益' AFTER return_credit,
    ADD COLUMN cost_bucket VARCHAR(30) DEFAULT 'PROJECT_COGS' COMMENT '费用归集口径' AFTER net_pnl,
    ADD COLUMN transfer_project_id INT NULL COMMENT '跨项目挪用目标项目ID' AFTER cost_bucket;

ALTER TABLE ecn_cost_records
    ADD COLUMN cost_bucket VARCHAR(30) DEFAULT 'PROJECT_COGS' COMMENT '费用归集口径' AFTER cost_category;

CREATE TABLE IF NOT EXISTS ecn_supplier_change_notices (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NULL COMMENT '租户ID',
    notice_no VARCHAR(50) NOT NULL COMMENT '通知单号',
    ecn_id INT NOT NULL COMMENT 'ECN ID',
    supplier_id INT NULL COMMENT '供应商ID',
    supplier_name VARCHAR(200) NULL COMMENT '供应商名称',
    purchase_order_id INT NULL COMMENT '采购订单ID',
    purchase_order_no VARCHAR(50) NULL COMMENT '采购订单号',
    outsourcing_order_id INT NULL COMMENT '外协订单ID',
    outsourcing_order_no VARCHAR(50) NULL COMMENT '外协订单号',
    material_id INT NULL COMMENT '物料ID',
    material_code VARCHAR(50) NULL COMMENT '物料编码',
    material_name VARCHAR(200) NULL COMMENT '物料名称',
    old_drawing_version VARCHAR(50) NULL COMMENT '旧图版本',
    new_drawing_version VARCHAR(50) NULL COMMENT '新图版本',
    drawing_no VARCHAR(100) NULL COMMENT '图号',
    status VARCHAR(20) DEFAULT 'DRAFT' COMMENT '状态',
    sent_at DATETIME NULL COMMENT '发送时间',
    due_at DATETIME NULL COMMENT '签收截止时间',
    acknowledged_at DATETIME NULL COMMENT '签收确认时间',
    acknowledged_by_name VARCHAR(100) NULL COMMENT '确认人',
    ack_remark TEXT NULL COMMENT '确认备注',
    stop_old_effective_at DATETIME NULL COMMENT '停用旧图生效时间',
    start_new_effective_at DATETIME NULL COMMENT '启用新图生效时间',
    created_by INT NULL COMMENT '创建人',
    remark TEXT NULL COMMENT '备注',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_ecn_scn_notice_no (notice_no),
    KEY idx_ecn_scn_ecn (ecn_id),
    KEY idx_ecn_scn_supplier (supplier_id),
    KEY idx_ecn_scn_status (status),
    KEY idx_ecn_scn_tenant (tenant_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='ECN外协/供应商换图签收确认单';

CREATE TABLE IF NOT EXISTS ecn_execution_checklist_items (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NULL COMMENT '租户ID',
    ecn_id INT NOT NULL COMMENT 'ECN ID',
    phase VARCHAR(30) NOT NULL COMMENT '核销阶段',
    phase_name VARCHAR(50) NULL COMMENT '阶段名称',
    phase_order INT DEFAULT 0 COMMENT '阶段顺序',
    title VARCHAR(200) NOT NULL COMMENT '检查项标题',
    is_checked TINYINT(1) DEFAULT 0 COMMENT '是否已勾选',
    status VARCHAR(20) DEFAULT 'PENDING' COMMENT '状态',
    executor_id INT NULL COMMENT '执行人',
    executor_name VARCHAR(100) NULL COMMENT '执行人姓名',
    completed_at DATETIME NULL COMMENT '完成时间',
    checked_by INT NULL COMMENT '勾选人',
    checked_at DATETIME NULL COMMENT '勾选时间',
    evidence_note TEXT NULL COMMENT '凭证备注',
    evidence_refs JSON NULL COMMENT '关联凭证',
    remark TEXT NULL COMMENT '备注',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    KEY idx_ecn_checklist_ecn (ecn_id),
    KEY idx_ecn_checklist_phase (phase),
    KEY idx_ecn_checklist_status (status),
    KEY idx_ecn_checklist_tenant (tenant_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='ECN落地执行核销清单';

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'ecn:supplier_notice:read','查看供应商换图签收','ECN','VIEW',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ecn:supplier_notice:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'ecn:supplier_notice:write','维护供应商换图签收','ECN','EDIT',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ecn:supplier_notice:write');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'ecn:disposition:write','维护旧料处置单','ECN','EDIT',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ecn:disposition:write');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'ecn:expand:read','查看共性缺陷横展','ECN','VIEW',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ecn:expand:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'ecn:expand:write','发起共性缺陷横展','ECN','CREATE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ecn:expand:write');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'ecn:checklist:read','查看执行核销清单','ECN','VIEW',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ecn:checklist:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'ecn:checklist:write','维护执行核销清单','ECN','EDIT',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ecn:checklist:write');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'ecn:dashboard:read','查看责任复盘看板','ECN','VIEW',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ecn:dashboard:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'ecn:read','查看ECN','ECN','VIEW',1,1,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ecn:read');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'ecn:create','创建ECN','ECN','CREATE',1,1,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ecn:create');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'ecn:update','编辑ECN','ECN','EDIT',1,1,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ecn:update');

INSERT INTO api_permissions(perm_code,perm_name,module,action,is_active,is_system,created_at,updated_at)
SELECT 'ecn:execute','执行ECN','ECN','EXECUTE',1,0,NOW(),NOW()
FROM DUAL WHERE NOT EXISTS(SELECT 1 FROM api_permissions WHERE perm_code='ecn:execute');

INSERT INTO role_api_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r,api_permissions p
WHERE r.role_code IN ('admin','gm','tech_director','engineer','quality_mgr')
  AND p.perm_code IN (
    'ecn:supplier_notice:read','ecn:supplier_notice:write',
    'ecn:disposition:write','ecn:expand:read','ecn:expand:write',
    'ecn:checklist:read','ecn:checklist:write','ecn:dashboard:read'
  )
  AND NOT EXISTS(
    SELECT 1 FROM role_api_permissions x
    WHERE x.role_id=r.id AND x.permission_id=p.id
  );
