-- 车间移动端：催料留痕 + 异常现场照片（SQLite）

CREATE TABLE IF NOT EXISTS mobile_workshop_expedite_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER,
    request_no VARCHAR(50) NOT NULL UNIQUE,
    shortage_report_id INTEGER NOT NULL,
    expedite_record_id INTEGER,
    work_order_id INTEGER,
    project_id INTEGER NOT NULL,
    material_id INTEGER NOT NULL,
    material_code VARCHAR(50) NOT NULL,
    material_name VARCHAR(200) NOT NULL,
    shortage_qty NUMERIC(10, 4) NOT NULL,
    expected_arrival_date DATE,
    purchase_order_id INTEGER,
    purchase_order_no VARCHAR(50),
    purchaser_id INTEGER,
    purchaser_name VARCHAR(100),
    urgency_level VARCHAR(20) DEFAULT 'URGENT',
    status VARCHAR(20) DEFAULT 'PENDING',
    notify_status VARCHAR(20) DEFAULT 'PENDING',
    remark TEXT,
    created_by INTEGER NOT NULL,
    created_at DATETIME,
    updated_at DATETIME,
    FOREIGN KEY (tenant_id) REFERENCES tenants(id),
    FOREIGN KEY (shortage_report_id) REFERENCES shortage_reports(id),
    FOREIGN KEY (expedite_record_id) REFERENCES expedite_records(id),
    FOREIGN KEY (work_order_id) REFERENCES work_order(id),
    FOREIGN KEY (project_id) REFERENCES projects(id),
    FOREIGN KEY (material_id) REFERENCES materials(id),
    FOREIGN KEY (purchase_order_id) REFERENCES purchase_orders(id),
    FOREIGN KEY (purchaser_id) REFERENCES users(id),
    FOREIGN KEY (created_by) REFERENCES users(id)
);

CREATE INDEX IF NOT EXISTS idx_mw_expedite_tenant ON mobile_workshop_expedite_requests(tenant_id);
CREATE INDEX IF NOT EXISTS idx_mw_expedite_shortage ON mobile_workshop_expedite_requests(shortage_report_id);
CREATE INDEX IF NOT EXISTS idx_mw_expedite_status ON mobile_workshop_expedite_requests(status);
CREATE INDEX IF NOT EXISTS idx_mw_expedite_wo ON mobile_workshop_expedite_requests(work_order_id);

CREATE TABLE IF NOT EXISTS mobile_exception_photos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER,
    exception_id INTEGER,
    original_filename VARCHAR(255) NOT NULL,
    stored_filename VARCHAR(255) NOT NULL,
    relative_path VARCHAR(500) NOT NULL,
    content_type VARCHAR(100) NOT NULL,
    file_size INTEGER NOT NULL,
    uploaded_by INTEGER NOT NULL,
    uploaded_at DATETIME NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at DATETIME,
    updated_at DATETIME,
    FOREIGN KEY (tenant_id) REFERENCES tenants(id),
    FOREIGN KEY (exception_id) REFERENCES production_exception(id),
    FOREIGN KEY (uploaded_by) REFERENCES users(id)
);

CREATE INDEX IF NOT EXISTS idx_mw_photo_tenant ON mobile_exception_photos(tenant_id);
CREATE INDEX IF NOT EXISTS idx_mw_photo_exception ON mobile_exception_photos(exception_id);
