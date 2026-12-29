# -*- coding: utf-8 -*-
"""车间移动端辅助接口测试：扫码、催料、异常照片"""
from __future__ import annotations

import io
import uuid
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.models.material import Material
from app.models.mobile_workshop import MobileExceptionPhoto, MobileWorkshopExpediteRequest
from app.models.production.production_exception import ProductionException
from app.models.production.work_order import WorkOrder
from app.models.production.workshop import Workshop, Workstation
from app.models.project import Customer, Project
from app.models.shortage import ShortageReport
from app.models.user import User

pytestmark = [pytest.mark.api]

PREFIX = f"{settings.API_V1_PREFIX}/mobile-workshop"


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _admin(db) -> User:
    return db.query(User).filter(User.username == "admin").first()


def _suffix() -> str:
    return uuid.uuid4().hex[:8]


def _create_project(db, suffix: str) -> Project:
    admin = _admin(db)
    customer = Customer(
        customer_code=f"CUST-MW-{suffix}",
        customer_name=f"移动端客户-{suffix}",
        contact_person="李四",
        contact_phone="13800000001",
        status="ACTIVE",
        created_by=admin.id if admin else None,
    )
    db.add(customer)
    db.flush()
    project = Project(
        project_code=f"PRJ-MW-{suffix}",
        project_name=f"移动端项目-{suffix}",
        customer_id=customer.id,
        customer_name=customer.customer_name,
        stage="S4",
        status="ST01",
        health="H1",
        created_by=admin.id if admin else None,
        tenant_id=admin.tenant_id if admin else None,
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


def _create_workshop_station(db, suffix: str, tenant_id=None):
    workshop = Workshop(
        workshop_code=f"WS-MW-{suffix}",
        workshop_name=f"移动车间-{suffix}",
        workshop_type="ASSEMBLY",
        tenant_id=tenant_id,
        is_active=True,
    )
    db.add(workshop)
    db.flush()
    station = Workstation(
        workstation_code=f"ST-MW-{suffix}",
        workstation_name=f"工位-{suffix}",
        workshop_id=workshop.id,
        status="IDLE",
        tenant_id=tenant_id,
        is_active=True,
    )
    db.add(station)
    db.commit()
    db.refresh(station)
    return workshop, station


def _create_work_order(db, project: Project, workshop_id: int, station_id: int, suffix: str):
    admin = _admin(db)
    order = WorkOrder(
        work_order_no=f"WO-MW-{suffix}",
        task_name=f"装配任务-{suffix}",
        task_type="ASSEMBLY",
        project_id=project.id,
        workshop_id=workshop_id,
        workstation_id=station_id,
        plan_qty=10,
        status="ASSIGNED",
        priority="NORMAL",
        progress=0,
        tenant_id=getattr(project, "tenant_id", None),
        created_by=admin.id if admin else None,
    )
    db.add(order)
    db.commit()
    db.refresh(order)
    return order


def _create_material(db, suffix: str, tenant_id=None) -> Material:
    material = Material(
        material_code=f"MAT-MW-{suffix}",
        material_name=f"测试物料-{suffix}",
        unit="件",
        is_active=True,
        tenant_id=tenant_id,
    )
    db.add(material)
    db.commit()
    db.refresh(material)
    return material


def _create_exception(db, project: Project, work_order: WorkOrder, suffix: str) -> ProductionException:
    admin = _admin(db)
    exc = ProductionException(
        exception_no=f"EX-MW-{suffix}",
        exception_type="QUALITY",
        exception_level="MINOR",
        title=f"异常-{suffix}",
        description="现场异常",
        work_order_id=work_order.id,
        project_id=project.id,
        reporter_id=admin.id,
        tenant_id=getattr(project, "tenant_id", None),
    )
    db.add(exc)
    db.commit()
    db.refresh(exc)
    return exc


class TestMobileWorkshopQR:
    def test_resolve_prefixed_and_generate(
        self, client: TestClient, admin_token: str, db
    ):
        headers = _auth_headers(admin_token)
        suffix = _suffix()
        project = _create_project(db, suffix)
        workshop, station = _create_workshop_station(
            db, suffix, tenant_id=project.tenant_id
        )
        order = _create_work_order(db, project, workshop.id, station.id, suffix)
        material = _create_material(db, suffix, tenant_id=project.tenant_id)

        # Generate QR contents
        wo_qr = client.get(f"{PREFIX}/qr/work-order/{order.id}", headers=headers)
        assert wo_qr.status_code == 200, wo_qr.text
        assert wo_qr.json()["qr_content"] == f"WO:{order.work_order_no}"

        ws_qr = client.get(f"{PREFIX}/qr/workstation/{station.id}", headers=headers)
        assert ws_qr.status_code == 200, ws_qr.text
        assert ws_qr.json()["qr_content"] == f"WS:{station.workstation_code}"

        # Prefixed
        for raw, scan_type in [
            (f"WO:{order.work_order_no}", "WO"),
            (f"WS:{station.workstation_code}", "WS"),
            (f"MAT:{material.material_code}", "MAT"),
            (order.work_order_no, "WO"),
            (
                '{"type":"WO","work_order_no":"%s"}' % order.work_order_no,
                "WO",
            ),
        ]:
            resp = client.post(
                f"{PREFIX}/scan/resolve",
                json={"raw": raw},
                headers=headers,
            )
            assert resp.status_code == 200, f"{raw} -> {resp.text}"
            body = resp.json()
            assert body["scan_type"] == scan_type
            assert body["entity_id"] is not None

    def test_tenant_isolation_blocks_cross_tenant_work_order(
        self, client: TestClient, admin_token: str, db
    ):
        headers = _auth_headers(admin_token)
        suffix = _suffix()
        project = _create_project(db, suffix)
        workshop, station = _create_workshop_station(db, suffix, tenant_id=999999)
        order = _create_work_order(db, project, workshop.id, station.id, suffix)
        # Force foreign tenant on order
        order.tenant_id = 999999
        db.commit()

        admin = _admin(db)
        # Only assert isolation when admin has a real tenant and is not superuser
        if admin and admin.is_superuser:
            pytest.skip("admin is superuser — tenant filter intentionally bypassed")

        resp = client.post(
            f"{PREFIX}/scan/resolve",
            json={"raw": f"WO:{order.work_order_no}"},
            headers=headers,
        )
        assert resp.status_code in (403, 404)


class TestMobileWorkshopExpedite:
    def test_shortage_expedite_creates_report_and_request(
        self, client: TestClient, admin_token: str, db
    ):
        headers = _auth_headers(admin_token)
        suffix = _suffix()
        project = _create_project(db, suffix)
        workshop, station = _create_workshop_station(
            db, suffix, tenant_id=project.tenant_id
        )
        order = _create_work_order(db, project, workshop.id, station.id, suffix)
        material = _create_material(db, suffix, tenant_id=project.tenant_id)

        resp = client.post(
            f"{PREFIX}/shortage/expedite",
            json={
                "project_id": project.id,
                "work_order_id": order.id,
                "material_id": material.id,
                "shortage_qty": 5,
                "required_qty": 8,
                "urgent_level": "URGENT",
                "expected_arrival_date": (date.today() + timedelta(days=3)).isoformat(),
                "report_location": "装配线",
                "remark": "现场缺料催采",
            },
            headers=headers,
        )
        assert resp.status_code == 201, resp.text
        body = resp.json()
        assert body["shortage_report_id"]
        assert body["expedite_request_id"]
        assert body["material_code"] == material.material_code
        assert float(body["shortage_qty"]) == 5.0

        report = (
            db.query(ShortageReport)
            .filter(ShortageReport.id == body["shortage_report_id"])
            .first()
        )
        assert report is not None
        assert report.work_order_id == order.id

        req = (
            db.query(MobileWorkshopExpediteRequest)
            .filter(MobileWorkshopExpediteRequest.id == body["expedite_request_id"])
            .first()
        )
        assert req is not None
        assert req.project_id == project.id

        my_list = client.get(f"{PREFIX}/shortage/expedite/my", headers=headers)
        assert my_list.status_code == 200
        items = my_list.json()
        assert any(i["id"] == body["expedite_request_id"] for i in items)


class TestMobileWorkshopPhotos:
    def _png_bytes(self) -> bytes:
        # Minimal valid 1x1 PNG
        return (
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01"
            b"\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde\x00\x00"
            b"\x00\x0cIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18"
            b"\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
        )

    def test_upload_list_download_and_rejects(
        self, client: TestClient, admin_token: str, db
    ):
        headers = _auth_headers(admin_token)
        suffix = _suffix()
        project = _create_project(db, suffix)
        workshop, station = _create_workshop_station(
            db, suffix, tenant_id=project.tenant_id
        )
        order = _create_work_order(db, project, workshop.id, station.id, suffix)
        exc = _create_exception(db, project, order, suffix)

        # Valid PNG upload
        files = [
            ("files", ("scene.png", io.BytesIO(self._png_bytes()), "image/png")),
            ("files", ("scene2.jpg", io.BytesIO(self._png_bytes()), "image/jpeg")),
        ]
        upload = client.post(
            f"{PREFIX}/exceptions/{exc.id}/photos",
            files=files,
            headers=headers,
        )
        assert upload.status_code == 201, upload.text
        uploaded = upload.json()
        assert len(uploaded) == 2
        photo_id = uploaded[0]["id"]

        listed = client.get(
            f"{PREFIX}/exceptions/{exc.id}/photos", headers=headers
        )
        assert listed.status_code == 200
        assert listed.json()["total"] == 2

        download = client.get(
            f"{PREFIX}/photos/{photo_id}/download", headers=headers
        )
        assert download.status_code == 200
        assert download.content[:8] == b"\x89PNG\r\n\x1a\n"

        # Illegal extension rejected
        bad_ext = client.post(
            f"{PREFIX}/exceptions/{exc.id}/photos",
            files=[("files", ("evil.exe", io.BytesIO(b"MZ"), "application/octet-stream"))],
            headers=headers,
        )
        assert bad_ext.status_code == 400

        # Oversized rejected
        too_big = b"x" * (6 * 1024 * 1024)
        over = client.post(
            f"{PREFIX}/exceptions/{exc.id}/photos",
            files=[("files", ("big.png", io.BytesIO(too_big), "image/png"))],
            headers=headers,
        )
        assert over.status_code == 400

        # Path traversal filename rejected
        traverse = client.post(
            f"{PREFIX}/photos/preupload",
            files={
                "file": (
                    "../../etc/passwd.png",
                    io.BytesIO(self._png_bytes()),
                    "image/png",
                )
            },
            headers=headers,
        )
        assert traverse.status_code == 400

        # Ensure photo rows exist
        count = (
            db.query(MobileExceptionPhoto)
            .filter(MobileExceptionPhoto.exception_id == exc.id)
            .count()
        )
        assert count == 2
