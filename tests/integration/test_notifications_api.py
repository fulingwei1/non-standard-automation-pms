# -*- coding: utf-8 -*-
"""
Integration tests for Notifications API
Covers: app/api/v1/endpoints/notifications/{crud_refactored,settings}.py

生产现状（2026-12-14 核实）：

- `/api/v1/notifications` 前缀下只有 8 条路由：`GET /`、`GET /unread-count`、
  `GET|PUT /settings`、`PUT /batch-read`、`PUT /read-all`、
  `PUT /{notification_id}/read`、`DELETE /{notification_id}`。
- **没有 `GET /{notification_id}` 详情接口**：GET 打到该路径时路径能匹配 DELETE
  路由，Starlette 返回 405 Method Not Allowed（不是 404/422）。
- 列表是分页结构 `{items, total, page, page_size, pages}`，按 `created_at` 倒序；
  写操作与未读计数走统一响应 `{success, code, message, data}`；
  `settings` 返回裸对象（`response_model=NotificationSettingsResponse`）。
- 无 token 时 401 来自认证中间件（`error_code=MISSING_TOKEN`），在路由匹配之前
  就拦截，因此 401 用例验证的是中间件而不是端点依赖。

因此：详情相关 3 条标 `xfail(strict=False)`；其余全部写真断言。
"""

from datetime import datetime, timedelta

import pytest

DETAIL_UNIMPLEMENTED_REASON = (
    "生产未实现通知详情接口：/api/v1/notifications/{notification_id} 只注册了 "
    "DELETE 与 PUT .../read，GET 该路径返回 405 Method Not Allowed"
)


def _auth(admin_token):
    return {"Authorization": f"Bearer {admin_token}"}


@pytest.fixture
def current_user_id(client, admin_token):
    """当前登录用户（admin）的 id，避免硬编码 user_id=1。"""
    response = client.get("/api/v1/auth/me", headers=_auth(admin_token))
    assert response.status_code == 200
    return response.json()["id"]


@pytest.fixture(autouse=True)
def clean_notifications(db_session, current_user_id):
    """
    每个用例前后清掉当前用户的通知与通知设置。

    `db_session` 只回滚未提交的改动（conftest.py:694-695），用例里 `commit()`
    过的数据会跨用例、跨文件残留；不清场就无法断言精确的 total / count。
    """
    from app.models.notification import Notification, NotificationSettings

    def _purge():
        db_session.query(Notification).filter(
            Notification.user_id == current_user_id
        ).delete()
        db_session.query(NotificationSettings).filter(
            NotificationSettings.user_id == current_user_id
        ).delete()
        db_session.commit()

    _purge()
    yield
    _purge()


def _create_notification(db_session, user_id, **overrides):
    """在库里建一条通知并返回。"""
    from app.models.notification import Notification

    payload = {
        "title": "测试通知",
        "content": "测试通知内容",
        "notification_type": "SYSTEM",
        "user_id": user_id,
        "is_read": False,
        "created_at": datetime.now(),
    }
    payload.update(overrides)
    notification = Notification(**payload)
    db_session.add(notification)
    db_session.commit()
    db_session.refresh(notification)
    return notification


class TestNotificationsAPI:
    """通知管理API集成测试"""

    def test_list_notifications(self, client, admin_token, db_session, current_user_id):
        """测试获取通知列表：分页结构 + 字段回显 + created_at 倒序"""
        base = datetime.now()
        created = [
            _create_notification(
                db_session,
                current_user_id,
                title=f"通知{i}",
                created_at=base - timedelta(minutes=i),
            )
            for i in (1, 2, 3)
        ]

        response = client.get("/api/v1/notifications/", headers=_auth(admin_token))
        assert response.status_code == 200
        data = response.json()
        assert set(data) == {"items", "total", "page", "page_size", "pages"}
        assert data["total"] == 3
        assert data["page"] == 1
        assert data["pages"] == 1
        assert len(data["items"]) == 3

        # 默认按 created_at 倒序：最新建的（minutes=1）排最前
        assert [item["id"] for item in data["items"]] == [
            created[0].id,
            created[1].id,
            created[2].id,
        ]

        item = data["items"][0]
        assert item["user_id"] == current_user_id
        assert item["title"] == "通知1"
        assert item["content"] == "测试通知内容"
        assert item["notification_type"] == "SYSTEM"
        assert item["is_read"] is False
        assert item["read_at"] is None
        assert item["priority"] == "NORMAL"

    def test_list_notifications_with_pagination(
        self, client, admin_token, db_session, current_user_id
    ):
        """测试分页参数：page_size 生效、pages 计算、翻页不重不漏"""
        base = datetime.now()
        created = [
            _create_notification(
                db_session,
                current_user_id,
                title=f"分页通知{i}",
                created_at=base - timedelta(minutes=i),
            )
            for i in range(1, 13)
        ]

        response = client.get(
            "/api/v1/notifications/?page=1&page_size=10", headers=_auth(admin_token)
        )
        assert response.status_code == 200
        page1 = response.json()
        assert page1["page"] == 1
        assert page1["page_size"] == 10
        assert page1["total"] == 12
        assert page1["pages"] == 2
        assert len(page1["items"]) == 10

        response = client.get(
            "/api/v1/notifications/?page=2&page_size=10", headers=_auth(admin_token)
        )
        assert response.status_code == 200
        page2 = response.json()
        assert page2["page"] == 2
        assert page2["total"] == 12
        assert len(page2["items"]) == 2

        ids1 = [item["id"] for item in page1["items"]]
        ids2 = [item["id"] for item in page2["items"]]
        assert set(ids1).isdisjoint(ids2)
        assert sorted(ids1 + ids2) == sorted(n.id for n in created)

    def test_list_notifications_with_filters(
        self, client, admin_token, db_session, current_user_id
    ):
        """测试已读状态过滤：命中与不命中都校验"""
        unread = [
            _create_notification(db_session, current_user_id, title=f"未读{i}")
            for i in (1, 2)
        ]
        read = _create_notification(
            db_session, current_user_id, title="已读1", is_read=True
        )

        response = client.get(
            "/api/v1/notifications/?is_read=false", headers=_auth(admin_token)
        )
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 2
        assert all(item["is_read"] is False for item in data["items"])
        assert {item["id"] for item in data["items"]} == {n.id for n in unread}
        assert read.id not in {item["id"] for item in data["items"]}

        response = client.get(
            "/api/v1/notifications/?is_read=true", headers=_auth(admin_token)
        )
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert [item["id"] for item in data["items"]] == [read.id]

        response = client.get("/api/v1/notifications/", headers=_auth(admin_token))
        assert response.status_code == 200
        assert response.json()["total"] == 3

    def test_list_notifications_by_type(
        self, client, admin_token, db_session, current_user_id
    ):
        """测试按类型与优先级筛选"""
        system = _create_notification(
            db_session, current_user_id, title="系统通知", notification_type="SYSTEM"
        )
        task = _create_notification(
            db_session,
            current_user_id,
            title="任务通知",
            notification_type="TASK_ASSIGNED",
            priority="HIGH",
        )

        response = client.get(
            "/api/v1/notifications/?notification_type=SYSTEM", headers=_auth(admin_token)
        )
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert [item["id"] for item in data["items"]] == [system.id]

        response = client.get(
            "/api/v1/notifications/?notification_type=TASK_ASSIGNED",
            headers=_auth(admin_token),
        )
        assert response.status_code == 200
        assert [item["id"] for item in response.json()["items"]] == [task.id]

        response = client.get(
            "/api/v1/notifications/?priority=HIGH", headers=_auth(admin_token)
        )
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert [item["id"] for item in data["items"]] == [task.id]

        # 类型 + 优先级组合过滤
        response = client.get(
            "/api/v1/notifications/?notification_type=SYSTEM&priority=HIGH",
            headers=_auth(admin_token),
        )
        assert response.status_code == 200
        assert response.json()["total"] == 0

    @pytest.mark.xfail(strict=False, reason=DETAIL_UNIMPLEMENTED_REASON)
    def test_get_notification_detail(self, client, admin_token, db_session, current_user_id):
        """测试获取通知详情（生产未实现，GET 该路径返回 405）"""
        notification = _create_notification(db_session, current_user_id)

        response = client.get(
            f"/api/v1/notifications/{notification.id}", headers=_auth(admin_token)
        )
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == notification.id
        assert data["title"] == notification.title

    @pytest.mark.xfail(strict=False, reason=DETAIL_UNIMPLEMENTED_REASON)
    def test_get_notification_not_found(self, client, admin_token):
        """测试获取不存在的通知（生产未实现，GET 该路径返回 405）"""
        response = client.get(
            "/api/v1/notifications/999999", headers=_auth(admin_token)
        )
        assert response.status_code == 404

    def test_mark_notification_read(self, client, admin_token, db_session, current_user_id):
        """测试标记通知已读：统一响应 + 落库状态 + 幂等"""
        notification = _create_notification(db_session, current_user_id)

        response = client.put(
            f"/api/v1/notifications/{notification.id}/read", headers=_auth(admin_token)
        )
        assert response.status_code == 200
        body = response.json()
        assert body["success"] is True
        assert body["code"] == 200
        assert body["message"] == "通知已标记为已读"
        assert body["data"] is None

        db_session.expire_all()
        refreshed = db_session.get(type(notification), notification.id)
        assert refreshed.is_read is True
        first_read_at = refreshed.read_at
        assert first_read_at is not None

        # 重复标记是幂等的，不会改写 read_at
        response = client.put(
            f"/api/v1/notifications/{notification.id}/read", headers=_auth(admin_token)
        )
        assert response.status_code == 200
        db_session.expire_all()
        again = db_session.get(type(notification), notification.id)
        assert again.read_at == first_read_at

    def test_mark_notification_read_not_found(self, client, admin_token):
        """测试标记不存在的通知已读"""
        response = client.put(
            "/api/v1/notifications/999999/read", headers=_auth(admin_token)
        )
        assert response.status_code == 404
        assert response.json()["message"] == "通知不存在"

    def test_mark_all_notifications_read(
        self, client, admin_token, db_session, current_user_id
    ):
        """测试标记所有通知已读：count 只统计未读条数"""
        unread = [
            _create_notification(db_session, current_user_id, title=f"未读{i}")
            for i in (1, 2, 3)
        ]
        already_read = _create_notification(
            db_session, current_user_id, title="已读", is_read=True
        )

        response = client.put("/api/v1/notifications/read-all", headers=_auth(admin_token))
        assert response.status_code == 200
        body = response.json()
        assert body["success"] is True
        assert body["data"] == {"count": 3}
        assert "已标记 3 条通知为已读" in body["message"]

        db_session.expire_all()
        for notification in unread + [already_read]:
            refreshed = db_session.get(type(notification), notification.id)
            assert refreshed.is_read is True

        # 再次调用没有未读可标记
        response = client.put("/api/v1/notifications/read-all", headers=_auth(admin_token))
        assert response.status_code == 200
        assert response.json()["data"] == {"count": 0}

    def test_batch_mark_read(self, client, admin_token, db_session, current_user_id):
        """测试批量标记已读：正常 / 空列表 / 部分不存在三种契约"""
        notifications = [
            _create_notification(db_session, current_user_id, title=f"批量{i}")
            for i in (1, 2)
        ]
        ids = [n.id for n in notifications]

        response = client.put(
            "/api/v1/notifications/batch-read",
            json={"notification_ids": ids},
            headers=_auth(admin_token),
        )
        assert response.status_code == 200
        body = response.json()
        assert body["data"] == {"count": 2}
        assert "已标记 2 条通知为已读" in body["message"]

        db_session.expire_all()
        for notification in notifications:
            assert db_session.get(type(notification), notification.id).is_read is True

        response = client.put(
            "/api/v1/notifications/batch-read",
            json={"notification_ids": []},
            headers=_auth(admin_token),
        )
        assert response.status_code == 400
        assert response.json()["message"] == "通知ID列表不能为空"

        response = client.put(
            "/api/v1/notifications/batch-read",
            json={"notification_ids": [ids[0], 999999]},
            headers=_auth(admin_token),
        )
        assert response.status_code == 400
        assert response.json()["message"] == "部分通知不存在或不属于当前用户"

    def test_delete_notification(self, client, admin_token, db_session, current_user_id):
        """测试删除通知：统一响应 + 记录确实消失 + 重复删除 404"""
        from app.models.notification import Notification

        notification = _create_notification(db_session, current_user_id)
        notification_id = notification.id

        response = client.delete(
            f"/api/v1/notifications/{notification_id}", headers=_auth(admin_token)
        )
        assert response.status_code == 200
        body = response.json()
        assert body["success"] is True
        assert body["message"] == "通知已删除"
        assert body["data"] is None

        # 记录确实从库里消失；用 id 查，不触碰已过期实例的属性
        db_session.expire_all()
        assert (
            db_session.query(Notification)
            .filter(Notification.id == notification_id)
            .count()
            == 0
        )

        response = client.delete(
            f"/api/v1/notifications/{notification_id}", headers=_auth(admin_token)
        )
        assert response.status_code == 404
        assert response.json()["message"] == "通知不存在"

    def test_delete_notification_not_found(self, client, admin_token):
        """测试删除不存在的通知"""
        response = client.delete(
            "/api/v1/notifications/999999", headers=_auth(admin_token)
        )
        assert response.status_code == 404
        assert response.json()["message"] == "通知不存在"


class TestNotificationsAPIAuth:
    """
    通知API认证测试

    401 由认证中间件在路由匹配之前返回（`error_code=MISSING_TOKEN`），
    所以这些用例验证的是中间件，而不是各端点的依赖。
    """

    def test_list_notifications_without_token(self, client):
        """测试无token访问"""
        response = client.get("/api/v1/notifications/")
        assert response.status_code == 401
        assert response.json()["error_code"] == "MISSING_TOKEN"

    def test_get_notification_without_token(self, client):
        """测试无token获取详情（中间件先拦截，与详情端点不存在无关）"""
        response = client.get("/api/v1/notifications/1")
        assert response.status_code == 401
        assert response.json()["error_code"] == "MISSING_TOKEN"

    def test_mark_read_without_token(self, client):
        """测试无token标记已读"""
        response = client.put("/api/v1/notifications/1/read")
        assert response.status_code == 401

    def test_delete_without_token(self, client):
        """测试无token删除"""
        response = client.delete("/api/v1/notifications/1")
        assert response.status_code == 401

    def test_batch_read_without_token(self, client):
        """测试无token批量标记已读"""
        response = client.put(
            "/api/v1/notifications/batch-read", json={"notification_ids": [1]}
        )
        assert response.status_code == 401

    def test_settings_without_token(self, client):
        """测试无token读取通知设置"""
        response = client.get("/api/v1/notifications/settings")
        assert response.status_code == 401


class TestNotificationsAPIValidation:
    """通知API验证测试"""

    def test_invalid_notification_type(self, client, admin_token, db_session, current_user_id):
        """测试无效通知类型：生产不做枚举校验，返回 200 空列表"""
        _create_notification(db_session, current_user_id, notification_type="SYSTEM")

        response = client.get(
            "/api/v1/notifications/?notification_type=INVALID", headers=_auth(admin_token)
        )
        assert response.status_code == 200
        data = response.json()
        assert data["items"] == []
        assert data["total"] == 0

    def test_unread_filter_with_invalid_value(self, client, admin_token):
        """测试无效的已读状态过滤：is_read 不是布尔值，返回 422"""
        response = client.get(
            "/api/v1/notifications/?is_read=invalid", headers=_auth(admin_token)
        )
        assert response.status_code == 422
        assert response.json()["code"] == "VALIDATION_ERROR"

    def test_batch_read_missing_field(self, client, admin_token):
        """测试批量标记已读缺必填字段：返回 422"""
        response = client.put(
            "/api/v1/notifications/batch-read", json={}, headers=_auth(admin_token)
        )
        assert response.status_code == 422

    @pytest.mark.xfail(strict=False, reason=DETAIL_UNIMPLEMENTED_REASON)
    def test_get_notification_invalid_id(self, client, admin_token):
        """测试无效的通知ID（生产未实现，GET 该路径返回 405）"""
        response = client.get("/api/v1/notifications/-1", headers=_auth(admin_token))
        assert response.status_code in [404, 422]


class TestNotificationsAPIUnreadCount:
    """通知未读计数测试"""

    def test_get_unread_count(self, client, admin_token, db_session, current_user_id):
        """测试获取未读通知数量：取值在统一响应的 data 下"""
        unread = [
            _create_notification(db_session, current_user_id, title=f"未读{i}")
            for i in (1, 2)
        ]
        _create_notification(db_session, current_user_id, title="已读", is_read=True)

        response = client.get(
            "/api/v1/notifications/unread-count", headers=_auth(admin_token)
        )
        assert response.status_code == 200
        body = response.json()
        assert body["success"] is True
        assert body["code"] == 200
        assert body["message"] == "获取未读数量成功"
        assert body["data"] == {"unread_count": 2}

        # 标记一条已读后计数减一
        response = client.put(
            f"/api/v1/notifications/{unread[0].id}/read", headers=_auth(admin_token)
        )
        assert response.status_code == 200

        response = client.get(
            "/api/v1/notifications/unread-count", headers=_auth(admin_token)
        )
        assert response.status_code == 200
        assert response.json()["data"] == {"unread_count": 1}

        # 全部已读后归零
        response = client.put("/api/v1/notifications/read-all", headers=_auth(admin_token))
        assert response.status_code == 200

        response = client.get(
            "/api/v1/notifications/unread-count", headers=_auth(admin_token)
        )
        assert response.status_code == 200
        assert response.json()["data"] == {"unread_count": 0}


class TestNotificationsAPISettings:
    """通知设置（用户偏好）测试"""

    def test_get_notification_settings(self, client, admin_token, current_user_id):
        """测试获取通知设置：首次读取自动创建默认设置"""
        response = client.get("/api/v1/notifications/settings", headers=_auth(admin_token))
        assert response.status_code == 200
        data = response.json()
        assert data["user_id"] == current_user_id
        assert isinstance(data["id"], int)
        for field in (
            "email_enabled",
            "sms_enabled",
            "wechat_enabled",
            "system_enabled",
            "task_notifications",
            "approval_notifications",
            "alert_notifications",
            "issue_notifications",
            "project_notifications",
        ):
            assert isinstance(data[field], bool)
        assert data["quiet_hours_start"] is None
        assert data["quiet_hours_end"] is None

    def test_update_notification_settings(self, client, admin_token):
        """测试更新通知设置：回显 + 再读一致"""
        payload = {
            "sms_enabled": True,
            "email_enabled": False,
            "quiet_hours_start": "22:00",
            "quiet_hours_end": "07:00",
        }
        response = client.put(
            "/api/v1/notifications/settings", json=payload, headers=_auth(admin_token)
        )
        assert response.status_code == 200
        data = response.json()
        assert data["sms_enabled"] is True
        assert data["email_enabled"] is False
        assert data["quiet_hours_start"] == "22:00"
        assert data["quiet_hours_end"] == "07:00"
        # 未提交的字段保持默认
        assert data["wechat_enabled"] is True

        response = client.get("/api/v1/notifications/settings", headers=_auth(admin_token))
        assert response.status_code == 200
        reread = response.json()
        assert reread["id"] == data["id"]
        assert reread["sms_enabled"] is True
        assert reread["email_enabled"] is False
        assert reread["quiet_hours_start"] == "22:00"
        assert reread["quiet_hours_end"] == "07:00"
