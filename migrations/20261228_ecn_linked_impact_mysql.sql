-- ECN 成本/交期/呆滞料联动影响评估 + 客户签证（MySQL）

CREATE TABLE IF NOT EXISTS ecn_linked_impact_assessments (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NULL COMMENT '租户ID',
    ecn_id INT NOT NULL COMMENT 'ECN ID',
    project_id INT NULL COMMENT '项目ID',
    change_origin VARCHAR(40) NULL COMMENT '变更来源',
    responsibility_party VARCHAR(40) NULL COMMENT '责任归属',
    claimable_to_customer TINYINT(1) DEFAULT 0 COMMENT '是否可向客户签证追款',
    added_material_cost DECIMAL(14, 2) DEFAULT 0 COMMENT '新增物料成本',
    deducted_material_cost DECIMAL(14, 2) DEFAULT 0 COMMENT '扣减物料成本',
    rework_hours DECIMAL(10, 2) DEFAULT 0 COMMENT '返工工时估算',
    rework_hourly_rate DECIMAL(10, 2) DEFAULT 150 COMMENT '返工时薪',
    rework_cost DECIMAL(14, 2) DEFAULT 0 COMMENT '返工工时成本',
    obsolete_cost DECIMAL(14, 2) DEFAULT 0 COMMENT '潜在呆滞料金额',
    net_cost_change DECIMAL(14, 2) DEFAULT 0 COMMENT '净成本变化',
    margin_impact_pct DECIMAL(8, 4) DEFAULT 0 COMMENT '对毛利率影响(百分点)',
    project_contract_amount DECIMAL(14, 2) NULL COMMENT '评估时合同金额快照',
    project_budget_amount DECIMAL(14, 2) NULL COMMENT '评估时预算金额快照',
    schedule_impact_days INT DEFAULT 0 COMMENT '交期影响天数',
    critical_path_affected TINYINT(1) DEFAULT 0 COMMENT '是否影响关键路径',
    affected_milestones JSON NULL COMMENT '受影响里程碑明细',
    milestones_synced TINYINT(1) DEFAULT 0 COMMENT '是否已同步更新里程碑',
    milestone_sync_detail JSON NULL COMMENT '里程碑同步留痕',
    obsolete_items JSON NULL COMMENT '呆滞料风险清单',
    obsolete_item_count INT DEFAULT 0 COMMENT '呆滞料条目数',
    requires_escalation TINYINT(1) DEFAULT 0 COMMENT '是否需要升级审批',
    escalation_reasons JSON NULL COMMENT '升级原因列表',
    cost_threshold DECIMAL(14, 2) NULL COMMENT '成本阈值',
    schedule_threshold_days INT NULL COMMENT '交期阈值(天)',
    cost_breakdown JSON NULL COMMENT '成本明细',
    impact_summary TEXT NULL COMMENT '影响评估摘要',
    full_report JSON NULL COMMENT '完整评估报告',
    status VARCHAR(20) DEFAULT 'DRAFT' COMMENT '状态',
    assessed_by INT NULL COMMENT '评估人',
    assessed_at DATETIME NULL COMMENT '评估时间',
    remark TEXT NULL COMMENT '备注',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_ecn_lia_ecn FOREIGN KEY (ecn_id) REFERENCES ecn(id),
    CONSTRAINT fk_ecn_lia_project FOREIGN KEY (project_id) REFERENCES projects(id),
    CONSTRAINT fk_ecn_lia_tenant FOREIGN KEY (tenant_id) REFERENCES tenants(id),
    CONSTRAINT fk_ecn_lia_assessor FOREIGN KEY (assessed_by) REFERENCES users(id)
) COMMENT='ECN成本交期呆滞料联动影响评估';

CREATE INDEX idx_ecn_lia_ecn ON ecn_linked_impact_assessments(ecn_id);
CREATE INDEX idx_ecn_lia_project ON ecn_linked_impact_assessments(project_id);
CREATE INDEX idx_ecn_lia_status ON ecn_linked_impact_assessments(status);
CREATE INDEX idx_ecn_lia_escalation ON ecn_linked_impact_assessments(requires_escalation);

CREATE TABLE IF NOT EXISTS ecn_customer_visas (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NULL COMMENT '租户ID',
    ecn_id INT NOT NULL COMMENT 'ECN ID',
    assessment_id INT NULL COMMENT '关联影响评估ID',
    project_id INT NULL COMMENT '项目ID',
    visa_no VARCHAR(50) NULL COMMENT '签证编号',
    visa_amount DECIMAL(14, 2) DEFAULT 0 COMMENT '客户签证确认金额',
    currency VARCHAR(10) DEFAULT 'CNY' COMMENT '币种',
    status VARCHAR(20) DEFAULT 'PENDING' COMMENT '回签状态',
    customer_contact VARCHAR(100) NULL COMMENT '客户对接人',
    submitted_at DATETIME NULL COMMENT '提交客户时间',
    signed_at DATETIME NULL COMMENT '客户回签时间',
    signed_date DATE NULL COMMENT '签证日期',
    rejection_reason TEXT NULL COMMENT '拒签原因',
    written_confirmation_ref VARCHAR(200) NULL COMMENT '书面确认附件/凭证号',
    confirmation_note TEXT NULL COMMENT '确认说明',
    created_by INT NULL COMMENT '创建人',
    remark TEXT NULL COMMENT '备注',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_ecn_visa_ecn FOREIGN KEY (ecn_id) REFERENCES ecn(id),
    CONSTRAINT fk_ecn_visa_assessment FOREIGN KEY (assessment_id) REFERENCES ecn_linked_impact_assessments(id),
    CONSTRAINT fk_ecn_visa_project FOREIGN KEY (project_id) REFERENCES projects(id),
    CONSTRAINT fk_ecn_visa_tenant FOREIGN KEY (tenant_id) REFERENCES tenants(id),
    CONSTRAINT fk_ecn_visa_creator FOREIGN KEY (created_by) REFERENCES users(id)
) COMMENT='ECN客户签证/书面确认跟踪';

CREATE INDEX idx_ecn_visa_ecn ON ecn_customer_visas(ecn_id);
CREATE INDEX idx_ecn_visa_assessment ON ecn_customer_visas(assessment_id);
CREATE INDEX idx_ecn_visa_status ON ecn_customer_visas(status);
