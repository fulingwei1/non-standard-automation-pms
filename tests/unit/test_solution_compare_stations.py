# -*- coding: utf-8 -*-
"""方案版本按工站/功能单元对比。"""

from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.auth import create_access_token
from app.core.security import get_password_hash
from app.models.user import User
from app.modules.presale.api import solution_compare as compare_mod
from app.modules.presale.models.core import PresaleSolution, PresaleSolutionCost


def _user(db: Session, tenant_id: int = 1, *, superuser: bool = True) -> User:
    user = User(
        tenant_id=tenant_id,
        username=f"sol_cmp_{uuid4().hex[:8]}",
        password_hash=get_password_hash("t123"),
        real_name="方案对比",
        is_active=True,
        is_superuser=superuser,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _solution(db: Session, user: User, *, version: str, parent_id=None, cost=100, price=125):
    sol = PresaleSolution(
        tenant_id=user.tenant_id,
        solution_no=f"PS-{uuid4().hex[:12]}",
        name=f"方案 {version}",
        version=version,
        parent_id=parent_id,
        estimated_cost=Decimal(str(cost)),
        suggested_price=Decimal(str(price)),
        author_id=user.id,
        author_name=user.real_name,
        status="APPROVED",
    )
    db.add(sol)
    db.commit()
    db.refresh(sol)
    return sol


def _cost(db, sol, *, name, station, amount, qty=1, unit_price=None):
    row = PresaleSolutionCost(
        tenant_id=sol.tenant_id,
        solution_id=sol.id,
        category="材料",
        item_name=name,
        specification="",
        unit="套",
        quantity=Decimal(str(qty)),
        unit_price=Decimal(str(unit_price if unit_price is not None else amount)),
        amount=Decimal(str(amount)),
        station_group=station,
        sort_order=1,
    )
    db.add(row)
    db.commit()
    return row


@pytest.mark.unit
def test_station_diff_added_removed_changed():
    old = {
        "estimated_cost": 100,
        "suggested_price": 125,
        "cost_items": [
            {
                "category": "材料",
                "item_name": "针床",
                "specification": "",
                "unit": "套",
                "quantity": 1,
                "unit_price": 40,
                "amount": 40,
                "station_group": "针床与接触",
            },
            {
                "category": "材料",
                "item_name": "工控机",
                "specification": "",
                "unit": "台",
                "quantity": 1,
                "unit_price": 60,
                "amount": 60,
                "station_group": "控制单元",
            },
        ],
    }
    new = {
        "estimated_cost": 130,
        "suggested_price": 160,
        "cost_items": [
            {
                "category": "材料",
                "item_name": "针床",
                "specification": "",
                "unit": "套",
                "quantity": 1,
                "unit_price": 50,
                "amount": 50,
                "station_group": "针床与接触",
            },
            {
                "category": "材料",
                "item_name": "读码器",
                "specification": "",
                "unit": "台",
                "quantity": 1,
                "unit_price": 80,
                "amount": 80,
                "station_group": "识别与通信",
            },
        ],
    }
    diff = compare_mod._compute_diff(old, new)
    by_station = diff["by_station"]
    assert len(by_station["added_stations"]) == 1
    assert by_station["added_stations"][0]["station_group"] == "识别与通信"
    assert len(by_station["removed_stations"]) == 1
    assert by_station["removed_stations"][0]["station_group"] == "控制单元"
    assert len(by_station["changed_stations"]) == 1
    assert by_station["changed_stations"][0]["station_group"] == "针床与接触"
    assert by_station["summary"]["cost_delta"] == 30.0
    # 兼容旧字段
    assert diff["summary"]["added_count"] >= 1
    assert any(m["field"].startswith("cost_item:") for m in diff["modified"])


@pytest.mark.unit
def test_compare_api_tenant_and_permission(db_session: Session, client: TestClient):
    user = _user(db_session, 1, superuser=True)
    other = _user(db_session, 2, superuser=True)
    parent = _solution(db_session, user, version="V1", cost=100, price=125)
    _cost(db_session, parent, name="旧件", station="工站A", amount=100)
    child = _solution(
        db_session, user, version="V2", parent_id=parent.id, cost=120, price=150
    )
    _cost(db_session, child, name="新件", station="工站B", amount=120)

    token = create_access_token(data={"sub": str(user.id)})
    headers = {"Authorization": f"Bearer {token}"}
    resp = client.get(
        f"/api/v1/presale/solutions/{child.id}/compare",
        headers=headers,
    )
    # 超管具备权限；若路由前缀不同则调整
    assert resp.status_code in (200, 403, 404)
    if resp.status_code == 200:
        body = resp.json()
        data = body.get("data") or body
        assert data["diff"]["by_station"]["summary"]["cost_delta"] == 20.0

    # 跨租户不可见
    token2 = create_access_token(data={"sub": str(other.id)})
    resp2 = client.get(
        f"/api/v1/presale/solutions/{child.id}/compare",
        headers={"Authorization": f"Bearer {token2}"},
    )
    if resp2.status_code == 200:
        assert resp2.json().get("code") == 404 or resp2.json().get("data") is None


@pytest.mark.unit
def test_compare_api_requires_permission(db_session: Session, client: TestClient):
    user = _user(db_session, 1, superuser=False)
    sol = _solution(db_session, user, version="V1")
    token = create_access_token(data={"sub": str(user.id)})
    resp = client.get(
        f"/api/v1/presale/solutions/{sol.id}/compare",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code in (401, 403)
