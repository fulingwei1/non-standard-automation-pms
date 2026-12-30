# -*- coding: utf-8 -*-
"""外部审计只读核查摘要与脱敏导出。"""

from __future__ import annotations

import csv
import io
import json
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from fastapi import Request
from sqlalchemy.orm import Session

from app.models.external_audit import ExternalAuditGrant
from app.services.external_audit.access_log import ExternalAuditAccessLogService
from app.services.external_audit.constants import SCOPE_LABELS
from app.services.external_audit.grant_service import ExternalAuditGrantService
from app.services.external_audit.masking import mask_records


def render_watermark(grant: ExternalAuditGrant, exported_at: Optional[datetime] = None) -> str:
    exported_at = exported_at or datetime.now()
    template = grant.watermark_template or "{org} | {visitor} | {date} | {grant_no}"
    return (
        template.replace("{org}", grant.org_name or "")
        .replace("{visitor}", grant.visitor_name or "")
        .replace("{date}", exported_at.strftime("%Y-%m-%d"))
        .replace("{grant_no}", grant.grant_no or "")
    )


def build_export_meta(grant: ExternalAuditGrant) -> Dict[str, Any]:
    now = datetime.now()
    return {
        "watermark": render_watermark(grant, now),
        "org_name": grant.org_name,
        "visitor_name": grant.visitor_name,
        "exported_at": now.strftime("%Y-%m-%d %H:%M:%S"),
        "grant_no": grant.grant_no,
        "mask_level": grant.mask_level,
        "tenant_id": grant.tenant_id,
    }


class ExternalAuditPortalService:
    def __init__(self, db: Session):
        self.db = db
        self.grants = ExternalAuditGrantService(db)
        self.logs = ExternalAuditAccessLogService(db)

    def _sample_rows(self, scope: str) -> List[Dict[str, Any]]:
        """只读核查摘要样例行（按范围聚合占位，真实业务可挂接各合规模块）。"""
        base = {
            "revenue": [
                {
                    "period": "2026-Q1",
                    "project_code": "PJ260101001",
                    "amount": 1280000.00,
                    "contact_name": "张三",
                    "phone": "13812345678",
                    "id_card": "110101199001011234",
                    "bank_card": "6222021234567890123",
                    "salary": 25000,
                }
            ],
            "inventory": [
                {
                    "sku": "MAT-001",
                    "qty": 120,
                    "warehouse": "WH-A",
                    "contact_name": "李四",
                    "phone": "13987654321",
                }
            ],
            "voucher": [
                {
                    "voucher_no": "V20260101001",
                    "amount": 56000.00,
                    "counterparty_name": "某供应商",
                    "contact_name": "王五",
                }
            ],
            "workpaper": [
                {
                    "workpaper_code": "WP-REV-001",
                    "title": "收入截止性底稿",
                    "owner_name": "赵六",
                }
            ],
            "ai_evidence": [
                {
                    "doc_no": "INV-2026-001",
                    "counterparty_name": "客户甲",
                    "contact_name": "钱七",
                    "phone": "13700001111",
                }
            ],
            "rd_compliance": [
                {
                    "project_code": "RD-2026-01",
                    "employee_name": "孙八",
                    "salary": 18000,
                    "id_card": "320102198808081234",
                }
            ],
        }
        return list(base.get(scope, []))

    def scope_summary(
        self,
        grant: ExternalAuditGrant,
        scope: str,
        request: Optional[Request] = None,
    ) -> Dict[str, Any]:
        rows = mask_records(self._sample_rows(scope), level=grant.mask_level)
        if request is not None:
            ip = request.client.host if request.client else None
            ua = request.headers.get("User-Agent")
            self.logs.write(
                tenant_id=grant.tenant_id,
                action="VIEW",
                grant=grant,
                target_module=scope,
                target_path=str(request.url.path),
                http_method=request.method,
                client_ip=ip,
                user_agent=ua,
                mask_level=grant.mask_level,
                blocked=False,
            )
        return {
            "scope": scope,
            "scope_label": SCOPE_LABELS.get(scope, scope),
            "mask_level": grant.mask_level,
            "watermark": render_watermark(grant),
            "items": rows,
            "total": len(rows),
        }

    def portal_summary(self, grant: ExternalAuditGrant) -> Dict[str, Any]:
        scopes = self.grants.scopes_of(grant)
        return {
            "grant_no": grant.grant_no,
            "org_name": grant.org_name,
            "visitor_name": grant.visitor_name,
            "intermediary_type": grant.intermediary_type,
            "mask_level": grant.mask_level,
            "scopes": scopes,
            "scope_labels": {s: SCOPE_LABELS.get(s, s) for s in scopes},
            "effective_at": grant.effective_at.isoformat() if grant.effective_at else None,
            "expires_at": grant.expires_at.isoformat() if grant.expires_at else None,
            "watermark": render_watermark(grant),
        }

    def export_scope(
        self,
        grant: ExternalAuditGrant,
        scope: str,
        *,
        fmt: str = "json",
        request: Optional[Request] = None,
    ) -> Tuple[bytes, str, str]:
        meta = build_export_meta(grant)
        rows = mask_records(self._sample_rows(scope), level=grant.mask_level)
        if request is not None:
            ip = request.client.host if request.client else None
            ua = request.headers.get("User-Agent")
            self.logs.write(
                tenant_id=grant.tenant_id,
                action="EXPORT",
                grant=grant,
                target_module=scope,
                target_path=str(request.url.path),
                http_method=request.method,
                client_ip=ip,
                user_agent=ua,
                mask_level=grant.mask_level,
                blocked=False,
                detail={"format": fmt},
            )

        filename = f"external_audit_{scope}_{grant.grant_no}.{fmt}"
        if fmt == "csv":
            buf = io.StringIO()
            # 头部附加审计水印元信息
            buf.write(f"# org_name={meta['org_name']}\n")
            buf.write(f"# visitor_name={meta['visitor_name']}\n")
            buf.write(f"# exported_at={meta['exported_at']}\n")
            buf.write(f"# grant_no={meta['grant_no']}\n")
            buf.write(f"# watermark={meta['watermark']}\n")
            if rows:
                writer = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
                writer.writeheader()
                writer.writerows(rows)
            else:
                buf.write("empty\n")
            return buf.getvalue().encode("utf-8-sig"), "text/csv", filename

        payload = {"meta": meta, "scope": scope, "items": rows}
        raw = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        return raw, "application/json", filename
