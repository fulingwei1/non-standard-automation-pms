# -*- coding: utf-8 -*-
"""
工时API异常分支测试

补充工时管理端点的异常处理分支测试,提升分支覆盖率
"""

import pytest
from datetime import date, timedelta
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings


class TestTimesheetListErrorBranches:
    """工时列表端点异常分支测试"""

    def test_list_timesheets_no_token(self, client: TestClient):
        """无Token访问"""
        response = client.get(f"{settings.API_V1_PREFIX}/timesheet/records")
        assert response.status_code == 401

    def test_list_timesheets_invalid_token(self, client: TestClient):
        """无效Token"""
        response = client.get(
            f"{settings.API_V1_PREFIX}/timesheet/records",
            headers={"Authorization": "Bearer invalid_token"},
        )
        assert response.status_code == 401

    def test_list_timesheets_invalid_date_format(
        self, client: TestClient, admin_token: str
    ):
        """无效日期格式"""
        if not admin_token:
            pytest.skip("Admin token not available")

        response = client.get(
            f"{settings.API_V1_PREFIX}/timesheet/records",
            params={"start_date": "invalid-date"},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert response.status_code in [400, 422]

    def test_list_timesheets_end_before_start(
        self, client: TestClient, admin_token: str
    ):
        """结束日期早于开始日期"""
        if not admin_token:
            pytest.skip("Admin token not available")

        response = client.get(
            f"{settings.API_V1_PREFIX}/timesheet/records",
            params={"start_date": "2025-12-31", "end_date": "2025-01-01"},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        # 可能返回空结果或验证错误
        assert response.status_code in [200, 400, 422]

    def test_list_timesheets_invalid_page(self, client: TestClient, admin_token: str):
        """无效页码"""
        if not admin_token:
            pytest.skip("Admin token not available")

        response = client.get(
            f"{settings.API_V1_PREFIX}/timesheet/records",
            params={"page": -1},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert response.status_code in [400, 422]

    def test_list_timesheets_excessive_page_size(
        self, client: TestClient, admin_token: str
    ):
        """超大分页"""
        if not admin_token:
            pytest.skip("Admin token not available")

        response = client.get(
            f"{settings.API_V1_PREFIX}/timesheet/records",
            params={"page_size": 10000},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert response.status_code in [200, 400, 422]


class TestCreateTimesheetErrorBranches:
    """创建工时记录端点异常分支测试"""

    def test_create_timesheet_no_token(self, client: TestClient):
        """无Token创建"""
        response = client.post(
            f"{settings.API_V1_PREFIX}/timesheet/records",
            json={"work_date": date.today().isoformat(), "hours": 8.0},
        )
        assert response.status_code == 401

    def test_create_timesheet_missing_required_field(
        self, client: TestClient, admin_token: str
    ):
        """缺少必填字段"""
        if not admin_token:
            pytest.skip("Admin token not available")

        response = client.post(
            f"{settings.API_V1_PREFIX}/timesheet/records",
            json={},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert response.status_code == 422

    def test_create_timesheet_missing_project_id(
        self, client: TestClient, admin_token: str
    ):
        """缺少项目ID"""
        if not admin_token:
            pytest.skip("Admin token not available")

        response = client.post(
            f"{settings.API_V1_PREFIX}/timesheet/records",
            json={"work_date": date.today().isoformat(), "hours": 8.0},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert response.status_code == 422

    def test_create_timesheet_missing_work_date(
        self, client: TestClient, admin_token: str
    ):
        """缺少工作日期"""
        if not admin_token:
            pytest.skip("Admin token not available")

        response = client.post(
            f"{settings.API_V1_PREFIX}/timesheet/records",
            json={"project_id": 1, "hours": 8.0},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert response.status_code == 422

    def test_create_timesheet_missing_hours(self, client: TestClient, admin_token: str):
        """缺少工时"""
        if not admin_token:
            pytest.skip("Admin token not available")

        response = client.post(
            f"{settings.API_V1_PREFIX}/timesheet/records",
            json={"project_id": 1, "work_date": date.today().isoformat()},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert response.status_code == 422

    def test_create_timesheet_invalid_project_id(
        self, client: TestClient, admin_token: str
    ):
        """项目不存在"""
        if not admin_token:
            pytest.skip("Admin token not available")

        response = client.post(
            f"{settings.API_V1_PREFIX}/timesheet/records",
            json={
                "project_id": 999999,
                "work_date": date.today().isoformat(),
                "hours": 8.0,
            },
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert response.status_code in [400, 404, 422]

    @pytest.mark.parametrize(
        "invalid_hours",
        [
            -1,  # 负数
            0,  # 零
            25,  # 超过24小时
            100,  # 明显超出
            0.001,  # 过小
        ],
    )
    def test_create_timesheet_invalid_hours(
        self, client: TestClient, admin_token: str, invalid_hours: float
    ):
        """无效工时数"""
        if not admin_token:
            pytest.skip("Admin token not available")

        response = client.post(
            f"{settings.API_V1_PREFIX}/timesheet/records",
            json={
                "project_id": 1,
                "work_date": date.today().isoformat(),
                "hours": invalid_hours,
            },
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert response.status_code in [400, 422]

    def test_create_timesheet_future_date(self, client: TestClient, admin_token: str):
        """未来日期"""
        if not admin_token:
            pytest.skip("Admin token not available")

        future_date = (date.today() + timedelta(days=30)).isoformat()
        response = client.post(
            f"{settings.API_V1_PREFIX}/timesheet/records",
            json={"project_id": 1, "work_date": future_date, "hours": 8.0},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        # 可能允许或禁止
        assert response.status_code in [200, 201, 400, 422]

    def test_create_timesheet_duplicate(self, client, company_auth_headers):
        """同一时段的报工不能在两个去向各算一次。"""
        url = f"{settings.API_V1_PREFIX}/timesheet/records"
        record = dict(
            other_category="ADMIN",
            work_date="2061-05-12",
            work_hours=2,
            work_type="NORMAL",
            description="内控培训",
            start_at="08:15",
            end_at="10:15",
        )
        first = client.post(url, json=record, headers=company_auth_headers)
        assert first.status_code == 201, first.text
        again = client.post(
            url,
            json=dict(record, other_category="INDIRECT"),
            headers=company_auth_headers,
        )
        assert again.status_code == 409 and "重叠" in again.json()["message"]
        assert (
            client.get(
                url + "/" + str(first.json()["id"]), headers=company_auth_headers
            ).json()["work_hours"]
            == "2.00"
        )

    def test_create_timesheet_invalid_work_type(
        self, client: TestClient, admin_token: str
    ):
        """无效工作类型"""
        if not admin_token:
            pytest.skip("Admin token not available")

        response = client.post(
            f"{settings.API_V1_PREFIX}/timesheet/records",
            json={
                "project_id": 1,
                "work_date": date.today().isoformat(),
                "hours": 8.0,
                "work_type": "INVALID_TYPE",
            },
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert response.status_code == 422


class TestGetTimesheetErrorBranches:
    """获取工时详情端点异常分支测试"""

    def test_get_timesheet_no_token(self, client: TestClient):
        """无Token访问"""
        response = client.get(f"{settings.API_V1_PREFIX}/timesheet/records/1")
        assert response.status_code == 401

    def test_get_timesheet_not_found(self, client: TestClient, admin_token: str):
        """工时记录不存在"""
        if not admin_token:
            pytest.skip("Admin token not available")

        response = client.get(
            f"{settings.API_V1_PREFIX}/timesheet/records/999999",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert response.status_code == 404

    def test_get_timesheet_invalid_id_format(
        self, client: TestClient, admin_token: str
    ):
        """无效ID格式"""
        if not admin_token:
            pytest.skip("Admin token not available")

        response = client.get(
            f"{settings.API_V1_PREFIX}/timesheet/records/invalid",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert response.status_code == 422


class TestUpdateTimesheetErrorBranches:
    """更新工时记录端点异常分支测试"""

    def test_update_timesheet_no_token(self, client: TestClient):
        """无Token更新"""
        response = client.put(
            f"{settings.API_V1_PREFIX}/timesheet/records/1", json={"work_hours": 6.0}
        )
        assert response.status_code == 401

    def test_update_timesheet_not_found(self, client: TestClient, admin_token: str):
        """更新不存在的工时"""
        if not admin_token:
            pytest.skip("Admin token not available")

        response = client.put(
            f"{settings.API_V1_PREFIX}/timesheet/records/999999",
            json={"work_hours": 6.0},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert response.status_code == 404

    def test_update_timesheet_invalid_hours(self, client, company_auth_headers):
        url = f"{settings.API_V1_PREFIX}/timesheet/records"
        record = dict(
            other_category="SALES",
            work_date="2061-05-13",
            work_hours=2,
            description="售前技术沟通",
        )
        first = client.post(url, json=record, headers=company_auth_headers)
        assert first.status_code == 201
        path = url + "/" + str(first.json()["id"])
        for data in ({"work_hours": -5}, {"hours": -5}, {"work_hours": "1.112"}):
            assert (
                client.put(path, json=data, headers=company_auth_headers).status_code
                == 422
            )
        assert (
            client.get(path, headers=company_auth_headers).json()["work_hours"] == "2.00"
        )

    def test_update_timesheet_already_approved(
        self, client, company_auth_headers, db_session
    ):
        url, row, reviewer_headers, owner_headers = (
            TestTimesheetApprovalErrorBranches._approval(
                client, db_session, company_auth_headers
            )
        )
        assert (
            client.post(
                url, headers=reviewer_headers, json=dict(action="APPROVE")
            ).status_code
            == 200
        )
        db_session.refresh(row)
        assert row.status == "APPROVED"
        old_id = row.id
        original = row.hours
        response = client.put(
            f"{settings.API_V1_PREFIX}/timesheet/records/{old_id}",
            headers=owner_headers,
            json={"work_hours": 6},
        )
        assert response.status_code in (400, 403, 409)
        db_session.refresh(row)
        assert row.hours == original and row.status == "APPROVED"


class TestDeleteTimesheetErrorBranches:
    """删除工时记录端点异常分支测试"""

    def test_delete_timesheet_no_token(self, client: TestClient):
        """无Token删除"""
        response = client.delete(f"{settings.API_V1_PREFIX}/timesheet/records/1")
        assert response.status_code == 401

    def test_delete_timesheet_not_found(self, client: TestClient, admin_token: str):
        """删除不存在的工时"""
        if not admin_token:
            pytest.skip("Admin token not available")

        response = client.delete(
            f"{settings.API_V1_PREFIX}/timesheet/records/999999",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert response.status_code == 404

    def test_delete_timesheet_already_approved(
        self, client, company_auth_headers, db_session
    ):
        url, row, reviewer_headers, owner_headers = (
            TestTimesheetApprovalErrorBranches._approval(
                client, db_session, company_auth_headers
            )
        )
        assert (
            client.post(
                url, headers=reviewer_headers, json=dict(action="APPROVE")
            ).status_code
            == 200
        )
        db_session.refresh(row)
        assert row.status == "APPROVED"
        old_id = row.id
        original = row.hours
        response = client.delete(
            f"{settings.API_V1_PREFIX}/timesheet/records/{old_id}",
            headers=owner_headers,
        )
        assert response.status_code in (400, 403, 409)
        db_session.refresh(row)
        assert row.hours == original and row.status == "APPROVED"


class TestTimesheetApprovalErrorBranches:
    """工时审批端点异常分支测试"""

    def test_approve_timesheet_no_token(self, client: TestClient):
        """无Token审批"""
        response = client.post(f"{settings.API_V1_PREFIX}/timesheet/1/approve")
        assert response.status_code == 401

    def test_approve_timesheet_no_permission(
        self, client: TestClient, admin_token: str
    ):
        """无审批权限"""
        # 这需要一个没有审批权限的用户token
        # 这里用admin token测试,可能会通过
        if not admin_token:
            pytest.skip("Admin token not available")

        response = client.post(
            f"{settings.API_V1_PREFIX}/timesheet/1/approve",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        # 如果admin有权限会通过,否则403
        assert response.status_code in [200, 403, 404]

    def test_approve_timesheet_not_found(self, client: TestClient, admin_token: str):
        """审批不存在的工时"""
        if not admin_token:
            pytest.skip("Admin token not available")

        response = client.post(
            f"{settings.API_V1_PREFIX}/timesheet/999999/approve",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert response.status_code == 404

    @staticmethod
    def _approval(client, db, headers):
        from app.models.user import User
        from app.models.timesheet import Timesheet
        from app.models.approval import ApprovalTask, ApprovalInstance
        from tests.integration.test_presale_lifecycle import _employee
        from app.utils.init_approval_data import init_timesheet_approval_seeds
        from uuid import uuid4

        admin = db.query(User).filter_by(username="admin").one()
        from tests.helpers.company_tenant import resolve_company_tenant_id

        tid = resolve_company_tenant_id(db, admin)
        init_timesheet_approval_seeds(db, tenant_id=tid)
        sample = dict(
            archive=dict(user=admin, suffix=uuid4().hex[:9], tenant_id=tid),
            people={},
            headers={},
        )
        _employee(
            db, client, sample, "submit_time", ["timesheet:read", "timesheet:create"]
        )
        h = sample["headers"]["submit_time"]
        first = client.post(
            f"{settings.API_V1_PREFIX}/timesheet/records",
            headers=h,
            json=dict(
                other_category="INDIRECT",
                description="工序检查",
                work_date="2061-05-15",
                work_hours=2,
            ),
        )
        assert first.status_code == 201
        timesheet_id = first.json()["id"]
        submit = client.post(
            f"{settings.API_V1_PREFIX}/timesheet/workflow/submit",
            headers=h,
            json=dict(timesheet_ids=[timesheet_id]),
        )
        assert submit.status_code == 200, submit.text
        db.expire_all()
        row = (
            db.query(ApprovalTask)
            .join(ApprovalInstance, ApprovalTask.instance_id == ApprovalInstance.id)
            .filter(
                ApprovalInstance.entity_type == "TIMESHEET",
                ApprovalInstance.entity_id == timesheet_id,
                ApprovalTask.status == "PENDING",
            )
            .one()
        )
        reviewer = db.query(User).filter_by(id=row.assignee_id).one()
        assert reviewer.tenant_id == tid
        assert reviewer.id != sample["people"]["submit_time"].id
        from app.core.security import create_access_token

        reviewer_headers = {
            "Authorization": "Bearer "
            + create_access_token(data={"sub": str(reviewer.id)})
        }
        return (
            f"{settings.API_V1_PREFIX}/timesheet/workflow/tasks/{row.id}/action",
            db.get(Timesheet, timesheet_id),
            reviewer_headers,
            h,
        )

    def test_approve_timesheet_already_approved(
        self, client, company_auth_headers, db_session
    ):
        url, entry, reviewer_headers, _owner_headers = self._approval(
            client, db_session, company_auth_headers
        )
        assert (
            client.post(
                url, headers=reviewer_headers, json=dict(action="APPROVE")
            ).status_code
            == 200
        )
        db_session.refresh(entry)
        assert entry.status == "APPROVED"
        when = entry.approve_time
        duplicate = client.post(
            url, headers=reviewer_headers, json=dict(action="APPROVE")
        )
        assert duplicate.status_code == 400
        db_session.refresh(entry)
        assert when and entry.approve_time == when

    def test_reject_timesheet_no_reason(self, client, company_auth_headers, db_session):
        url, entry, reviewer_headers, _owner_headers = self._approval(
            client, db_session, company_auth_headers
        )
        response = client.post(
            url, headers=reviewer_headers, json=dict(action="REJECT")
        )
        assert response.status_code == 400
        db_session.refresh(entry)
        assert entry.status == "SUBMITTED"
        response = client.post(
            url,
            headers=reviewer_headers,
            json=dict(action="REJECT", comment="请补工单号"),
        )
        assert response.status_code == 200
        db_session.refresh(entry)
        assert entry.status == "REJECTED"


class TestTimesheetStatisticsErrorBranches:
    """工时统计端点异常分支测试"""

    def test_statistics_no_token(self, client: TestClient):
        """无Token访问统计"""
        response = client.get(f"{settings.API_V1_PREFIX}/timesheet/statistics")
        assert response.status_code == 401

    def test_statistics_invalid_date_range(self, client: TestClient, admin_token: str):
        """无效日期范围"""
        if not admin_token:
            pytest.skip("Admin token not available")

        response = client.get(
            f"{settings.API_V1_PREFIX}/timesheet/statistics",
            params={"start_date": "invalid", "end_date": "2025-12-31"},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert response.status_code in [400, 422]

    def test_weekly_view_invalid_week(self, client: TestClient, admin_token: str):
        """无效周数"""
        if not admin_token:
            pytest.skip("Admin token not available")

        response = client.get(
            f"{settings.API_V1_PREFIX}/timesheet/weekly/week",
            params={"week_start": "invalid"},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert response.status_code in [400, 422]
