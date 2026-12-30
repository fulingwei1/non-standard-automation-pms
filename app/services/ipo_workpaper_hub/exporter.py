# -*- coding: utf-8 -*-
"""四大循环迎检底稿 ZIP 导出（纯表 CSV + 封面目录 + 北交所自查摘要）。"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import zipfile
from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence
from urllib.parse import quote

from fastapi.responses import StreamingResponse

from app.services.ipo_workpaper_hub.constants import PACK_TYPE, PACK_VERSION


def _csv_bytes(headers: List[str], rows: List[List[Any]]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    for row in rows:
        writer.writerow(["" if v is None else v for v in row])
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def _safe_name(name: str) -> str:
    return (
        (name or "table")
        .replace("/", "-")
        .replace("\\", "-")
        .replace(" ", "_")
    )


class IpoFourCycleExporter:
    """将四大循环底稿 + 红灯清单打包为 ZIP。"""

    def build_zip_bytes(
        self,
        *,
        report_period: str,
        period_start: str,
        period_end: str,
        cycles: Sequence[Dict[str, Any]],
        findings: Sequence[Dict[str, Any]],
        package_no: Optional[str] = None,
        gaps: Optional[Sequence[str]] = None,
    ) -> bytes:
        buffer = io.BytesIO()
        generated_at = datetime.now().isoformat() + "Z"
        index_rows: List[List[Any]] = [
            ["序号", "循环", "表名", "路径", "行数", "健康度", "问题数"]
        ]
        seq = 1
        total_red = len(findings)

        with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for cycle in cycles:
                cdir = cycle.get("dir") or cycle.get("key")
                for table in cycle.get("tables") or []:
                    tname = _safe_name(table.get("name") or "table")
                    path = f"{cdir}/{tname}.csv"
                    zf.writestr(
                        path,
                        _csv_bytes(table.get("headers") or [], table.get("rows") or []),
                    )
                    # 同步一份无斜杠表头的 xlsx 友好副本（仍为 CSV，扩展名标注）
                    xlsx_path = f"{cdir}/{tname}.xlsx.csv"
                    zf.writestr(
                        xlsx_path,
                        _csv_bytes(table.get("headers") or [], table.get("rows") or []),
                    )
                    index_rows.append(
                        [
                            seq,
                            cycle.get("name"),
                            tname,
                            path,
                            table.get("row_count") or 0,
                            cycle.get("health_score"),
                            cycle.get("issue_count"),
                        ]
                    )
                    seq += 1

            # 红灯总表
            red_headers = [
                "异常类型",
                "循环",
                "严重度",
                "项目ID",
                "对端项目ID",
                "标题",
                "金额影响",
                "明细",
            ]
            red_rows = [
                [
                    f.get("anomaly_type"),
                    f.get("cycle_key"),
                    f.get("severity"),
                    f.get("project_id"),
                    f.get("related_project_id"),
                    f.get("title"),
                    f.get("amount_impact"),
                    json.dumps(f.get("detail") or {}, ensure_ascii=False),
                ]
                for f in findings
            ]
            zf.writestr(
                "00_index/redlight_register.csv",
                _csv_bytes(red_headers, red_rows),
            )

            # 封面目录索引
            zf.writestr("00_index/catalog_index.csv", _csv_bytes(index_rows[0], index_rows[1:]))

            # 勾稽汇总
            tie_out = [
                ["指标", "数值"],
                ["报告期", report_period],
                ["期初", period_start],
                ["期末", period_end],
                ["循环数", len(cycles)],
                ["纯表数", seq - 1],
                ["红灯数", total_red],
                ["适配器缺口数", len(gaps or [])],
            ]
            zf.writestr(
                "00_index/tie_out_summary.csv",
                _csv_bytes(tie_out[0], tie_out[1:]),
            )

            # 北交所问询自查摘要 Markdown
            md = self._build_self_check_markdown(
                report_period=report_period,
                period_start=period_start,
                period_end=period_end,
                cycles=cycles,
                findings=findings,
                gaps=gaps or [],
                package_no=package_no,
            )
            zf.writestr("00_index/bjse_self_check_summary.md", md.encode("utf-8"))

            manifest = {
                "pack_type": PACK_TYPE,
                "version": PACK_VERSION,
                "generated_at": generated_at,
                "package_no": package_no,
                "report_period": report_period,
                "period_start": period_start,
                "period_end": period_end,
                "cycle_count": len(cycles),
                "table_count": seq - 1,
                "redlight_count": total_red,
                "gaps": list(gaps or []),
                "cycles": [
                    {
                        "key": c.get("key"),
                        "name": c.get("name"),
                        "dir": c.get("dir"),
                        "health_score": c.get("health_score"),
                        "issue_count": c.get("issue_count"),
                        "tables": [t.get("name") for t in (c.get("tables") or [])],
                    }
                    for c in cycles
                ],
            }
            zf.writestr(
                "manifest.json",
                json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"),
            )

            if not cycles:
                zf.writestr(
                    "README.txt",
                    "No cycle tables generated; check source adapters / tenant data.\n".encode(
                        "utf-8"
                    ),
                )

        return buffer.getvalue()

    @staticmethod
    def _build_self_check_markdown(
        *,
        report_period: str,
        period_start: str,
        period_end: str,
        cycles: Sequence[Dict[str, Any]],
        findings: Sequence[Dict[str, Any]],
        gaps: Sequence[str],
        package_no: Optional[str],
    ) -> str:
        lines = [
            f"# 北交所 IPO 问询自查摘要（{report_period}）",
            "",
            f"- 底稿包编号：{package_no or '-'}",
            f"- 报告期：{period_start} ~ {period_end}",
            f"- 红灯合计：{len(findings)}",
            "",
            "## 四大循环健康度",
            "",
        ]
        for c in cycles:
            lines.append(
                f"- {c.get('name')}：健康度 {c.get('health_score')}，"
                f"问题数 {c.get('issue_count')}，"
                f"表数 {len(c.get('tables') or [])}"
            )
        lines.extend(["", "## 跨项目成本串项红灯", ""])
        if not findings:
            lines.append("- 本期未检出红灯。")
        else:
            for f in findings[:50]:
                lines.append(
                    f"- [{f.get('severity')}] {f.get('title')} "
                    f"(project={f.get('project_id')}, type={f.get('anomaly_type')})"
                )
            if len(findings) > 50:
                lines.append(f"- … 另有 {len(findings) - 50} 条，详见 redlight_register.csv")
        if gaps:
            lines.extend(["", "## 适配器缺口（容错跳过）", ""])
            for g in gaps:
                lines.append(f"- {g}")
        lines.extend(
            [
                "",
                "## 发行人整改要求",
                "",
                "1. 对全部 RED/CRITICAL 红灯指派责任人与截止日；",
                "2. 补充整改证据（凭证/工时/领料/验收原件）后闭环核销；",
                "3. 终验后费用须归入 AFTER_SALES_EXPENSE，不得冲减项目毛利；",
                "4. 研发与交付项目工时/领料禁止双重归集。",
                "",
            ]
        )
        return "\n".join(lines)

    @staticmethod
    def list_zip_members(raw: bytes) -> List[str]:
        with zipfile.ZipFile(io.BytesIO(raw), "r") as zf:
            return zf.namelist()

    @staticmethod
    def sha256(raw: bytes) -> str:
        return hashlib.sha256(raw).hexdigest()

    @staticmethod
    def as_streaming_response(raw: bytes, filename: str) -> StreamingResponse:
        headers = {
            "Content-Disposition": (
                f"attachment; filename=\"{filename}\"; "
                f"filename*=UTF-8''{quote(filename)}"
            )
        }
        return StreamingResponse(
            io.BytesIO(raw),
            media_type="application/zip",
            headers=headers,
        )
