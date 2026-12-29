# -*- coding: utf-8 -*-
"""IPO 审计证据包 ZIP 导出。"""

import csv
import io
import json
import zipfile
from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence
from urllib.parse import quote

from fastapi.responses import StreamingResponse

from app.services.ipo_audit_pack.constants import EVIDENCE_NODES


def _csv_bytes(headers: List[str], rows: List[List[Any]]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    for row in rows:
        writer.writerow(["" if v is None else v for v in row])
    # UTF-8 BOM for Excel compatibility
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def _safe_dirname(project_code: Optional[str], project_id: int) -> str:
    code = (project_code or f"P{project_id}").replace("/", "_").replace("\\", "_")
    return f"{code}_{project_id}"


class IpoAuditPackExporter:
    """将体检结果打包为 ZIP（manifest.json + audit_index.csv + 明细 CSV）。"""

    NODE_DIR = {
        "initiation_approval": "01_initiation_approval",
        "contract_signing": "02_contract_signing",
        "bom_procurement": "03_bom_procurement",
        "production_labor": "04_production_labor",
        "delivery_receipt": "05_delivery_receipt",
        "final_acceptance": "06_final_acceptance",
        "invoice_payment": "07_invoice_payment",
        "aftersales_warranty": "08_aftersales_warranty",
    }

    def build_zip_bytes(
        self,
        project_checks: Sequence[Dict[str, Any]],
        *,
        period_start: Optional[str] = None,
        period_end: Optional[str] = None,
    ) -> bytes:
        """构建 ZIP 二进制内容。"""
        buffer = io.BytesIO()
        generated_at = datetime.utcnow().isoformat() + "Z"
        manifest: Dict[str, Any] = {
            "pack_type": "bjse_ipo_audit_evidence",
            "version": "1.0",
            "generated_at": generated_at,
            "period_start": period_start,
            "period_end": period_end,
            "project_count": len(project_checks),
            "projects": [],
            "nodes": [
                {"key": n["key"], "name": n["name"], "weight": n["weight"]}
                for n in EVIDENCE_NODES
            ],
        }
        index_rows: List[List[Any]] = []

        with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for check in project_checks:
                project_id = check["project_id"]
                dirname = _safe_dirname(check.get("project_code"), project_id)
                manifest["projects"].append(
                    {
                        "project_id": project_id,
                        "project_code": check.get("project_code"),
                        "project_name": check.get("project_name"),
                        "readiness_score": check.get("readiness_score"),
                        "risk_level": check.get("risk_level"),
                        "gap_count": check.get("gap_count"),
                        "directory": dirname,
                    }
                )

                # 项目级健康摘要
                summary_path = f"{dirname}/healthcheck.json"
                zf.writestr(
                    summary_path,
                    json.dumps(check, ensure_ascii=False, indent=2).encode("utf-8"),
                )

                for node in check.get("nodes") or []:
                    node_key = node["key"]
                    node_dir = self.NODE_DIR.get(node_key, node_key)
                    items = node.get("evidence_items") or []
                    gaps = node.get("gaps") or []

                    index_rows.append(
                        [
                            check.get("project_code"),
                            project_id,
                            check.get("project_name"),
                            node_key,
                            node.get("name"),
                            node.get("status"),
                            node.get("evidence_count", len(items)),
                            node.get("score"),
                            check.get("readiness_score"),
                            check.get("risk_level"),
                            "; ".join(gaps),
                        ]
                    )

                    detail_headers = [
                        "id",
                        "ref_no",
                        "kind",
                        "status",
                        "event_at",
                        "summary",
                    ]
                    detail_rows = []
                    for item in items:
                        detail_rows.append(
                            [
                                item.get("id"),
                                item.get("ref_no"),
                                item.get("kind"),
                                item.get("status"),
                                item.get("event_at"),
                                item.get("summary"),
                            ]
                        )
                    csv_name = f"{dirname}/{node_dir}/evidence.csv"
                    zf.writestr(csv_name, _csv_bytes(detail_headers, detail_rows))

                    if gaps:
                        gap_csv = f"{dirname}/{node_dir}/gaps.csv"
                        zf.writestr(
                            gap_csv,
                            _csv_bytes(
                                ["gap"],
                                [[g] for g in gaps],
                            ),
                        )

            # 总索引
            zf.writestr(
                "manifest.json",
                json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"),
            )
            zf.writestr(
                "audit_index.csv",
                _csv_bytes(
                    [
                        "project_code",
                        "project_id",
                        "project_name",
                        "node_key",
                        "node_name",
                        "status",
                        "evidence_count",
                        "node_score",
                        "readiness_score",
                        "risk_level",
                        "gaps",
                    ],
                    index_rows,
                ),
            )

            # 空包时仍保证目录结构可识别
            if not project_checks:
                zf.writestr(
                    "README.txt",
                    "No projects matched the export criteria.\n".encode("utf-8"),
                )

        return buffer.getvalue()

    def streaming_response(
        self,
        project_checks: Sequence[Dict[str, Any]],
        *,
        period_start: Optional[str] = None,
        period_end: Optional[str] = None,
        filename: Optional[str] = None,
    ) -> StreamingResponse:
        """返回可下载的 ZIP StreamingResponse。"""
        content = self.build_zip_bytes(
            project_checks, period_start=period_start, period_end=period_end
        )
        stamp = datetime.utcnow().strftime("%Y%m%d%H%M%S")
        if not filename:
            if len(project_checks) == 1:
                code = project_checks[0].get("project_code") or "project"
                filename = f"ipo_audit_pack_{code}_{stamp}.zip"
            else:
                filename = f"ipo_audit_pack_batch_{stamp}.zip"
        quoted = quote(filename)
        return StreamingResponse(
            io.BytesIO(content),
            media_type="application/zip",
            headers={
                "Content-Disposition": (
                    f"attachment; filename*=UTF-8''{quoted}"
                ),
                "Content-Length": str(len(content)),
            },
        )

    @staticmethod
    def list_zip_members(zip_bytes: bytes) -> List[str]:
        """测试辅助：列出 ZIP 内文件名。"""
        with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
            return sorted(zf.namelist())
