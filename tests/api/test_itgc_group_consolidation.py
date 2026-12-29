# -*- coding: utf-8 -*-
"""ITGC / 集团合并抵消 API 测试：SOD、超期告警、差异计算、借贷平衡、三级签审、租户隔离。"""

from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.itgc_group_consolidation import ItgcChangeRequest
from app.models.user import User
from app.services.itgc_group_consolidation.constants import compute_backup_alert

ROOT = f"{settings.API_V1_PREFIX}/itgc-group-consolidation"


@pytest.fixture
def igc_headers(admin_auth_headers):
    if not admin_auth_headers:
        pytest.skip("Admin headers not available")
    return admin_auth_headers


@pytest.fixture
def igc_admin(db_session: Session):
    user = db_session.query(User).filter_by(username="admin").first()
    if not user:
        pytest.skip("admin 用户不存在")
    if user.tenant_id is None:
        tenant_user = (
            db_session.query(User)
            .filter(User.tenant_id.isnot(None))
            .order_by(User.id)
            .first()
        )
        if tenant_user:
            return tenant_user
    return user


def _user(db: Session, tenant_id: int, suffix: str, name: str) -> User:
    u = User(
        username=f"{name}_{suffix}",
        password_hash="x",
        is_active=True,
        tenant_id=tenant_id,
        real_name=name,
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


class TestItgcChangeSod:
    def test_deploy_sod_and_evidence_required(
        self, client: TestClient, igc_headers, igc_admin, db_session: Session
    ):
        tid = igc_admin.tenant_id
        if not tid:
            pytest.skip("需要租户用户")
        suffix = uuid4().hex[:6]
        dev = _user(db_session, tid, suffix, "dev")
        tester = _user(db_session, tid, suffix, "tester")
        deployer = _user(db_session, tid, suffix, "deployer")

        res = client.post(
            f"{ROOT}/changes",
            json={
                "change_no": f"CHG-{suffix}",
                "title": "上线补丁",
                "requester_id": igc_admin.id,
                "developer_id": dev.id,
                "tester_id": tester.id,
                "rollback_plan": "回滚上一版本",
            },
            headers=igc_headers,
        )
        assert res.status_code == 200, res.text
        change_id = res.json()["id"]

        # SOD: 开发人 = 发布人
        res = client.post(
            f"{ROOT}/changes/{change_id}/deploy",
            json={
                "deployer_id": dev.id,
                "test_evidence_path": "/evidence/test.pdf",
            },
            headers=igc_headers,
        )
        assert res.status_code == 422, res.text
        assert "SOD" in res.json()["detail"]

        # 无测试证据
        res = client.post(
            f"{ROOT}/changes/{change_id}/deploy",
            json={"deployer_id": deployer.id, "test_evidence_path": "  "},
            headers=igc_headers,
        )
        assert res.status_code == 422, res.text
        assert "测试验证" in res.json()["detail"]

        # 正常上线
        res = client.post(
            f"{ROOT}/changes/{change_id}/deploy",
            json={
                "deployer_id": deployer.id,
                "test_evidence_path": "/evidence/test.pdf",
                "test_evidence_summary": "用例全部通过",
            },
            headers=igc_headers,
        )
        assert res.status_code == 200, res.text
        assert res.json()["status"] == "DEPLOYED"


class TestBackupAlert:
    def test_overdue_backup_alert_red(
        self, client: TestClient, igc_headers, igc_admin, db_session: Session
    ):
        tid = igc_admin.tenant_id
        if not tid:
            pytest.skip("需要租户用户")
        assert compute_backup_alert(None, None) == "RED"
        overdue = date.today() - timedelta(days=1)
        assert compute_backup_alert(overdue - timedelta(days=90), overdue) == "RED"

        res = client.post(
            f"{ROOT}/backup-drills",
            json={
                "backup_object": "PMS-DB",
                "backup_cycle": "DAILY",
                "last_backup_status": "OK",
                "last_drill_at": str(date.today() - timedelta(days=120)),
                "next_drill_due": str(date.today() - timedelta(days=30)),
            },
            headers=igc_headers,
        )
        assert res.status_code == 200, res.text
        assert res.json()["alert_status"] == "RED"

        res = client.get(
            f"{ROOT}/backup-drills",
            params={"alert_only": True},
            headers=igc_headers,
        )
        assert res.status_code == 200, res.text
        assert any(i["alert_status"] == "RED" for i in res.json()["items"])


class TestInventoryAndFx:
    def test_inventory_diff_and_fx_adj(
        self, client: TestClient, igc_headers, igc_admin
    ):
        if not igc_admin.tenant_id:
            pytest.skip("需要租户用户")
        period = "2026-06"
        suffix = uuid4().hex[:4]

        res = client.post(
            f"{ROOT}/inventory-recons",
            json={
                "period": period,
                "entity_code": f"CN-{suffix}",
                "entity_name": "母公司",
                "pms_balance": "1000.00",
                "gl_1403": "400.00",
                "gl_1405": "300.00",
                "gl_1406": "200.00",
                "diff_provisional": "50.00",
                "diff_in_transit": "30.00",
                "diff_goods_issued": "20.00",
                "diff_stocktake_loss": "0",
                "diff_other": "0",
            },
            headers=igc_headers,
        )
        assert res.status_code == 200, res.text
        body = res.json()
        assert Decimal(body["gl_total"]) == Decimal("900.00")
        assert Decimal(body["difference_amount"]) == Decimal("100.00")

        res = client.post(
            f"{ROOT}/fx-bank-recons",
            json={
                "period": period,
                "entity_code": f"HK-{suffix}",
                "entity_name": "博纳香港",
                "currency": "HKD",
                "bank_account": f"HK-ACC-{suffix}",
                "book_fx_balance": "1000.00",
                "closing_rate": "0.92000000",
                "book_cny": "900.00",
                "bank_confirm_balance": "990.00",
            },
            headers=igc_headers,
        )
        assert res.status_code == 200, res.text
        fx = res.json()
        assert Decimal(fx["expected_cny"]) == Decimal("920.00")
        assert Decimal(fx["fx_gain_loss_adj"]) == Decimal("20.00")
        assert Decimal(fx["bank_diff"]) == Decimal("10.00")


class TestEliminationBalanceAndChecklist:
    def test_unbalanced_post_blocked_and_three_level_sign(
        self, client: TestClient, igc_headers, igc_admin, db_session: Session
    ):
        tid = igc_admin.tenant_id
        if not tid:
            pytest.skip("需要租户用户")
        period = "2026-06"
        suffix = uuid4().hex[:6]
        preparer = _user(db_session, tid, suffix, "prep")
        manager = _user(db_session, tid, suffix, "mgr")
        cfo = _user(db_session, tid, suffix, "cfo")

        # 不平衡抵消
        res = client.post(
            f"{ROOT}/eliminations",
            json={
                "period": period,
                "elim_no": f"EL-{suffix}-1",
                "elim_type": "AR_AP",
                "description": "内部往来",
                "lines": [
                    {
                        "account_code": "1122",
                        "account_name": "应收",
                        "debit": "100.00",
                        "credit": "0",
                    },
                    {
                        "account_code": "2202",
                        "account_name": "应付",
                        "debit": "0",
                        "credit": "80.00",
                    },
                ],
            },
            headers=igc_headers,
        )
        assert res.status_code == 200, res.text
        unbalanced_id = res.json()["id"]
        assert res.json()["is_balanced"] is False

        res = client.post(
            f"{ROOT}/eliminations/{unbalanced_id}/post", headers=igc_headers
        )
        assert res.status_code == 422, res.text
        assert "借贷不平衡" in res.json()["detail"]

        # 平衡抵消可过账锁稿
        res = client.post(
            f"{ROOT}/eliminations",
            json={
                "period": period,
                "elim_no": f"EL-{suffix}-2",
                "elim_type": "EQUITY",
                "description": "长期股权投资抵消",
                "lines": [
                    {
                        "account_code": "4001",
                        "debit": "500.00",
                        "credit": "0",
                    },
                    {
                        "account_code": "1601",
                        "debit": "0",
                        "credit": "500.00",
                    },
                ],
            },
            headers=igc_headers,
        )
        assert res.status_code == 200, res.text
        bal_id = res.json()["id"]
        assert res.json()["is_balanced"] is True

        res = client.post(f"{ROOT}/eliminations/{bal_id}/post", headers=igc_headers)
        assert res.status_code == 200, res.text
        assert res.json()["status"] == "POSTED"
        res = client.post(f"{ROOT}/eliminations/{bal_id}/lock", headers=igc_headers)
        assert res.status_code == 200, res.text
        assert res.json()["status"] == "LOCKED"

        # 三级签审
        res = client.get(f"{ROOT}/checklists/{period}", headers=igc_headers)
        assert res.status_code == 200, res.text
        items = res.json()["items"]
        assert len(items) == 8
        item_id = items[0]["id"]

        res = client.post(
            f"{ROOT}/checklists/{item_id}/sign",
            json={"role": "preparer", "signer_id": preparer.id},
            headers=igc_headers,
        )
        assert res.status_code == 200, res.text
        assert res.json()["status"] == "PREPARED"

        # SOD: 财务经理 = 制表人
        res = client.post(
            f"{ROOT}/checklists/{item_id}/sign",
            json={"role": "finance_manager", "signer_id": preparer.id},
            headers=igc_headers,
        )
        assert res.status_code == 422, res.text

        res = client.post(
            f"{ROOT}/checklists/{item_id}/sign",
            json={"role": "finance_manager", "signer_id": manager.id},
            headers=igc_headers,
        )
        assert res.status_code == 200, res.text
        assert res.json()["status"] == "MANAGER_SIGNED"

        res = client.post(
            f"{ROOT}/checklists/{item_id}/sign",
            json={"role": "cfo", "signer_id": cfo.id},
            headers=igc_headers,
        )
        assert res.status_code == 200, res.text
        assert res.json()["status"] == "CFO_SIGNED"


class TestTenantIsolationAndExport:
    def test_tenant_isolation_and_export(
        self, client: TestClient, igc_headers, igc_admin, db_session: Session
    ):
        tid = igc_admin.tenant_id
        if not tid:
            pytest.skip("需要租户用户")
        suffix = uuid4().hex[:6]
        other_tid = tid + 99999

        # 直接写入其他租户变更单
        foreign = ItgcChangeRequest(
            tenant_id=other_tid,
            change_no=f"FOREIGN-{suffix}",
            title="外租户变更",
            requester_id=igc_admin.id,
            developer_id=igc_admin.id,
            status="DRAFT",
        )
        db_session.add(foreign)
        db_session.commit()
        db_session.refresh(foreign)

        res = client.get(f"{ROOT}/changes", headers=igc_headers)
        assert res.status_code == 200, res.text
        ids = {i["id"] for i in res.json()["items"]}
        assert foreign.id not in ids

        # 部署外租户记录应 404
        res = client.post(
            f"{ROOT}/changes/{foreign.id}/deploy",
            json={
                "deployer_id": igc_admin.id,
                "test_evidence_path": "/x.pdf",
            },
            headers=igc_headers,
        )
        assert res.status_code == 404, res.text

        period = "2026-06"
        res = client.get(
            f"{ROOT}/export/{period}",
            params={"format": "json"},
            headers=igc_headers,
        )
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["format"] == "json"
        assert "itgc" in body["sections"]
        assert "inventory_fx" in body["sections"]
        assert "group_finance" in body["sections"]

        res = client.get(
            f"{ROOT}/export/{period}",
            params={"format": "csv"},
            headers=igc_headers,
        )
        assert res.status_code == 200, res.text
        assert "text/csv" in res.headers.get("content-type", "")


class TestPrivilegedOpGuard:
    def test_execute_without_approval_blocked(
        self, client: TestClient, igc_headers, igc_admin, db_session: Session
    ):
        tid = igc_admin.tenant_id
        if not tid:
            pytest.skip("需要租户用户")
        suffix = uuid4().hex[:6]
        requester = _user(db_session, tid, suffix, "req")
        approver = _user(db_session, tid, suffix, "appr")
        reviewer = _user(db_session, tid, suffix, "rev")

        res = client.post(
            f"{ROOT}/privileged-ops",
            json={
                "ticket_no": f"PRIV-{suffix}",
                "target_system": "finance.db",
                "operation_summary": "修正科目余额",
                "requester_id": requester.id,
                "before_snapshot": "bal=100",
            },
            headers=igc_headers,
        )
        assert res.status_code == 200, res.text
        op_id = res.json()["id"]

        res = client.post(
            f"{ROOT}/privileged-ops/{op_id}/execute",
            params={"after_snapshot": "bal=120"},
            headers=igc_headers,
        )
        assert res.status_code == 422, res.text
        assert "未经审批" in res.json()["detail"]

        res = client.post(
            f"{ROOT}/privileged-ops/{op_id}/approve",
            json={"approver_id": approver.id},
            headers=igc_headers,
        )
        assert res.status_code == 200, res.text

        res = client.post(
            f"{ROOT}/privileged-ops/{op_id}/execute",
            params={"after_snapshot": "bal=120"},
            headers=igc_headers,
        )
        assert res.status_code == 200, res.text
        assert res.json()["status"] == "EXECUTED"

        res = client.post(
            f"{ROOT}/privileged-ops/{op_id}/review",
            json={"reviewer_id": reviewer.id},
            headers=igc_headers,
        )
        assert res.status_code == 200, res.text
        assert res.json()["reviewer_id"] == reviewer.id
