-- 供应商准入 / 打样评审 / AVL / 审计日志（SQLite）

CREATE TABLE IF NOT EXISTS supplier_onboarding_applications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL,
    application_no VARCHAR(40) NOT NULL,
    vendor_id INTEGER,
    company_name VARCHAR(200) NOT NULL,
    uscc VARCHAR(32) NOT NULL,
    bank_name VARCHAR(200),
    bank_account VARCHAR(64),
    main_category VARCHAR(100) NOT NULL,
    related_party_declared INTEGER NOT NULL DEFAULT 0,
    related_party_note TEXT,
    status VARCHAR(24) NOT NULL DEFAULT 'DRAFT',
    reject_reason TEXT,
    submitted_at DATETIME,
    submitted_by INTEGER,
    created_by INTEGER,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    FOREIGN KEY(tenant_id) REFERENCES tenants (id),
    FOREIGN KEY(vendor_id) REFERENCES vendors (id),
    FOREIGN KEY(submitted_by) REFERENCES users (id),
    FOREIGN KEY(created_by) REFERENCES users (id)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_soa_tenant_app_no
    ON supplier_onboarding_applications (tenant_id, application_no);
CREATE INDEX IF NOT EXISTS ix_soa_tenant_status
    ON supplier_onboarding_applications (tenant_id, status);
CREATE INDEX IF NOT EXISTS ix_soa_tenant_uscc
    ON supplier_onboarding_applications (tenant_id, uscc);

CREATE TABLE IF NOT EXISTS supplier_qualification_docs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL,
    application_id INTEGER NOT NULL,
    doc_type VARCHAR(40) NOT NULL,
    doc_name VARCHAR(200) NOT NULL,
    file_url VARCHAR(500),
    issue_date DATE,
    expiry_date DATE,
    is_required INTEGER NOT NULL DEFAULT 1,
    remark VARCHAR(500),
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    FOREIGN KEY(tenant_id) REFERENCES tenants (id),
    FOREIGN KEY(application_id) REFERENCES supplier_onboarding_applications (id)
);

CREATE INDEX IF NOT EXISTS ix_sqd_app ON supplier_qualification_docs (application_id);
CREATE INDEX IF NOT EXISTS ix_sqd_tenant_type
    ON supplier_qualification_docs (tenant_id, doc_type);

CREATE TABLE IF NOT EXISTS supplier_sample_reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL,
    application_id INTEGER NOT NULL,
    sample_batch_no VARCHAR(40) NOT NULL,
    quality_result VARCHAR(24),
    quality_comment TEXT,
    quality_by INTEGER,
    quality_at DATETIME,
    engineering_result VARCHAR(24),
    engineering_comment TEXT,
    engineering_by INTEGER,
    engineering_at DATETIME,
    procurement_result VARCHAR(24),
    procurement_comment TEXT,
    procurement_by INTEGER,
    procurement_at DATETIME,
    rectification_items TEXT,
    status VARCHAR(24) NOT NULL DEFAULT 'IN_PROGRESS',
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    FOREIGN KEY(tenant_id) REFERENCES tenants (id),
    FOREIGN KEY(application_id) REFERENCES supplier_onboarding_applications (id),
    FOREIGN KEY(quality_by) REFERENCES users (id),
    FOREIGN KEY(engineering_by) REFERENCES users (id),
    FOREIGN KEY(procurement_by) REFERENCES users (id)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_ssr_batch
    ON supplier_sample_reviews (tenant_id, application_id, sample_batch_no);
CREATE INDEX IF NOT EXISTS ix_ssr_tenant_status
    ON supplier_sample_reviews (tenant_id, status);

CREATE TABLE IF NOT EXISTS supplier_avl_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL,
    vendor_id INTEGER NOT NULL,
    application_id INTEGER,
    sample_review_id INTEGER,
    avl_no VARCHAR(40) NOT NULL,
    status VARCHAR(24) NOT NULL DEFAULT 'PENDING',
    effective_from DATE,
    effective_to DATE,
    next_review_date DATE,
    approved_by INTEGER,
    approved_at DATETIME,
    status_reason TEXT,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    FOREIGN KEY(tenant_id) REFERENCES tenants (id),
    FOREIGN KEY(vendor_id) REFERENCES vendors (id),
    FOREIGN KEY(application_id) REFERENCES supplier_onboarding_applications (id),
    FOREIGN KEY(sample_review_id) REFERENCES supplier_sample_reviews (id),
    FOREIGN KEY(approved_by) REFERENCES users (id)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_avl_tenant_no ON supplier_avl_entries (tenant_id, avl_no);
CREATE UNIQUE INDEX IF NOT EXISTS uq_avl_tenant_vendor ON supplier_avl_entries (tenant_id, vendor_id);
CREATE INDEX IF NOT EXISTS ix_avl_tenant_status ON supplier_avl_entries (tenant_id, status);

CREATE TABLE IF NOT EXISTS supplier_onboarding_audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL,
    entity_type VARCHAR(40) NOT NULL,
    entity_id INTEGER NOT NULL,
    action VARCHAR(40) NOT NULL,
    actor_id INTEGER,
    detail TEXT,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    FOREIGN KEY(tenant_id) REFERENCES tenants (id),
    FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_soal_tenant_entity
    ON supplier_onboarding_audit_logs (tenant_id, entity_type, entity_id);
