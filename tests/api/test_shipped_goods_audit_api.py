# -*- coding: utf-8 -*-
"""发出商品审计 API 测试。"""

from datetime import date, timedelta


ROOT = "/api/v1/shipped-goods-audit"


def test_summary_requires_auth(client):
    response = client.get(f"{ROOT}/summary")
    assert response.status_code in (401, 403)


def test_ledger_confirmation_count_export_flow(client, company_auth_headers):
    headers = company_auth_headers
    assert headers is not None

    create_resp = client.post(
        f"{ROOT}/ledgers",
        headers=headers,
        json={
            "equipment_name": "视觉检测线",
            "customer_name": "IPO客户甲",
            "book_amount": "880000.00",
            "ship_date": (date.today() - timedelta(days=200)).isoformat(),
            "site_address": "华东工厂2号库",
            "site_keeper": "李四",
            "is_demo_loan": False,
        },
    )
    assert create_resp.status_code == 200, create_resp.text
    body = create_resp.json()
    assert body["code"] == 200
    ledger_id = body["data"]["id"]
    assert body["data"]["ledger_no"].startswith("SGL")

    advance = client.post(
        f"{ROOT}/ledgers/{ledger_id}/advance",
        headers=headers,
        json={
            "target_status": "SITE_STORED",
            "receive_date": (date.today() - timedelta(days=190)).isoformat(),
            "site_address": "华东工厂2号库",
            "site_keeper": "李四",
            "as_of_date": date.today().isoformat(),
        },
    )
    assert advance.status_code == 200, advance.text
    assert advance.json()["data"]["status"] in ("SITE_STORED", "OVERDUE")

    refresh = client.post(f"{ROOT}/ledgers/refresh-overdue", headers=headers)
    assert refresh.status_code == 200

    summary = client.get(f"{ROOT}/summary", headers=headers)
    assert summary.status_code == 200
    data = summary.json()["data"]
    assert float(data["shipped_goods_total_amount"]) >= 880000
    assert data["overdue_180_count"] >= 1

    campaign = client.post(
        f"{ROOT}/campaigns",
        headers=headers,
        json={
            "title": "2026-12-31 发出商品函证",
            "balance_sheet_date": "2026-12-31",
        },
    )
    assert campaign.status_code == 200, campaign.text
    campaign_id = campaign.json()["data"]["id"]

    generated = client.post(
        f"{ROOT}/campaigns/{campaign_id}/generate-letters",
        headers=headers,
        params={"send_date": "2027-01-08"},
    )
    assert generated.status_code == 200, generated.text
    assert generated.json()["data"]["created_count"] >= 1
    letter_id = generated.json()["data"]["items"][0]["id"]

    reply = client.patch(
        f"{ROOT}/letters/{letter_id}",
        headers=headers,
        json={
            "reply_status": "NO_REPLY",
            "alternative_evidence": "签收单+现场铭牌水印照片",
        },
    )
    assert reply.status_code == 200
    assert reply.json()["data"]["reply_status"] == "NO_REPLY"

    task = client.post(
        f"{ROOT}/count-tasks",
        headers=headers,
        json={
            "title": "WIP抽盘",
            "count_type": "WIP",
            "count_date": date.today().isoformat(),
            "warehouse_name": "装配车间",
            "lines": [
                {
                    "material_name": "在制机架",
                    "book_qty": 5,
                    "counted_qty": 4,
                    "unit_cost": 12000,
                }
            ],
        },
    )
    assert task.status_code == 200, task.text
    task_id = task.json()["data"]["id"]
    assert float(task.json()["data"]["total_diff_amount"]) == -12000.0

    variance = client.post(
        f"{ROOT}/count-tasks/{task_id}/submit-variance",
        headers=headers,
    )
    assert variance.status_code == 200, variance.text
    variance_id = variance.json()["data"]["id"]

    wh = client.post(
        f"{ROOT}/variances/{variance_id}/warehouse-approve",
        headers=headers,
        json={"note": "仓库复核通过"},
    )
    assert wh.status_code == 200
    assert wh.json()["data"]["status"] == "PENDING_FINANCE"

    fin = client.post(
        f"{ROOT}/variances/{variance_id}/finance-approve",
        headers=headers,
        json={"note": "财务审批通过"},
    )
    assert fin.status_code == 200
    assert fin.json()["data"]["status"] == "APPROVED"

    logs = client.get(f"{ROOT}/variances/{variance_id}/logs", headers=headers)
    assert logs.status_code == 200
    assert len(logs.json()["data"]) >= 3

    export_zip = client.get(
        f"{ROOT}/export/ipo-workpaper",
        headers=headers,
        params={"fmt": "zip"},
    )
    assert export_zip.status_code == 200
    assert export_zip.headers["content-type"].startswith("application/zip")
    assert len(export_zip.content) > 20

    export_json = client.get(
        f"{ROOT}/export/ipo-workpaper",
        headers=headers,
        params={"fmt": "json"},
    )
    assert export_json.status_code == 200
    assert b"ledgers" in export_json.content
