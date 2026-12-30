# -*- coding: utf-8 -*-
"""关联方管控 API 接口测试（含多租户隔离与红线阻断）"""

import uuid
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.core.auth import create_access_token
from app.core.security import get_password_hash
from app.main import app
from app.models.tenant import Tenant
from app.models.user import User


@pytest.fixture
def api_client(db_engine, db_session, monkeypatch):
    TestingSessionLocal = sessionmaker(
        autocommit=False, autoflush=False, bind=db_engine
    )

    suffix = uuid.uuid4().hex[:8]
    tenant = Tenant(
        tenant_code=f"RPC-API-{suffix}",
        tenant_name="API租户",
        status="ACTIVE",
    )
    db_session.add(tenant)
    db_session.commit()
    db_session.refresh(tenant)

    # 关联方 API 要求当前用户带 tenant_id；租户管理员可通过权限校验。
    # 超级管理员必须 tenant_id 为空，不能同时作为本模块调用方。
    user = User(
        tenant_id=tenant.id,
        username=f"rpc_admin_{suffix}",
        password_hash=get_password_hash("test123456"),
        real_name="关联方管理员",
        is_active=True,
        is_superuser=False,
        is_tenant_admin=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    token = create_access_token({"sub": str(user.id)})
    auth_headers = {"Authorization": f"Bearer {token}"}

    def _override_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    from app.api import deps
    from app.dependencies import get_db as app_get_db
    from app.models import base as base_module
    from app.models.base import get_db as base_get_db

    # 认证中间件走真实 JWT 校验，仅把会话指到测试库。
    monkeypatch.setattr(base_module, "get_session", lambda: TestingSessionLocal())

    app.dependency_overrides[app_get_db] = _override_db
    app.dependency_overrides[base_get_db] = _override_db
    app.dependency_overrides[deps.get_db] = _override_db

    if getattr(app.state, "limiter", None) is not None:
        app.state.limiter.enabled = False

    with TestClient(app) as client:
        client.headers.update(auth_headers)
        yield client, tenant, user

    app.dependency_overrides.clear()


PREFIX = "/api/v1/related-party-control"


class TestRelatedPartyControlAPI:
    def test_health(self, api_client):
        client, _, _ = api_client
        r = client.get(f"{PREFIX}/health")
        assert r.status_code == 200
        assert r.text == "ok"

    def test_party_crud_and_export(self, api_client):
        client, tenant, _ = api_client
        payload = {
            "party_name": "博纳香港",
            "unified_social_credit_code": "HK-BN-001",
            "relation_type": "母子公司",
            "recognition_date": "2025-01-15",
            "penetration_note": "境外控股平台",
            "is_controlling_shareholder": False,
        }
        r = client.post(f"{PREFIX}/parties", json=payload)
        assert r.status_code == 201, r.text
        party = r.json()
        assert party["tenant_id"] == tenant.id
        assert party["party_name"] == "博纳香港"

        r = client.get(f"{PREFIX}/parties")
        assert r.status_code == 200
        assert r.json()["total"] >= 1

        r = client.post(
            f"{PREFIX}/reviews",
            json={
                "related_party_id": party["id"],
                "review_year": 2025,
                "review_period": "ANNUAL",
                "review_date": "2025-12-01",
                "review_result": "CONFIRMED",
                "findings": "清单完整",
            },
        )
        assert r.status_code == 201, r.text

        r = client.get(f"{PREFIX}/exports/related-parties", params={"fmt": "json"})
        assert r.status_code == 200
        assert "博纳香港" in r.text

    def test_transaction_fairness_gate_api(self, api_client):
        client, _, _ = api_client
        party = client.post(
            f"{PREFIX}/parties",
            json={
                "party_name": "费思泰克",
                "unified_social_credit_code": "FS-001",
                "relation_type": "控制或参股企业",
                "recognition_date": "2025-02-01",
            },
        ).json()

        r = client.post(
            f"{PREFIX}/transactions",
            json={
                "related_party_id": party["id"],
                "transaction_type": "关联采购",
                "contract_no": "PO-RPC-1",
                "amount_tax_incl": 226000,
                "amount_tax_excl": 200000,
                "pricing_basis": "市场公开价",
                "comparable_avg_price": 150000,
                "transaction_date": "2025-06-01",
            },
        )
        assert r.status_code == 201, r.text
        txn = r.json()
        assert txn["requires_graded_approval"] is True
        assert txn["status"] == "PENDING_APPROVAL"

        r = client.post(f"{PREFIX}/transactions/{txn['id']}/settle")
        assert r.status_code == 400

        r = client.post(
            f"{PREFIX}/transactions/{txn['id']}/approve",
            json={
                "approval_passed": True,
                "recused_approvers": [{"user_id": 3, "reason": "关联回避"}],
            },
        )
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "APPROVED"

        r = client.post(f"{PREFIX}/transactions/{txn['id']}/settle")
        assert r.status_code == 200
        assert r.json()["status"] == "SETTLED"

        r = client.get(f"{PREFIX}/exports/fairness", params={"fmt": "csv"})
        assert r.status_code == 200
        assert "price_variance_pct" in r.text

    def test_fund_occupation_blocked_api(self, api_client):
        client, _, _ = api_client
        party = client.post(
            f"{PREFIX}/parties",
            json={
                "party_name": "实控人乙",
                "unified_social_credit_code": "CTRL-002",
                "relation_type": "实控人",
                "recognition_date": "2025-01-01",
                "is_controlling_shareholder": True,
            },
        ).json()

        r = client.post(
            f"{PREFIX}/fund-ledgers",
            json={
                "from_entity": "母公司",
                "to_entity": "实控人乙",
                "business_nature": "资金拆借",
                "amount": 888000,
                "start_date": "2025-03-01",
                "related_party_id": party["id"],
            },
        )
        assert r.status_code == 400
        assert "红线" in r.json()["detail"]

        alerts = client.get(f"{PREFIX}/fund-alerts").json()
        assert alerts["total"] >= 1

    def test_operating_fund_ledger_and_export(self, api_client):
        client, _, _ = api_client
        r = client.post(
            f"{PREFIX}/fund-ledgers",
            json={
                "from_entity": "金凯博电子",
                "to_entity": "金凯博自动化",
                "business_nature": "内部销售",
                "amount": 50000,
                "start_date": str(date.today()),
            },
        )
        assert r.status_code == 201, r.text
        ledger = r.json()
        assert ledger["status"] == "OPEN"

        r = client.post(
            f"{PREFIX}/fund-ledgers/{ledger['id']}/settle",
            json={"settle_amount": 20000, "note": "部分清偿"},
        )
        assert r.status_code == 200
        assert float(r.json()["balance"]) == 30000

        r = client.get(f"{PREFIX}/exports/fund-ledgers", params={"fmt": "json"})
        assert r.status_code == 200
        assert "金凯博电子" in r.text

    def test_config_get_update(self, api_client):
        client, _, _ = api_client
        r = client.get(f"{PREFIX}/config")
        assert r.status_code == 200
        assert float(r.json()["price_variance_threshold_pct"]) == 10

        r = client.put(
            f"{PREFIX}/config",
            json={"price_variance_threshold_pct": 8, "material_amount_threshold": 500000},
        )
        assert r.status_code == 200
        assert float(r.json()["price_variance_threshold_pct"]) == 8
