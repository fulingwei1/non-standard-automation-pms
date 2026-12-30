# -*- coding: utf-8 -*-
"""
工时管理模块 API 集成测试

覆盖（模块实际挂载在 `/api/v1/timesheet`，另有一整套同构路由在
`/api/v1/timesheet-reminders`）：
- 工时记录 CRUD：`/timesheet/records`
- 工时统计：`/timesheet/statistics`、`/timesheet/statistics/my-summary`
- 待审核列表：`/timesheet/pending/pending-approval`
- 审批流程：`/timesheet/workflow/submit`、`/workflow/pending-tasks`、
  `/workflow/{id}/status`、`/workflow/{id}/history`
- 工时报表：`/timesheet/reports/summary`、`/timesheet/reports/detail`

生产现状（2026-12-14 核实）：

- 统计与报表**只统计 `status == "APPROVED"` 的工时**
  （`statistics.py:71`、`reports.py:44`、`reports.py:128`）。DRAFT / SUBMITTED
  记录不会计入，所以未审批时统计与报表返回全 0 / 空是设计行为，不是缺陷；
  `monthly/month-summary` 与 `weekly/week` 不带该过滤，会返回未审批工时。
- `GET /timesheet/statistics` 返回裸对象（数值是字符串）；`my-summary`、
  `reports/*`、`workflow/*` 返回统一响应 `{success, code, message, data}`；
  `reports/*` 的 `year` / `month` 必填，缺了返 422。
- `POST /timesheet/records` 返回 **201** 裸对象，`status=DRAFT`、
  `is_billable` 恒为 true、`work_hours` 是字符串（如 `"8.00"`）。

工时提交使用统一审批任务，待办过滤掉本人填报的工时。不同账号办理在人工月结集成测试覆盖。
"""

from datetime import date, timedelta

import pytest


def _auth(company_admin_token):
    return {"Authorization": f"Bearer {company_admin_token}"}


@pytest.fixture
def current_user_id(client, company_admin_token):
    """当前登录用户（admin）的 id。"""
    response = client.get("/api/v1/auth/me", headers=_auth(company_admin_token))
    assert response.status_code == 200
    return response.json()["id"]


@pytest.fixture(autouse=True)
def stamp_company_project(db_session, test_project, company_admin):
    """工时只能记到本公司项目。工厂对象已脱离会话，必须按主键回写。"""
    from app.models.project import Project

    row = db_session.get(Project, test_project.id)
    assert row is not None
    if row.tenant_id != company_admin.tenant_id:
        row.tenant_id = company_admin.tenant_id
        db_session.commit()
    test_project.tenant_id = company_admin.tenant_id


@pytest.fixture(autouse=True)
def clean_timesheets(db_session):
    """
    每个用例前后清空工时表。

    `db_session` 只回滚未提交的改动（conftest.py:694-695），用例里 `commit()`
    过的数据会跨用例、跨文件残留；统计与报表的口径依赖 `status == "APPROVED"`，
    残留数据会让断言不稳定。
    """
    from app.models.approval import ApprovalInstance, ApprovalTask
    from app.models.payroll_cost import LaborTimeLink
    from app.models.timesheet import Timesheet

    def _purge():
        # 提交审批会生成 TIMESHEET 审批实例与任务，一并清掉，
        # 否则 pending-tasks 会累积本文件前面用例留下的任务
        instance_ids = [
            row.id
            for row in db_session.query(ApprovalInstance.id).filter(
                ApprovalInstance.entity_type == "TIMESHEET"
            )
        ]
        if instance_ids:
            from app.models.approval import (
                ApprovalActionLog,
                ApprovalCarbonCopy,
                ApprovalComment,
                ApprovalCountersignResult,
            )

            for model in (
                ApprovalTask,
                ApprovalActionLog,
                ApprovalComment,
                ApprovalCarbonCopy,
                ApprovalCountersignResult,
            ):
                db_session.query(model).filter(
                    model.instance_id.in_(instance_ids)
                ).delete(synchronize_session=False)
            db_session.query(ApprovalInstance).filter(
                ApprovalInstance.id.in_(instance_ids)
            ).delete(synchronize_session=False)
        # db_session 关闭了 SQLite 外键，删工时不会级联清掉起止时段。
        # 残留 link 会在工时编号复用后挡住普通草稿的工时修改。
        db_session.query(LaborTimeLink).delete()
        db_session.query(Timesheet).delete()
        db_session.commit()

    _purge()
    yield
    _purge()


def _payload(project_id, **overrides):
    payload = {
        "project_id": project_id,
        "work_date": date.today().isoformat(),
        "work_hours": 8.0,
        "work_type": "NORMAL",
        "description": "完成了FCT设备的整体技术方案设计",
    }
    payload.update(overrides)
    return payload


def _timesheet_node_snapshot(db_session):
    """记下工时审批节点，便于用例结束后还原，避免污染后续文件。"""
    from app.models.approval import ApprovalNodeDefinition

    return [
        (node.id, node.approver_type, node.approver_config, node.is_active)
        for node in db_session.query(ApprovalNodeDefinition).filter(
            ApprovalNodeDefinition.node_code == "TIMESHEET_MANAGER_APPROVAL"
        )
    ]


def _restore_timesheet_nodes(db_session, snapshot):
    """把工时审批节点恢复为用例开始前的办理人配置。"""
    from app.models.approval import ApprovalNodeDefinition

    saved = {row[0]: row for row in snapshot}
    for node in db_session.query(ApprovalNodeDefinition).filter(
        ApprovalNodeDefinition.node_code == "TIMESHEET_MANAGER_APPROVAL"
    ):
        row = saved.get(node.id)
        if not row:
            continue
        _, node.approver_type, node.approver_config, node.is_active = row
    db_session.commit()


@pytest.fixture
def independent_pm(db_session, pm_user):
    """将工时审批改到项目经理，用例结束后恢复原节点。"""
    snapshot = _timesheet_node_snapshot(db_session)
    _ensure_independent_approver(db_session, pm_user.id)
    yield pm_user
    _restore_timesheet_nodes(db_session, snapshot)


@pytest.fixture
def sole_admin_approver(db_session, current_user_id):
    """把唯一办理人设为发起人本人，用于断言自审提交被拒绝。"""
    snapshot = _timesheet_node_snapshot(db_session)
    _ensure_independent_approver(db_session, current_user_id)
    yield current_user_id
    _restore_timesheet_nodes(db_session, snapshot)


def _ensure_independent_approver(db_session, approver_id: int):
    """将本公司工时审批节点设为独立审批人，避免发起人=唯一审批人死锁。"""
    from app.models.approval import ApprovalNodeDefinition
    from app.models.user import ApiPermission, Role, RoleApiPermission, User, UserRole

    nodes = (
        db_session.query(ApprovalNodeDefinition)
        .filter(ApprovalNodeDefinition.node_code == "TIMESHEET_MANAGER_APPROVAL")
        .all()
    )
    for node in nodes:
        node.approver_type = "FIXED_USER"
        node.approver_config = {"user_ids": [approver_id]}
        node.is_active = True

    # 独立审批人需要能读取待办与办理审批。
    user = db_session.get(User, approver_id)
    role = db_session.query(Role).filter(Role.role_code == "PROJECT_MANAGER").first()
    if user and role:
        if not db_session.query(UserRole).filter_by(
            user_id=user.id, role_id=role.id
        ).first():
            db_session.add(UserRole(user_id=user.id, role_id=role.id))
        for code, name in (
            ("timesheet:read", "工时查看"),
            ("timesheet:approve", "工时审批"),
        ):
            perm = db_session.query(ApiPermission).filter_by(perm_code=code).first()
            if not perm:
                perm = ApiPermission(
                    perm_code=code, perm_name=name, module="timesheet", is_active=True
                )
                db_session.add(perm)
                db_session.flush()
            if not db_session.query(RoleApiPermission).filter_by(
                role_id=role.id, permission_id=perm.id
            ).first():
                db_session.add(
                    RoleApiPermission(role_id=role.id, permission_id=perm.id)
                )
    db_session.commit()


def _create_record(client, company_admin_token, project_id, **overrides):
    """创建一条工时记录并返回响应体（断言 201）。"""
    response = client.post(
        "/api/v1/timesheet/records",
        json=_payload(project_id, **overrides),
        headers=_auth(company_admin_token),
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.integration
class TestTimesheetRecordsAPI:
    """工时记录 API 测试"""

    def test_get_records_list(self, client, company_admin_token, test_project, current_user_id):
        """测试获取工时记录列表：分页结构 + 字段回显"""
        created = [
            _create_record(client, company_admin_token, test_project.id, description=f"记录{i}")
            for i in (1, 2, 3)
        ]

        response = client.get(
            "/api/v1/timesheet/records?page=1&page_size=20", headers=_auth(company_admin_token)
        )
        assert response.status_code == 200
        data = response.json()
        assert set(data) == {"items", "total", "page", "page_size", "pages"}
        assert data["total"] == 3
        assert data["page"] == 1
        assert data["page_size"] == 20
        assert data["pages"] == 1
        assert {item["id"] for item in data["items"]} == {r["id"] for r in created}

        item = data["items"][0]
        assert item["user_id"] == current_user_id
        assert item["project_id"] == test_project.id
        assert item["work_date"] == date.today().isoformat()
        assert item["work_hours"] == "8.00"
        assert item["work_type"] == "NORMAL"
        assert item["is_billable"] is True
        assert item["status"] == "DRAFT"
        assert item["approved_by"] is None

    def test_get_records_list_pagination(self, client, company_admin_token, test_project):
        """测试分页：page_size 生效、pages 计算、翻页不重不漏"""
        created = [
            _create_record(client, company_admin_token, test_project.id, description=f"分页{i}", work_hours=1)
            for i in range(12)
        ]

        page1 = client.get(
            "/api/v1/timesheet/records?page=1&page_size=5", headers=_auth(company_admin_token)
        )
        assert page1.status_code == 200
        data1 = page1.json()
        assert data1["page"] == 1
        assert data1["page_size"] == 5
        assert data1["total"] == 12
        assert data1["pages"] == 3
        assert len(data1["items"]) == 5

        page3 = client.get(
            "/api/v1/timesheet/records?page=3&page_size=5", headers=_auth(company_admin_token)
        )
        assert page3.status_code == 200
        data3 = page3.json()
        assert data3["page"] == 3
        assert len(data3["items"]) == 2

        ids1 = {item["id"] for item in data1["items"]}
        ids3 = {item["id"] for item in data3["items"]}
        assert ids1.isdisjoint(ids3)
        assert ids1 | ids3 <= {r["id"] for r in created}

    def test_create_timesheet_record(self, client, company_admin_token, test_project, current_user_id):
        """测试创建工时记录：201 + 裸对象回显 + 详情可查"""
        record = _create_record(client, company_admin_token, test_project.id)
        assert isinstance(record["id"], int)
        assert record["user_id"] == current_user_id
        assert record["project_id"] == test_project.id
        assert record["work_date"] == date.today().isoformat()
        assert record["work_hours"] == "8.00"
        assert record["work_type"] == "NORMAL"
        assert record["description"] == "完成了FCT设备的整体技术方案设计"
        assert record["is_billable"] is True
        assert record["status"] == "DRAFT"
        assert record["approved_by"] is None
        assert record["approved_at"] is None

        response = client.get(
            f"/api/v1/timesheet/records/{record['id']}", headers=_auth(company_admin_token)
        )
        assert response.status_code == 200
        assert response.json()["id"] == record["id"]

    def test_create_timesheet_record_validation(self, client, company_admin_token, test_project):
        """测试创建校验：缺必填字段 422、work_hours 必须大于 0"""
        response = client.post(
            "/api/v1/timesheet/records",
            json={"project_id": test_project.id},
            headers=_auth(company_admin_token),
        )
        assert response.status_code == 422
        assert response.json()["code"] == "VALIDATION_ERROR"

        for hours in (0, -1.0):
            response = client.post(
                "/api/v1/timesheet/records",
                json=_payload(test_project.id, work_hours=hours),
                headers=_auth(company_admin_token),
            )
            assert response.status_code == 422
            assert response.json()["code"] == "VALIDATION_ERROR"

    def test_get_record_detail(self, client, company_admin_token, test_project):
        """测试获取工时记录详情：存在 200、不存在 404"""
        record = _create_record(client, company_admin_token, test_project.id)

        response = client.get(
            f"/api/v1/timesheet/records/{record['id']}", headers=_auth(company_admin_token)
        )
        assert response.status_code == 200
        assert response.json()["description"] == "完成了FCT设备的整体技术方案设计"

        response = client.get(
            "/api/v1/timesheet/records/999999", headers=_auth(company_admin_token)
        )
        assert response.status_code == 404
        assert response.json()["message"] == "工时记录不存在"

    def test_update_record(self, client, company_admin_token, test_project):
        """测试更新工时记录：回显 + 详情同步 + 不存在 404"""
        record = _create_record(client, company_admin_token, test_project.id)

        response = client.put(
            f"/api/v1/timesheet/records/{record['id']}",
            json={"work_hours": 6.0, "description": "方案设计（修订）"},
            headers=_auth(company_admin_token),
        )
        assert response.status_code == 200
        updated = response.json()
        assert updated["id"] == record["id"]
        assert updated["work_hours"] == "6.00"
        assert updated["description"] == "方案设计（修订）"
        assert updated["status"] == "DRAFT"

        response = client.get(
            f"/api/v1/timesheet/records/{record['id']}", headers=_auth(company_admin_token)
        )
        assert response.status_code == 200
        assert response.json()["work_hours"] == "6.00"

        response = client.put(
            "/api/v1/timesheet/records/999999",
            json={"work_hours": 1.0},
            headers=_auth(company_admin_token),
        )
        assert response.status_code == 404
        assert response.json()["message"] == "工时记录不存在"

    def test_delete_draft_record(self, client, company_admin_token, test_project):
        """测试删除草稿工时：200 + 记录确实消失"""
        record = _create_record(client, company_admin_token, test_project.id)

        response = client.delete(
            f"/api/v1/timesheet/records/{record['id']}", headers=_auth(company_admin_token)
        )
        assert response.status_code == 200
        assert response.json()["message"] == "工时记录已删除"

        response = client.get(
            f"/api/v1/timesheet/records/{record['id']}", headers=_auth(company_admin_token)
        )
        assert response.status_code == 404


@pytest.mark.integration
class TestTimesheetStatisticsAPI:
    """工时统计 API 测试"""

    def test_get_timesheet_statistics(self, client, company_admin_token, test_project):
        """测试获取工时统计：裸对象 + 未审批工时不计入"""
        _create_record(client, company_admin_token, test_project.id)

        response = client.get("/api/v1/timesheet/statistics", headers=_auth(company_admin_token))
        assert response.status_code == 200
        data = response.json()
        assert set(data) == {
            "total_hours",
            "billable_hours",
            "by_user",
            "by_project",
            "by_date",
            "by_work_type",
        }
        # 只统计 APPROVED：刚建的 DRAFT 记录不计入
        assert data["total_hours"] == "0"
        assert data["billable_hours"] == "0"
        assert data["by_user"] == {}
        assert data["by_project"] == {}
        assert data["by_date"] == {}
        assert data["by_work_type"] == {}

        # 日期区间是可选参数，带上同样不改变口径
        start = (date.today() - timedelta(days=30)).isoformat()
        response = client.get(
            f"/api/v1/timesheet/statistics?start_date={start}&end_date={date.today().isoformat()}",
            headers=_auth(company_admin_token),
        )
        assert response.status_code == 200
        assert response.json()["total_hours"] == "0"

    def test_get_my_summary(self, client, company_admin_token, test_project, current_user_id):
        """测试获取个人工时汇总：统一响应 + 未审批不计入"""
        _create_record(client, company_admin_token, test_project.id)

        response = client.get(
            "/api/v1/timesheet/statistics/my-summary", headers=_auth(company_admin_token)
        )
        assert response.status_code == 200
        body = response.json()
        assert body["success"] is True
        assert body["code"] == 200
        data = body["data"]
        assert data["user_id"] == current_user_id
        assert data["total_hours"] == 0.0
        assert data["billable_hours"] == 0.0
        assert data["non_billable_hours"] == 0.0
        assert data["by_project"] == {}
        assert data["by_date"] == {}
        assert data["by_work_type"] == {}
        assert data["start_date"] is None
        assert data["end_date"] is None


@pytest.mark.integration
class TestTimesheetPendingAPI:
    """待审核工时 API 测试"""

    def test_get_pending_approval(
        self, client, company_admin_token, test_project, independent_pm, pm_auth_headers
    ):
        """
        待审核列表只列独立审批人可办理的单据，本人提交不进入本人可审批清单。
        """
        record = _create_record(client, company_admin_token, test_project.id)
        response = client.post(
            "/api/v1/timesheet/workflow/submit",
            json={"timesheet_ids": [record["id"]]},
            headers=_auth(company_admin_token),
        )
        assert response.status_code == 200

        # 发起人本人看不到待办
        response = client.get(
            "/api/v1/timesheet/pending/pending-approval?page=1&page_size=20",
            headers=_auth(company_admin_token),
        )
        assert response.status_code == 200
        data = response.json()
        assert set(data) == {"items", "total", "page", "page_size", "pages"}
        assert data["items"] == []
        assert data["total"] == 0

        # 独立审批人可以看到
        response = client.get(
            "/api/v1/timesheet/pending/pending-approval?page=1&page_size=20",
            headers=pm_auth_headers,
        )
        assert response.status_code == 200
        assert response.json()["total"] >= 1

    def test_sole_admin_self_submit_rejected(
        self, client, company_admin_token, test_project, sole_admin_approver
    ):
        """单管理员自审会被拒绝，避免无人可审死锁。"""
        record = _create_record(client, company_admin_token, test_project.id)
        response = client.post(
            "/api/v1/timesheet/workflow/submit",
            json={"timesheet_ids": [record["id"]]},
            headers=_auth(company_admin_token),
        )
        assert response.status_code == 400
        assert "独立审批人" in response.json()["message"]


@pytest.mark.integration
class TestTimesheetWorkflowAPI:
    """工时审批流程 API 测试"""

    def test_submit_timesheets(
        self, client, company_admin_token, test_project, independent_pm
    ):
        """测试提交工时审批：成功计数 + 状态变 SUBMITTED + 出现审批任务"""
        record = _create_record(client, company_admin_token, test_project.id)

        response = client.post(
            "/api/v1/timesheet/workflow/submit",
            json={"timesheet_ids": [record["id"]]},
            headers=_auth(company_admin_token),
        )
        assert response.status_code == 200
        body = response.json()
        assert body["success"] is True
        assert body["message"] == "提交完成：成功 1 条"
        assert body["data"] == {"success_count": 1, "failed_count": 0, "failed_items": []}

        response = client.get(
            f"/api/v1/timesheet/workflow/{record['id']}/status", headers=_auth(company_admin_token)
        )
        assert response.status_code == 200
        status_data = response.json()["data"]
        assert status_data["timesheet_id"] == record["id"]
        assert status_data["timesheet_status"] == "SUBMITTED"

        response = client.get(
            f"/api/v1/timesheet/records/{record['id']}", headers=_auth(company_admin_token)
        )
        assert response.status_code == 200
        assert response.json()["status"] == "SUBMITTED"

    def test_submit_validation(
        self, client, company_admin_token, test_project, independent_pm
    ):
        """测试提交校验：空列表 / 记录不存在 / 重复提交 / 缺字段"""
        response = client.post(
            "/api/v1/timesheet/workflow/submit",
            json={"timesheet_ids": []},
            headers=_auth(company_admin_token),
        )
        assert response.status_code == 400
        assert response.json()["message"] == "请选择要提交的工时记录"

        response = client.post(
            "/api/v1/timesheet/workflow/submit",
            json={"timesheet_ids": [999999]},
            headers=_auth(company_admin_token),
        )
        assert response.status_code == 400
        assert response.json()["message"] == "提交失败: 工时记录不存在"

        record = _create_record(client, company_admin_token, test_project.id)
        response = client.post(
            "/api/v1/timesheet/workflow/submit",
            json={"timesheet_ids": [record["id"]]},
            headers=_auth(company_admin_token),
        )
        assert response.status_code == 200

        response = client.post(
            "/api/v1/timesheet/workflow/submit",
            json={"timesheet_ids": [record["id"]]},
            headers=_auth(company_admin_token),
        )
        assert response.status_code == 400
        assert (
            response.json()["message"] == "提交失败: 当前状态(SUBMITTED)不允许提交审批"
        )

        response = client.post(
            "/api/v1/timesheet/workflow/submit", json={}, headers=_auth(company_admin_token)
        )
        assert response.status_code == 422

    def test_get_pending_tasks(
        self, client, company_admin_token, test_project, independent_pm, pm_auth_headers
    ):
        """测试待审批任务列表：提交后独立审批人可见该工时任务"""
        record = _create_record(client, company_admin_token, test_project.id)
        response = client.post(
            "/api/v1/timesheet/workflow/submit",
            json={"timesheet_ids": [record["id"]]},
            headers=_auth(company_admin_token),
        )
        assert response.status_code == 200

        response = client.get(
            "/api/v1/timesheet/workflow/pending-tasks?page=1&page_size=20",
            headers=pm_auth_headers,
        )
        assert response.status_code == 200
        data = response.json()["data"]
        assert data["page"] == 1
        assert data["page_size"] == 20
        assert isinstance(data["items"], list)

        mine = [item for item in data["items"] if item["entity_id"] == record["id"]]
        assert len(mine) == 1
        task = mine[0]
        assert task["title"] == f"TIMESHEET审批 - {record['id']}"
        assert task["timesheet"]["id"] == record["id"]
        assert task["timesheet"]["hours"] == 8.0
        assert task["instance_no"].startswith("AP")

    def test_get_workflow_history(self, client, company_admin_token, test_project):
        """测试审批历史：统一响应 + history 是列表"""
        record = _create_record(client, company_admin_token, test_project.id)

        response = client.get(
            f"/api/v1/timesheet/workflow/{record['id']}/history", headers=_auth(company_admin_token)
        )
        assert response.status_code == 200
        body = response.json()
        assert body["success"] is True
        assert isinstance(body["data"]["history"], list)

    def test_delete_submitted_record_rejected(
        self, client, company_admin_token, test_project, independent_pm
    ):
        """测试删除已提交工时：400 + 记录仍在"""
        record = _create_record(client, company_admin_token, test_project.id)
        response = client.post(
            "/api/v1/timesheet/workflow/submit",
            json={"timesheet_ids": [record["id"]]},
            headers=_auth(company_admin_token),
        )
        assert response.status_code == 200

        response = client.delete(
            f"/api/v1/timesheet/records/{record['id']}", headers=_auth(company_admin_token)
        )
        assert response.status_code == 400
        assert response.json()["message"] == "已提交或已批准的工时记录不能删除"

        response = client.get(
            f"/api/v1/timesheet/records/{record['id']}", headers=_auth(company_admin_token)
        )
        assert response.status_code == 200
        assert response.json()["status"] == "SUBMITTED"


@pytest.mark.integration
class TestTimesheetReportsAPI:
    """工时报表 API 测试"""

    def test_get_reports_summary(self, client, company_admin_token, test_project):
        """测试获取工时报表汇总：统一响应 + 未审批工时不计入"""
        _create_record(client, company_admin_token, test_project.id)
        today = date.today()

        response = client.get(
            f"/api/v1/timesheet/reports/summary?year={today.year}&month={today.month}",
            headers=_auth(company_admin_token),
        )
        assert response.status_code == 200
        body = response.json()
        assert body["success"] is True
        assert body["code"] == 200
        data = body["data"]
        assert set(data) == {
            "year",
            "month",
            "total_hours",
            "total_users",
            "total_records",
            "total_projects",
            "department_id",
            "users",
        }
        assert data["year"] == today.year
        assert data["month"] == today.month
        # 只统计 APPROVED
        assert data["total_hours"] == 0.0
        assert data["total_users"] == 0
        assert data["total_records"] == 0
        assert data["total_projects"] == 0
        assert data["department_id"] is None
        assert data["users"] == []

    def test_get_reports_summary_missing_params(self, client, company_admin_token):
        """测试报表汇总缺必填参数：422"""
        response = client.get(
            "/api/v1/timesheet/reports/summary", headers=_auth(company_admin_token)
        )
        assert response.status_code == 422
        assert response.json()["code"] == "VALIDATION_ERROR"

    def test_get_reports_detail(self, client, company_admin_token, test_project):
        """测试获取工时报表明细：统一响应 + 未审批工时不计入"""
        _create_record(client, company_admin_token, test_project.id)
        today = date.today()

        response = client.get(
            f"/api/v1/timesheet/reports/detail?year={today.year}&month={today.month}",
            headers=_auth(company_admin_token),
        )
        assert response.status_code == 200
        body = response.json()
        assert body["success"] is True
        data = body["data"]
        assert set(data) == {"year", "month", "records"}
        assert data["year"] == today.year
        assert data["month"] == today.month
        assert data["records"] == []

    def test_get_reports_detail_missing_params(self, client, company_admin_token):
        """测试报表明细缺必填参数：422"""
        response = client.get(
            "/api/v1/timesheet/reports/detail", headers=_auth(company_admin_token)
        )
        assert response.status_code == 422
        assert response.json()["code"] == "VALIDATION_ERROR"


@pytest.mark.integration
class TestTimesheetAuthAPI:
    """
    工时 API 认证测试

    401 由认证中间件在路由匹配之前返回（`error_code=MISSING_TOKEN`）。
    """

    @pytest.mark.parametrize(
        "method,url",
        [
            ("GET", "/api/v1/timesheet/records"),
            ("GET", "/api/v1/timesheet/statistics"),
            ("GET", "/api/v1/timesheet/reports/summary?year=2026&month=12"),
            ("GET", "/api/v1/timesheet/workflow/pending-tasks"),
        ],
    )
    def test_without_token(self, client, method, url):
        """测试无 token 访问：401"""
        response = client.request(method, url)
        assert response.status_code == 401
        assert response.json()["error_code"] == "MISSING_TOKEN"
