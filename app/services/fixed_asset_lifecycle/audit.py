# -*- coding: utf-8 -*-
"""资产盘点与折旧政策一致性审计看板 + 导出。"""

from __future__ import annotations

import csv
import json
from datetime import date, datetime, timezone
from io import StringIO
from typing import Any, Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.fixed_asset_lifecycle import (
    FixedAsset,
    FixedAssetDisposal,
    FixedAssetPolicy,
    PrototypeAssetConversion,
)
from app.schemas.fixed_asset_lifecycle import (
    AuditFinding,
    AuditScanResponse,
    DashboardSummaryResponse,
)

IDLE_IMPAIRMENT_DAYS = 180


def scan_audit(
    db: Session,
    tenant_id: Optional[int],
    as_of: date | None = None,
) -> AuditScanResponse:
    base = as_of or date.today()
    assets_q = db.query(FixedAsset).filter(FixedAsset.is_active.is_(True))
    if tenant_id is not None:
        assets_q = assets_q.filter(FixedAsset.tenant_id == tenant_id)
    assets = assets_q.all()

    missing_acceptance: List[AuditFinding] = []
    long_idle: List[AuditFinding] = []
    disposed_clues: List[AuditFinding] = []

    for asset in assets:
        if not (asset.acceptance_attachment_url or "").strip():
            missing_acceptance.append(
                AuditFinding(
                    finding_type="MISSING_ACCEPTANCE",
                    severity="HIGH",
                    asset_code=asset.asset_code,
                    company_entity=asset.company_entity,
                    message="缺失验收附件（ZG-085）",
                    ref_id=asset.id,
                )
            )
        if asset.status == "IDLE" and asset.idle_since:
            if (base - asset.idle_since).days >= IDLE_IMPAIRMENT_DAYS:
                if (
                    asset.impairment_tested_at is None
                    or (base - asset.impairment_tested_at).days >= IDLE_IMPAIRMENT_DAYS
                ):
                    long_idle.append(
                        AuditFinding(
                            finding_type="LONG_IDLE_NO_IMPAIRMENT",
                            severity="MEDIUM",
                            asset_code=asset.asset_code,
                            company_entity=asset.company_entity,
                            message=(
                                f"闲置超过{IDLE_IMPAIRMENT_DAYS}天且未做减值测试"
                            ),
                            ref_id=asset.id,
                        )
                    )
        if asset.status == "DISPOSED" and Decimal_nbv(asset) > 0:
            disposed_clues.append(
                AuditFinding(
                    finding_type="DISPOSED_STILL_ON_BOOKS",
                    severity="HIGH",
                    asset_code=asset.asset_code,
                    company_entity=asset.company_entity,
                    message="已处置但净值仍挂账（ZG-086）",
                    ref_id=asset.id,
                )
            )
        if asset.status != "DISPOSED":
            # 已处置未入账线索：存在已过账处置单但资产状态未更新（防护性扫描）
            pass

    # 跨主体同类资产折旧政策不一致（ZG-087）
    policy_inconsistency = _scan_policy_inconsistency(db, tenant_id, assets)

    # 处置单已审批/过账但资产未 DISPOSED
    disp_q = db.query(FixedAssetDisposal).filter(
        FixedAssetDisposal.status.in_(("APPROVED", "POSTED"))
    )
    if tenant_id is not None:
        disp_q = disp_q.filter(FixedAssetDisposal.tenant_id == tenant_id)
    for disp in disp_q.all():
        asset = next((a for a in assets if a.id == disp.asset_id), None)
        if asset and asset.status != "DISPOSED":
            disposed_clues.append(
                AuditFinding(
                    finding_type="DISPOSED_STILL_ON_BOOKS",
                    severity="HIGH",
                    asset_code=disp.asset_code,
                    company_entity=asset.company_entity,
                    message=f"处置单 {disp.disposal_no} 已审批/过账但资产未销账",
                    ref_id=disp.id,
                )
            )

    findings = (
        missing_acceptance + policy_inconsistency + long_idle + disposed_clues
    )
    return AuditScanResponse(
        scanned_at=datetime.now(timezone.utc),
        total_findings=len(findings),
        missing_acceptance=missing_acceptance,
        policy_inconsistency=policy_inconsistency,
        long_idle_no_impairment=long_idle,
        disposed_still_on_books=disposed_clues,
    )


def Decimal_nbv(asset: FixedAsset):
    from decimal import Decimal

    return Decimal(asset.net_book_value or 0)


def _scan_policy_inconsistency(
    db: Session,
    tenant_id: Optional[int],
    assets: list[FixedAsset],
) -> List[AuditFinding]:
    findings: List[AuditFinding] = []
    # 集团政策 vs 资产实际参数
    policies_q = db.query(FixedAssetPolicy).filter(FixedAssetPolicy.is_active.is_(True))
    if tenant_id is not None:
        policies_q = policies_q.filter(FixedAssetPolicy.tenant_id == tenant_id)
    policy_map = {p.asset_category: p for p in policies_q.all()}

    # 跨主体：同一类别下不同 useful_life / residual_rate
    by_category: Dict[str, list[FixedAsset]] = {}
    for asset in assets:
        if asset.status == "DISPOSED":
            continue
        by_category.setdefault(asset.asset_category, []).append(asset)

    for category, rows in by_category.items():
        signatures = {
            (int(r.useful_life_years), str(r.residual_rate), r.company_entity)
            for r in rows
        }
        life_resid = {(int(r.useful_life_years), str(r.residual_rate)) for r in rows}
        if len(life_resid) > 1:
            entities = sorted({r.company_entity for r in rows})
            findings.append(
                AuditFinding(
                    finding_type="POLICY_INCONSISTENCY",
                    severity="HIGH",
                    asset_code=None,
                    company_entity=",".join(entities),
                    message=(
                        f"类别[{category}]跨主体折旧年限/残值率不一致（ZG-087）: "
                        f"{sorted(life_resid)}"
                    ),
                    ref_id=None,
                )
            )
        policy = policy_map.get(category)
        if policy:
            for r in rows:
                if (
                    int(r.useful_life_years) != int(policy.useful_life_years)
                    or str(r.residual_rate) != str(policy.residual_rate)
                ):
                    if not r.deviation_approved:
                        findings.append(
                            AuditFinding(
                                finding_type="POLICY_INCONSISTENCY",
                                severity="HIGH",
                                asset_code=r.asset_code,
                                company_entity=r.company_entity,
                                message="偏离集团政策且未审批",
                                ref_id=r.id,
                            )
                        )
        _ = signatures  # keep for potential future detail export
    return findings


def get_summary(db: Session, tenant_id: Optional[int]) -> DashboardSummaryResponse:
    def _count(model, *filters):
        q = db.query(func.count(model.id))
        if tenant_id is not None:
            q = q.filter(model.tenant_id == tenant_id)
        for f in filters:
            q = q.filter(f)
        return int(q.scalar() or 0)

    audit = scan_audit(db, tenant_id)
    return DashboardSummaryResponse(
        asset_total=_count(FixedAsset, FixedAsset.is_active.is_(True)),
        in_use=_count(
            FixedAsset, FixedAsset.is_active.is_(True), FixedAsset.status == "IN_USE"
        ),
        idle=_count(
            FixedAsset, FixedAsset.is_active.is_(True), FixedAsset.status == "IDLE"
        ),
        pending_scrap=_count(
            FixedAsset,
            FixedAsset.is_active.is_(True),
            FixedAsset.status == "PENDING_SCRAP",
        ),
        disposed=_count(
            FixedAsset,
            FixedAsset.is_active.is_(True),
            FixedAsset.status == "DISPOSED",
        ),
        policy_deviation_pending=_count(
            FixedAsset,
            FixedAsset.is_active.is_(True),
            FixedAsset.policy_deviation.is_(True),
            FixedAsset.deviation_approved.is_(False),
        ),
        conversion_pending=_count(
            PrototypeAssetConversion,
            PrototypeAssetConversion.status == "PENDING",
        ),
        disposal_pending=_count(
            FixedAssetDisposal,
            FixedAssetDisposal.status == "PENDING",
        ),
        audit_finding_count=audit.total_findings,
    )


def export_audit(
    db: Session,
    tenant_id: Optional[int],
    fmt: str = "json",
) -> tuple[str, str, str]:
    """返回 (content, media_type, filename)。"""
    scan = scan_audit(db, tenant_id)
    rows: List[Dict[str, Any]] = []
    for group_name in (
        "missing_acceptance",
        "policy_inconsistency",
        "long_idle_no_impairment",
        "disposed_still_on_books",
    ):
        for item in getattr(scan, group_name):
            rows.append(
                {
                    "group": group_name,
                    "finding_type": item.finding_type,
                    "severity": item.severity,
                    "asset_code": item.asset_code or "",
                    "company_entity": item.company_entity or "",
                    "message": item.message,
                    "ref_id": item.ref_id or "",
                }
            )

    scanned = scan.scanned_at.strftime("%Y%m%d%H%M%S")
    if fmt == "csv":
        buf = StringIO()
        writer = csv.DictWriter(
            buf,
            fieldnames=[
                "group",
                "finding_type",
                "severity",
                "asset_code",
                "company_entity",
                "message",
                "ref_id",
            ],
        )
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
        return (
            buf.getvalue(),
            "text/csv; charset=utf-8",
            f"fal_audit_workpaper_{scanned}.csv",
        )

    payload = {
        "scanned_at": scan.scanned_at.isoformat(),
        "total_findings": scan.total_findings,
        "findings": rows,
    }
    return (
        json.dumps(payload, ensure_ascii=False, indent=2),
        "application/json; charset=utf-8",
        f"fal_audit_workpaper_{scanned}.json",
    )
