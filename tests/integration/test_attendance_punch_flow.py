# -*- coding: utf-8 -*-
"""
人事管理集成测试 - 考勤打卡流程

生产现状（2026-12-11 核实）：

- `/api/v1/hr/attendance/*`、`/api/v1/hr/outing-applications`、
  `/api/v1/hr/overtime-applications`、`/api/v1/hr/work-mode-settings`
  全部不存在（404），生产中没有考勤域实现。
- 唯一存在的考勤路由是 `/api/v1/admin/attendance` 兼容壳
  （app/api/v1/endpoints/admin_attendance.py）：查询类返回显式空状态，
  写入类（clock-in / clock-out）与单条记录查询（/{record_id}）返回 501。

因此本文件分两类：
1. 未实现的打卡流程（打卡、迟到早退、外出、加班、弹性工作制）标
   xfail(strict=False)，保留用例但不计入失败；
2. 已实现的兼容壳契约用真断言覆盖，不再用 `in [200, 404]` 容忍假绿。
"""

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

UNIMPLEMENTED_REASON = (
    "生产未实现考勤域：/api/v1/hr/attendance/* 等路由不存在（404），"
    "真实考勤壳在 /api/v1/admin/attendance 且写入返回 501"
)


@pytest.mark.integration
class TestAttendancePunchFlow:
    """考勤打卡流程集成测试"""

    @pytest.mark.xfail(strict=False, reason=UNIMPLEMENTED_REASON)
    def test_normal_punch_record(
        self, client: TestClient, db: Session, auth_headers, test_employee
    ):
        """测试：正常打卡记录"""
        # 1. 员工上班打卡
        clock_in_data = {
            "employee_id": test_employee.id,
            "punch_time": f"{date.today()} 08:55:00",
            "punch_type": "clock_in",
            "punch_method": "face_recognition",
            "location": "公司前台",
            "latitude": 31.2304,
            "longitude": 121.4737,
        }

        response = client.post(
            "/api/v1/hr/attendance/punch", json=clock_in_data, headers=auth_headers
        )
        assert response.status_code in [200, 201]

        # 2. 员工下班打卡
        clock_out_data = {
            "employee_id": test_employee.id,
            "punch_time": f"{date.today()} 18:05:00",
            "punch_type": "clock_out",
            "punch_method": "face_recognition",
            "location": "公司前台",
            "latitude": 31.2304,
            "longitude": 121.4737,
        }

        response = client.post(
            "/api/v1/hr/attendance/punch", json=clock_out_data, headers=auth_headers
        )
        assert response.status_code in [200, 201]

        # 3. 查询当天考勤记录
        response = client.get(
            f"/api/v1/hr/attendance/records?employee_id={test_employee.id}&date={date.today()}",
            headers=auth_headers,
        )
        assert response.status_code in [200, 404]

    @pytest.mark.xfail(strict=False, reason=UNIMPLEMENTED_REASON)
    def test_late_and_early_leaving(
        self, client: TestClient, db: Session, auth_headers, test_employee
    ):
        """测试：迟到早退处理"""
        # 1. 迟到打卡
        late_clock_in = {
            "employee_id": test_employee.id,
            "punch_time": f"{date.today()} 09:30:00",  # 迟到30分钟
            "punch_type": "clock_in",
            "punch_method": "fingerprint",
            "location": "公司前台",
        }

        response = client.post(
            "/api/v1/hr/attendance/punch", json=late_clock_in, headers=auth_headers
        )
        assert response.status_code in [200, 201]

        # 2. 早退打卡
        early_clock_out = {
            "employee_id": test_employee.id,
            "punch_time": f"{date.today()} 17:30:00",  # 早退30分钟
            "punch_type": "clock_out",
            "punch_method": "fingerprint",
            "location": "公司前台",
        }

        response = client.post(
            "/api/v1/hr/attendance/punch", json=early_clock_out, headers=auth_headers
        )
        assert response.status_code in [200, 201]

        # 3. 查询异常考勤
        response = client.get(
            f"/api/v1/hr/attendance/anomalies?employee_id={test_employee.id}&date={date.today()}",
            headers=auth_headers,
        )
        assert response.status_code in [200, 404]

    @pytest.mark.xfail(strict=False, reason=UNIMPLEMENTED_REASON)
    def test_outdoor_punch(self, client: TestClient, db: Session, auth_headers, test_employee):
        """测试：外出打卡"""
        # 1. 提交外出申请
        outing_application = {
            "employee_id": test_employee.id,
            "outing_date": str(date.today()),
            "start_time": "10:00:00",
            "end_time": "15:00:00",
            "outing_reason": "客户现场技术支持",
            "destination": "客户工厂 - 江苏省苏州市",
            "apply_date": str(date.today() - timedelta(days=1)),
        }

        response = client.post(
            "/api/v1/hr/outing-applications", json=outing_application, headers=auth_headers
        )
        assert response.status_code in [200, 201]

        # 2. 外出地点打卡
        outdoor_punch = {
            "employee_id": test_employee.id,
            "punch_time": f"{date.today()} 10:15:00",
            "punch_type": "outdoor",
            "punch_method": "mobile_app",
            "location": "客户工厂",
            "latitude": 31.3,
            "longitude": 120.6,
            "photos": ["outdoor_punch_photo.jpg"],
        }

        response = client.post(
            "/api/v1/hr/attendance/punch", json=outdoor_punch, headers=auth_headers
        )
        assert response.status_code in [200, 201]

    def test_punch_correction_application(
        self, client: TestClient, db: Session, auth_headers, test_employee
    ):
        """测试：补卡申请（生产未接入，断言确定行为而非容忍 404）"""
        # 1. 补卡申请入口不存在
        correction_data = {
            "employee_id": test_employee.id,
            "correction_date": str(date.today() - timedelta(days=1)),
            "punch_type": "clock_in",
            "actual_time": "08:50:00",
            "reason": "忘记打卡",
            "apply_date": str(date.today()),
            "supporting_documents": ["工作日志.pdf"],
        }

        response = client.post(
            "/api/v1/hr/attendance/corrections", json=correction_data, headers=auth_headers
        )
        assert response.status_code == 404

        # 2. 补卡审批入口同样不存在
        response = client.post(
            "/api/v1/hr/attendance/corrections/1/approve",
            json={"action": "approve", "comments": "理由充分，同意补卡"},
            headers=auth_headers,
        )
        assert response.status_code == 404

        # 3. 兼容壳没有任何补卡写入口，打卡写入统一 501
        for url in (
            "/api/v1/admin/attendance/clock-in",
            "/api/v1/admin/attendance/clock-out",
        ):
            response = client.post(url, headers=auth_headers)
            assert response.status_code == 501
            assert "尚未接入" in response.json()["message"]

        # 4. 个人考勤记录返回显式空状态，不合成数据
        response = client.get("/api/v1/admin/attendance/my-records", headers=auth_headers)
        assert response.status_code == 200
        payload = response.json()
        assert payload["items"] == []
        assert payload["total"] == 0
        assert payload["attendance_data_available"] is False
        assert payload["source"] == "attendance-not-configured"

    @pytest.mark.xfail(strict=False, reason=UNIMPLEMENTED_REASON)
    def test_overtime_record(self, client: TestClient, db: Session, auth_headers, test_employee):
        """测试：加班记录"""
        # 1. 提交加班申请
        overtime_application = {
            "employee_id": test_employee.id,
            "overtime_date": str(date.today()),
            "start_time": "18:00:00",
            "end_time": "21:00:00",
            "overtime_hours": 3.0,
            "overtime_type": "工作日加班",
            "reason": "紧急项目需求",
            "apply_date": str(date.today()),
        }

        response = client.post(
            "/api/v1/hr/overtime-applications", json=overtime_application, headers=auth_headers
        )
        assert response.status_code in [200, 201]
        overtime_id = response.json().get("id")

        # 2. 加班打卡
        overtime_punches = [
            {
                "employee_id": test_employee.id,
                "punch_time": f"{date.today()} 18:00:00",
                "punch_type": "overtime_start",
                "punch_method": "fingerprint",
            },
            {
                "employee_id": test_employee.id,
                "punch_time": f"{date.today()} 21:00:00",
                "punch_type": "overtime_end",
                "punch_method": "fingerprint",
            },
        ]

        for punch in overtime_punches:
            response = client.post("/api/v1/hr/attendance/punch", json=punch, headers=auth_headers)
            assert response.status_code in [200, 201]

        # 3. 查询加班记录
        response = client.get(
            f"/api/v1/hr/overtime-records/{overtime_id}", headers=auth_headers
        )
        assert response.status_code in [200, 404]

    def test_attendance_statistics(
        self, client: TestClient, db: Session, auth_headers, test_employee
    ):
        """测试：考勤统计（HR 侧未接入；兼容壳统计/列表/导出契约）"""
        # 1. HR 侧个人月度统计入口不存在
        stats_params = {
            "employee_id": test_employee.id,
            "year": date.today().year,
            "month": date.today().month,
        }
        response = client.get(
            "/api/v1/hr/attendance/statistics", params=stats_params, headers=auth_headers
        )
        assert response.status_code == 404

        # 2. 兼容壳统计返回全 0 + 未接入标记
        response = client.get("/api/v1/admin/attendance/statistics", headers=auth_headers)
        assert response.status_code == 200
        stats = response.json()
        for key in ("total", "present", "leave", "late", "earlyLeave", "absence"):
            assert stats[key] == 0
        assert stats["attendanceRate"] == 0.0
        assert stats["departments"] == []
        assert stats["attendance_data_available"] is False
        assert stats["source"] == "attendance-not-configured"
        assert isinstance(stats["employee_total"], int)

        # 3. 兼容壳列表返回显式空状态
        response = client.get(
            "/api/v1/admin/attendance", params={"date": str(date.today())}, headers=auth_headers
        )
        assert response.status_code == 200
        listing = response.json()
        assert listing["items"] == []
        assert listing["total"] == 0
        assert listing["date"] == str(date.today())
        assert listing["attendance_data_available"] is False
        assert listing["source"] == "attendance-not-configured"

        # 4. 导出只有表头，不含合成数据行
        response = client.get("/api/v1/admin/attendance/export", headers=auth_headers)
        assert response.status_code == 200
        lines = [line for line in response.text.splitlines() if line.strip()]
        assert lines == [
            "department,total,present,leave,late,earlyLeave,absence,attendanceRate"
        ]

    def test_attendance_anomaly_handling(
        self, client: TestClient, db: Session, auth_headers, test_employee
    ):
        """测试：考勤异常处理（检测/查询/处理入口均未接入）"""
        # 1. 异常检测入口不存在
        anomaly_detection_request = {
            "detection_date": str(date.today()),
            "detection_type": ["missing_punch", "late", "early_leave"],
            "department_id": 1,
        }
        response = client.post(
            "/api/v1/hr/attendance/detect-anomalies",
            json=anomaly_detection_request,
            headers=auth_headers,
        )
        assert response.status_code == 404

        # 2. 异常列表入口不存在
        response = client.get(
            f"/api/v1/hr/attendance/anomalies?date={date.today()}&status=pending",
            headers=auth_headers,
        )
        assert response.status_code == 404

        # 3. 异常处理入口不存在
        response = client.post(
            "/api/v1/hr/attendance/handle-anomaly",
            json={"handling_action": "deduct_salary", "handled_by": test_employee.id + 1},
            headers=auth_headers,
        )
        assert response.status_code == 404

        # 4. 兼容壳没有异常记录可读：单条记录查询 501
        response = client.get("/api/v1/admin/attendance/1", headers=auth_headers)
        assert response.status_code == 501
        assert "尚未接入" in response.json()["message"]

        # 5. 静态路由未被 /{record_id} 捕获
        response = client.get("/api/v1/admin/attendance/statistics", headers=auth_headers)
        assert response.status_code == 200
        assert response.json()["late"] == 0
        assert response.json()["earlyLeave"] == 0

    @pytest.mark.xfail(strict=False, reason=UNIMPLEMENTED_REASON)
    def test_flexible_working_attendance(
        self, client: TestClient, db: Session, auth_headers, test_employee
    ):
        """测试：弹性工作制考勤"""
        # 1. 设置员工为弹性工作制
        flexible_setting = {
            "employee_id": test_employee.id,
            "work_mode": "flexible",
            "core_work_hours": {"start": "10:00:00", "end": "16:00:00"},
            "min_daily_hours": 8.0,
            "effective_date": str(date.today()),
        }

        response = client.post(
            "/api/v1/hr/work-mode-settings", json=flexible_setting, headers=auth_headers
        )
        assert response.status_code in [200, 201]

        # 2. 弹性打卡记录
        flexible_punches = [
            {
                "employee_id": test_employee.id,
                "punch_time": f"{date.today()} 09:30:00",
                "punch_type": "clock_in",
                "work_mode": "flexible",
            },
            {
                "employee_id": test_employee.id,
                "punch_time": f"{date.today()} 18:30:00",
                "punch_type": "clock_out",
                "work_mode": "flexible",
            },
        ]

        for punch in flexible_punches:
            response = client.post("/api/v1/hr/attendance/punch", json=punch, headers=auth_headers)
            assert response.status_code in [200, 201]

        # 3. 验证弹性工作时长
        response = client.get(
            f"/api/v1/hr/attendance/work-hours?employee_id={test_employee.id}&date={date.today()}",
            headers=auth_headers,
        )
        assert response.status_code in [200, 404]
