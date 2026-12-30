# -*- coding: utf-8 -*-
"""技术协议 / 商务合同草稿导出 Word 与 PDF。"""

from __future__ import annotations

import io
from typing import Any, Dict, Tuple

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.modules.presale.models.document_suite import (
    PresaleContractDraft,
    PresaleTechnicalAgreement,
)


def _require_tenant(user) -> int:
    if user.tenant_id is None:
        raise HTTPException(403, "当前用户未关联租户")
    return int(user.tenant_id)


def _load_agreement(db: Session, tenant_id: int, agreement_id: int) -> PresaleTechnicalAgreement:
    row = (
        db.query(PresaleTechnicalAgreement)
        .filter(
            PresaleTechnicalAgreement.id == agreement_id,
            PresaleTechnicalAgreement.tenant_id == tenant_id,
        )
        .first()
    )
    if not row:
        raise HTTPException(404, "技术协议不存在")
    return row


def _load_draft(db: Session, tenant_id: int, draft_id: int) -> PresaleContractDraft:
    row = (
        db.query(PresaleContractDraft)
        .filter(
            PresaleContractDraft.id == draft_id,
            PresaleContractDraft.tenant_id == tenant_id,
        )
        .first()
    )
    if not row:
        raise HTTPException(404, "商务合同草稿不存在")
    return row


def _add_kv_paragraphs(doc, mapping: Dict[str, Any]) -> None:
    for key, value in mapping.items():
        if isinstance(value, (dict, list)):
            continue
        doc.add_paragraph(f"{key}: {value}")


def _agreement_to_docx(row: PresaleTechnicalAgreement) -> bytes:
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt

    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Microsoft YaHei"
    style.font.size = Pt(11)

    title = doc.add_heading(row.title or "技术协议", level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    content = row.content or {}

    header = content.get("header") or {}
    doc.add_paragraph(f"客户：{header.get('customer_name') or ''}")
    doc.add_paragraph(f"商机：{header.get('opportunity_name') or ''}")
    doc.add_paragraph(f"版本：V{row.version_no}  状态：{row.status}")

    specs = content.get("equipment_specs") or {}
    doc.add_heading("一、设备总体规格与工艺路线", level=1)
    doc.add_paragraph(specs.get("overview") or "")
    if specs.get("process_route"):
        doc.add_paragraph(f"工艺路线：{specs['process_route']}")
    _add_kv_paragraphs(
        doc,
        {
            "设备类型": specs.get("equipment_type"),
            "产能/规模": specs.get("capacity"),
        },
    )

    doc.add_heading("二、工位清单与标准模块配置", level=1)
    for station in content.get("stations") or []:
        doc.add_paragraph(
            f"{station.get('seq')}. {station.get('name')} "
            f"模块数={len(station.get('modules') or [])}"
        )

    doc.add_heading("三、关键验收指标", level=1)
    metrics = content.get("acceptance_metrics") or {}
    for key, label in (
        ("cycle_time_sec", "节拍 CT(秒)"),
        ("yield_pct", "良率 Yield(%)"),
        ("oee_pct", "稼动率 OEE(%)"),
        ("cpk", "CPK"),
        ("trial_hours", "连续试产时长(小时)"),
        ("trial_pieces", "连续试产件数"),
    ):
        doc.add_paragraph(f"{label}: {metrics.get(key)}")

    doc.add_heading("四、双方接口与职责分工", level=1)
    for duty in content.get("interface_duties") or []:
        doc.add_paragraph(f"[{duty.get('party')}] {duty.get('item')}: {duty.get('notes')}")

    doc.add_heading("五、FAT / SAT / 终验条件", level=1)
    for stage, payload in (content.get("fat_sat_final") or {}).items():
        doc.add_paragraph(f"{stage.upper()}: {payload.get('criteria')}")

    doc.add_heading("六、质保期边界与除外责任", level=1)
    warranty = content.get("warranty_boundary") or {}
    doc.add_paragraph(
        f"质保期 {warranty.get('warranty_months')} 月，起算：{warranty.get('start_event')}"
    )
    doc.add_paragraph(warranty.get("notes") or "")
    for item in content.get("exclusions") or []:
        doc.add_paragraph(f"- {item}")

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _contract_to_docx(row: PresaleContractDraft) -> bytes:
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt

    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Microsoft YaHei"
    style.font.size = Pt(11)

    title = doc.add_heading(row.title or "商务合同草稿", level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    content = row.content or {}
    header = content.get("header") or {}
    doc.add_paragraph(f"客户：{header.get('customer_name') or ''}")
    doc.add_paragraph(f"报价单：{header.get('quote_code') or ''}")
    doc.add_paragraph(f"版本：V{row.version_no}  状态：{row.status}")

    subject = content.get("subject") or {}
    doc.add_heading("一、标的物与技术协议附件", level=1)
    doc.add_paragraph(subject.get("description") or "")
    ref = subject.get("technical_agreement_ref") or {}
    doc.add_paragraph(
        f"技术协议附件：ID={ref.get('id')} 版本=V{ref.get('version_no')} "
        f"{ref.get('attachment') or ''}"
    )

    pricing = content.get("pricing") or {}
    doc.add_heading("二、价格与交期", level=1)
    doc.add_paragraph(f"含税总价：{pricing.get('total_amount_with_tax')}")
    doc.add_paragraph(f"税率：{pricing.get('tax_rate')}%")
    doc.add_paragraph(f"交期天数：{pricing.get('lead_days')}")
    for item in pricing.get("line_items") or []:
        doc.add_paragraph(
            f"- {item.get('name')} x{item.get('quantity')} = {item.get('total_price')}"
        )

    doc.add_heading("三、付款里程碑", level=1)
    for item in row.payment_plan or content.get("payment_milestones") or []:
        doc.add_paragraph(f"{item.get('label') or item.get('type')}: {item.get('ratio')}%")

    doc.add_heading("四、质保 / 违约 / 知识产权与争议", level=1)
    warranty = content.get("warranty") or {}
    breach = content.get("breach") or {}
    ip = content.get("ip_and_dispute") or {}
    doc.add_paragraph(f"质保期：{warranty.get('months')} 月")
    doc.add_paragraph(f"违约金上限：{breach.get('penalty_cap_ratio')}%")
    doc.add_paragraph(f"知识产权：{ip.get('ip')}")
    doc.add_paragraph(f"争议解决：{ip.get('dispute')}")

    if row.redline_deviations:
        doc.add_heading("五、红线偏离（内部）", level=1)
        for d in row.redline_deviations:
            doc.add_paragraph(
                f"[{d.get('severity')}] {d.get('code')}: {d.get('message')}"
            )

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _simple_pdf(title: str, lines: list) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    width, height = A4
    # Prefer common CJK fonts when available; fall back to Helvetica.
    font_name = "Helvetica"
    for path, name in (
        ("/usr/share/fonts/truetype/wqy/wqy-microhei.ttc", "WQY"),
        ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "NotoSansCJK"),
    ):
        try:
            pdfmetrics.registerFont(TTFont(name, path))
            font_name = name
            break
        except Exception:
            continue

    y = height - 50
    c.setFont(font_name, 16)
    c.drawString(50, y, title[:80])
    y -= 30
    c.setFont(font_name, 10)
    for line in lines:
        if y < 50:
            c.showPage()
            c.setFont(font_name, 10)
            y = height - 50
        text = str(line)[:110]
        try:
            c.drawString(50, y, text)
        except Exception:
            c.drawString(50, y, text.encode("ascii", "ignore").decode("ascii"))
        y -= 14
    c.save()
    return buf.getvalue()


def _agreement_to_pdf(row: PresaleTechnicalAgreement) -> bytes:
    content = row.content or {}
    metrics = content.get("acceptance_metrics") or {}
    lines = [
        f"Version: V{row.version_no} Status: {row.status}",
        f"Customer: {(content.get('header') or {}).get('customer_name')}",
        "Acceptance Metrics:",
        f"  CT={metrics.get('cycle_time_sec')} Yield={metrics.get('yield_pct')}",
        f"  OEE={metrics.get('oee_pct')} CPK={metrics.get('cpk')}",
        f"Stations: {len(content.get('stations') or [])}",
        f"Warranty months: {(content.get('warranty_boundary') or {}).get('warranty_months')}",
    ]
    for item in content.get("exclusions") or []:
        lines.append(f"- {item}")
    return _simple_pdf(row.title or "Technical Agreement", lines)


def _contract_to_pdf(row: PresaleContractDraft) -> bytes:
    content = row.content or {}
    pricing = content.get("pricing") or {}
    lines = [
        f"Version: V{row.version_no} Status: {row.status}",
        f"Total: {pricing.get('total_amount_with_tax')} Tax: {pricing.get('tax_rate')}%",
        "Payment plan:",
    ]
    for item in row.payment_plan or []:
        lines.append(f"  {item.get('type')}: {item.get('ratio')}%")
    if row.redline_deviations:
        lines.append("Redline deviations:")
        for d in row.redline_deviations:
            lines.append(f"  [{d.get('severity')}] {d.get('message')}")
    return _simple_pdf(row.title or "Commercial Contract Draft", lines)


def export_technical_agreement(
    db: Session, user, agreement_id: int, fmt: str
) -> Tuple[bytes, str, str]:
    tenant_id = _require_tenant(user)
    row = _load_agreement(db, tenant_id, agreement_id)
    fmt = (fmt or "docx").lower()
    if fmt == "docx":
        return _agreement_to_docx(row), "application/vnd.openxmlformats-officedocument.wordprocessingml.document", f"technical-agreement-{row.id}.docx"
    if fmt == "pdf":
        return _agreement_to_pdf(row), "application/pdf", f"technical-agreement-{row.id}.pdf"
    raise HTTPException(400, "仅支持 docx / pdf")


def export_contract_draft(
    db: Session, user, draft_id: int, fmt: str
) -> Tuple[bytes, str, str]:
    tenant_id = _require_tenant(user)
    row = _load_draft(db, tenant_id, draft_id)
    fmt = (fmt or "docx").lower()
    if fmt == "docx":
        return _contract_to_docx(row), "application/vnd.openxmlformats-officedocument.wordprocessingml.document", f"contract-draft-{row.id}.docx"
    if fmt == "pdf":
        return _contract_to_pdf(row), "application/pdf", f"contract-draft-{row.id}.pdf"
    raise HTTPException(400, "仅支持 docx / pdf")
