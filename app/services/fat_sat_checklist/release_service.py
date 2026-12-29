# -*- coding: utf-8 -*-
"""FAT/SAT 双签放行服务。"""

import hashlib
import json
from datetime import datetime
from typing import Optional

from sqlalchemy.orm import Session

from app.models.fat_sat_checklist import FatSatChecklistRun, FatSatDefect, FatSatRelease
from app.schemas.fat_sat_checklist import CustomerSignRequest, InternalSignRequest
from app.services.fat_sat_checklist.run_service import FatSatRunService
from app.utils.number_generator import generate_sequential_no


class FatSatReleaseService:
    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id

    def get_release(self, release_id: int) -> FatSatRelease:
        release = (
            self.db.query(FatSatRelease)
            .filter(
                FatSatRelease.id == release_id,
                FatSatRelease.tenant_id == self.tenant_id,
            )
            .first()
        )
        if not release:
            raise ValueError("放行单不存在")
        return release

    def get_by_run(self, run_id: int) -> Optional[FatSatRelease]:
        return (
            self.db.query(FatSatRelease)
            .filter(
                FatSatRelease.run_id == run_id,
                FatSatRelease.tenant_id == self.tenant_id,
            )
            .first()
        )

    def sign_internal(
        self, run_id: int, data: InternalSignRequest, signer_id: int
    ) -> FatSatRelease:
        run = FatSatRunService(self.db, self.tenant_id).get_run(run_id)
        self._assert_ready_for_sign(run)
        release = self._ensure_release(run)
        if release.status == "RELEASED":
            raise ValueError("放行单已完成，双签不可逆")
        if release.internal_signed_at:
            raise ValueError("内部签字已完成，不可重复签字")

        now = datetime.now()
        digest = self._digest(
            f"internal|{run.run_no}|{signer_id}|{data.signature_note}|{now.isoformat()}"
        )
        release.internal_signer_id = signer_id
        release.internal_signed_at = now
        release.internal_signature_digest = digest
        release.status = "INTERNAL_SIGNED"
        self.db.commit()
        self.db.refresh(release)
        return release

    def sign_customer(
        self, run_id: int, data: CustomerSignRequest, actor_id: int
    ) -> FatSatRelease:
        run = FatSatRunService(self.db, self.tenant_id).get_run(run_id)
        self._assert_ready_for_sign(run)
        release = self._ensure_release(run)
        if release.status == "RELEASED":
            raise ValueError("放行单已完成，双签不可逆")
        if not release.internal_signed_at:
            raise ValueError("请先完成内部质检/工程负责人签字")
        if release.customer_signed_at:
            raise ValueError("客户签字已完成，不可重复签字")

        now = datetime.now()
        digest = self._digest(
            f"customer|{run.run_no}|{data.customer_signer_name}|"
            f"{data.signature_note}|{actor_id}|{now.isoformat()}"
        )
        release.customer_signer_name = data.customer_signer_name
        release.customer_signed_at = now
        release.customer_signature_digest = digest
        release.status = "RELEASED"
        release.released_at = now

        snapshot = FatSatRunService(self.db, self.tenant_id).export_checklist(run.id)
        release.export_snapshot = json.dumps(snapshot, ensure_ascii=False)

        run.status = "RELEASED"
        run.completed_at = now
        self.db.commit()
        self.db.refresh(release)
        return release

    def _ensure_release(self, run: FatSatChecklistRun) -> FatSatRelease:
        existing = self.get_by_run(run.id)
        if existing:
            return existing
        release_no = generate_sequential_no(
            self.db,
            FatSatRelease,
            "release_no",
            f"FSR{run.checklist_type}",
            date_format="%y%m%d",
            seq_length=3,
            separator="-",
        )
        release = FatSatRelease(
            tenant_id=self.tenant_id,
            release_no=release_no,
            run_id=run.id,
            checklist_type=run.checklist_type,
            status="PENDING",
        )
        self.db.add(release)
        self.db.flush()
        return release

    def _assert_ready_for_sign(self, run: FatSatChecklistRun) -> None:
        if run.status == "RELEASED":
            raise ValueError("执行单已放行，双签不可逆")
        results = list(run.results or [])
        if not results:
            raise ValueError("执行单无检查项")
        if any(r.result_status == "PENDING" for r in results):
            raise ValueError("仍有未完成的点检项，不可签字放行")
        open_blockers = (
            self.db.query(FatSatDefect)
            .filter(
                FatSatDefect.run_id == run.id,
                FatSatDefect.tenant_id == self.tenant_id,
                FatSatDefect.is_blocker.is_(True),
                FatSatDefect.status.in_(("OPEN", "IN_PROGRESS")),
            )
            .count()
        )
        if open_blockers > 0:
            raise ValueError("存在未关闭的强制阻塞项缺陷，禁止签字放行")

    @staticmethod
    def _digest(raw: str) -> str:
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()
