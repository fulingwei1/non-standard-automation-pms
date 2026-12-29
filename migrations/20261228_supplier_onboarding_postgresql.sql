-- 供应商准入 / 打样评审 / AVL / 审计日志（PostgreSQL）

CREATE TABLE IF NOT EXISTS supplier_onboarding_applications (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants (id),
    application_no VARCHAR(40) NOT NULL,
    vendor_id INTEGER REFERENCES vendors (id),
    company_name VARCHAR(200) NOT NULL,
    uscc VARCHAR(32) NOT NULL,
    bank_name VARCHAR(200),
    bank_account VARCHAR(64),
    main_category VARCHAR(100) NOT NULL,
    related_party_declared BOOLEAN NOT NULL DEFAULT FALSE,
    related_party_note TEXT,
    status VARCHAR(24) NOT NULL DEFAULT 'DRAFT',
    reject_reason TEXT,
    submitted_at TIMESTAMP,
    submitted_by INTEGER REFERENCES users (id),
    created_by INTEGER REFERENCES users (id),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_soa_tenant_app_no UNIQUE (tenant_id, application_no)
);

CREATE INDEX IF NOT EXISTS ix_soa_tenant_status
    ON supplier_onboarding_applications (tenant_id, status);
CREATE INDEX IF NOT EXISTS ix_soa_tenant_uscc
    ON supplier_onboarding_applications (tenant_id, uscc);

CREATE TABLE IF NOT EXISTS supplier_qualification_docs (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants (id),
    application_id INTEGER NOT NULL REFERENCES supplier_onboarding_applications (id),
    doc_type VARCHAR(40) NOT NULL,
    doc_name VARCHAR(200) NOT NULL,
    file_url VARCHAR(500),
    issue_date DATE,
    expiry_date DATE,
    is_required BOOLEAN NOT NULL DEFAULT TRUE,
    remark VARCHAR(500),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS ix_sqd_app ON supplier_qualification_docs (application_id);
CREATE INDEX IF NOT EXISTS ix_sqd_tenant_type
    ON supplier_qualification_docs (tenant_id, doc_type);

CREATE TABLE IF NOT EXISTS supplier_sample_reviews (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants (id),
    application_id INTEGER NOT NULL REFERENCES supplier_onboarding_applications (id),
    sample_batch_no VARCHAR(40) NOT NULL,
    quality_result VARCHAR(24),
    quality_comment TEXT,
    quality_by INTEGER REFERENCES users (id),
    quality_at TIMESTAMP,
    engineering_result VARCHAR(24),
    engineering_comment TEXT,
    engineering_by INTEGER REFERENCES users (id),
    engineering_at TIMESTAMP,
    procurement_result VARCHAR(24),
    procurement_comment TEXT,
    procurement_by INTEGER REFERENCES users (id),
    procurement_at TIMESTAMP,
    rectification_items TEXT,
    status VARCHAR(24) NOT NULL DEFAULT 'IN_PROGRESS',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_ssr_batch UNIQUE (tenant_id, application_id, sample_batch_no)
);

CREATE INDEX IF NOT EXISTS ix_ssr_tenant_status
    ON supplier_sample_reviews (tenant_id, status);

CREATE TABLE IF NOT EXISTS supplier_avl_entries (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants (id),
    vendor_id INTEGER NOT NULL REFERENCES vendors (id),
    application_id INTEGER REFERENCES supplier_onboarding_applications (id),
    sample_review_id INTEGER REFERENCES supplier_sample_reviews (id),
    avl_no VARCHAR(40) NOT NULL,
    status VARCHAR(24) NOT NULL DEFAULT 'PENDING',
    effective_from DATE,
    effective_to DATE,
    next_review_date DATE,
    approved_by INTEGER REFERENCES users (id),
    approved_at TIMESTAMP,
    status_reason TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_avl_tenant_no UNIQUE (tenant_id, avl_no),
    CONSTRAINT uq_avl_tenant_vendor UNIQUE (tenant_id, vendor_id)
);

CREATE INDEX IF NOT EXISTS ix_avl_tenant_status ON supplier_avl_entries (tenant_id, status);

CREATE TABLE IF NOT EXISTS supplier_onboarding_audit_logs (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants (id),
    entity_type VARCHAR(40) NOT NULL,
    entity_id INTEGER NOT NULL,
    action VARCHAR(40) NOT NULL,
    actor_id INTEGER REFERENCES users (id),
    detail TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS ix_soal_tenant_entity
    ON supplier_onboarding_audit_logs (tenant_id, entity_type, entity_id);
