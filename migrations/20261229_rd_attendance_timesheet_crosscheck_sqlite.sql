-- 北交所 IPO：考勤与研发工时交叉硬校验（SQLite）

CREATE TABLE IF NOT EXISTS rd_attendance_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    attendance_date DATE NOT NULL,
    employee_name VARCHAR(100),
    department_id INTEGER,
    clock_in_at DATETIME,
    clock_out_at DATETIME,
    effective_work_hours NUMERIC(10, 2) NOT NULL DEFAULT 0,
    overtime_hours NUMERIC(10, 2) NOT NULL DEFAULT 0,
    status VARCHAR(20) NOT NULL DEFAULT 'NORMAL',
    source VARCHAR(30) NOT NULL DEFAULT 'MANUAL',
    notes TEXT,
    created_by INTEGER,
    created_at DATETIME,
    updated_at DATETIME,
    FOREIGN KEY(tenant_id) REFERENCES tenants (id),
    FOREIGN KEY(user_id) REFERENCES users (id),
    CONSTRAINT uq_rd_attendance_tenant_user_date UNIQUE (tenant_id, user_id, attendance_date)
);
CREATE INDEX IF NOT EXISTS idx_rd_attendance_tenant_date
    ON rd_attendance_records (tenant_id, attendance_date);
CREATE INDEX IF NOT EXISTS idx_rd_attendance_tenant_user
    ON rd_attendance_records (tenant_id, user_id);
CREATE INDEX IF NOT EXISTS idx_rd_attendance_tenant_dept
    ON rd_attendance_records (tenant_id, department_id);

CREATE TABLE IF NOT EXISTS rd_timesheet_attendance_exceptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    attendance_date DATE NOT NULL,
    timesheet_ref VARCHAR(64),
    rd_project_id INTEGER,
    exception_type VARCHAR(40) NOT NULL DEFAULT 'OTHER',
    reason TEXT NOT NULL,
    requested_hours NUMERIC(10, 2),
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    requested_by INTEGER NOT NULL,
    approved_by INTEGER,
    approved_at DATETIME,
    approval_notes TEXT,
    created_at DATETIME,
    updated_at DATETIME,
    FOREIGN KEY(tenant_id) REFERENCES tenants (id),
    FOREIGN KEY(user_id) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS idx_rd_ts_att_exc_tenant
    ON rd_timesheet_attendance_exceptions (tenant_id);
CREATE INDEX IF NOT EXISTS idx_rd_ts_att_exc_status
    ON rd_timesheet_attendance_exceptions (tenant_id, status);
CREATE INDEX IF NOT EXISTS idx_rd_ts_att_exc_user_date
    ON rd_timesheet_attendance_exceptions (tenant_id, user_id, attendance_date);
