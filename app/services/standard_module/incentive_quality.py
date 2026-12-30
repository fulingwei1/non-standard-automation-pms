# -*- coding: utf-8 -*-
"""质量扣分辅助：现场故障转 ECN 时复用已记扣分。"""

from __future__ import annotations

from typing import Optional

from sqlalchemy.orm import Session

from app.models.standard_module import ModuleContributionLedger, ModuleIssueLink


def prior_field_deduct(
    db: Session, tenant_id: int, link: ModuleIssueLink
) -> Optional[ModuleContributionLedger]:
    field_links = (
        db.query(ModuleIssueLink)
        .filter(
            ModuleIssueLink.tenant_id == tenant_id,
            ModuleIssueLink.source_type == "FIELD_ISSUE",
            ModuleIssueLink.module_version_id == link.module_version_id,
            ModuleIssueLink.module_id == link.module_id,
            ModuleIssueLink.status == "MERGED_TO_ECN",
        )
        .all()
    )
    for fl in field_links:
        key = f"QUALITY:FIELD_ISSUE:{fl.source_id}:VER:{fl.module_version_id or 0}"
        row = (
            db.query(ModuleContributionLedger)
            .filter(
                ModuleContributionLedger.tenant_id == tenant_id,
                ModuleContributionLedger.dedupe_key == key,
            )
            .first()
        )
        if row:
            return row
    return None
