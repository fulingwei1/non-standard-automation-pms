-- 仅新增售前流程、来源文件和审计记录表，已有业务数据保持不变。

CREATE TABLE IF NOT EXISTS presale_flows (
    id SERIAL NOT NULL,
    tenant_id INTEGER NOT NULL,
    ticket_id INTEGER NOT NULL,
    owner_id INTEGER NOT NULL,
    revision INTEGER NOT NULL DEFAULT 0,
    status VARCHAR(32) NOT NULL DEFAULT 'NEW',
    analysis_id INTEGER,
    solution_id INTEGER,
    cost_draft_id INTEGER,
    quote_id INTEGER,
    quote_version_id INTEGER,
    quote_approval_id INTEGER,
    contract_id INTEGER,
    contract_approval_id INTEGER,
    project_id INTEGER,
    case_id INTEGER,
    data JSON NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(tenant_id) REFERENCES tenants (id),
    UNIQUE (ticket_id),
    FOREIGN KEY(ticket_id) REFERENCES presale_support_ticket (id),
    FOREIGN KEY(owner_id) REFERENCES users (id),
    FOREIGN KEY(analysis_id) REFERENCES presale_ai_requirement_analysis (id),
    FOREIGN KEY(solution_id) REFERENCES presale_solution (id),
    FOREIGN KEY(cost_draft_id) REFERENCES presale_ai_quotation (id),
    UNIQUE (quote_id),
    FOREIGN KEY(quote_id) REFERENCES quotes (id),
    FOREIGN KEY(quote_version_id) REFERENCES quote_versions (id),
    FOREIGN KEY(quote_approval_id) REFERENCES approval_instances (id),
    UNIQUE (contract_id),
    FOREIGN KEY(contract_id) REFERENCES contracts (id),
    FOREIGN KEY(contract_approval_id) REFERENCES approval_instances (id),
    UNIQUE (project_id),
    FOREIGN KEY(project_id) REFERENCES projects (id),
    UNIQUE (case_id),
    FOREIGN KEY(case_id) REFERENCES presale_knowledge_case (id)
);

CREATE INDEX IF NOT EXISTS idx_presale_flow_inbox ON presale_flows (tenant_id, status, owner_id);

CREATE TABLE IF NOT EXISTS presale_flow_sources (
    id SERIAL NOT NULL,
    tenant_id INTEGER NOT NULL,
    flow_id INTEGER NOT NULL,
    revision INTEGER NOT NULL,
    uploader_id INTEGER NOT NULL,
    name VARCHAR(200) NOT NULL,
    kind VARCHAR(24) NOT NULL,
    size INTEGER NOT NULL,
    content BYTEA NOT NULL,
    parsed JSON NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(tenant_id) REFERENCES tenants (id),
    FOREIGN KEY(flow_id) REFERENCES presale_flows (id),
    FOREIGN KEY(uploader_id) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS idx_presale_sources_flow ON presale_flow_sources (tenant_id, flow_id, revision);

CREATE TABLE IF NOT EXISTS presale_flow_events (
    id SERIAL NOT NULL,
    tenant_id INTEGER NOT NULL,
    flow_id INTEGER NOT NULL,
    revision INTEGER NOT NULL,
    request_key VARCHAR(36) NOT NULL,
    request_digest VARCHAR(64) NOT NULL,
    action VARCHAR(40) NOT NULL,
    status VARCHAR(32) NOT NULL,
    operator_id INTEGER NOT NULL,
    operator_name VARCHAR(100) NOT NULL,
    comment TEXT,
    snapshot JSON NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_presale_flow_revision UNIQUE (flow_id, revision),
    CONSTRAINT uq_presale_flow_action UNIQUE (flow_id, request_key),
    FOREIGN KEY(tenant_id) REFERENCES tenants (id),
    FOREIGN KEY(flow_id) REFERENCES presale_flows (id),
    FOREIGN KEY(operator_id) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS idx_presale_events_flow ON presale_flow_events (tenant_id, flow_id);
