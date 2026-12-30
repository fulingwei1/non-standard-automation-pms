# -*- coding: utf-8 -*-
"""本地确定性解析 + 规则抽取 Fallback。"""

from __future__ import annotations

import io
import logging
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import List, Optional, Tuple

from app.services.ai_evidence.constants import (
    DOC_TYPE_ACCEPTANCE,
    DOC_TYPE_BANK,
    DOC_TYPE_CONTRACT,
    DOC_TYPE_INVOICE,
    DOC_TYPE_LOGISTICS,
    DOC_TYPE_UNKNOWN,
    PROVIDER_RULE,
    SEAL_NO,
    SEAL_UNKNOWN,
    SEAL_YES,
)
from app.services.ai_evidence.extractors.base import (
    DocumentExtractorProvider,
    ExtractionResult,
)

logger = logging.getLogger(__name__)

_AMOUNT_PATTERNS = [
    re.compile(
        r"(?:金额|价税合计|合计金额|合同金额|收款金额|发票金额|含税金额)"
        r"[：:\s]*[¥￥]?\s*([0-9,]+\.?[0-9]*)",
        re.I,
    ),
    re.compile(r"[¥￥]\s*([0-9,]+\.?[0-9]*)"),
    re.compile(r"(?:RMB|CNY)\s*([0-9,]+\.?[0-9]*)", re.I),
]

_DATE_PATTERNS = [
    re.compile(
        r"(?:日期|签订日期|验收日期|签收日期|开票日期|交易日期|收款日期)"
        r"[：:\s]*(\d{4})[年\-/\.](\d{1,2})[月\-/\.](\d{1,2})",
        re.I,
    ),
    re.compile(r"(\d{4})[年\-/\.](\d{1,2})[月\-/\.](\d{1,2})"),
]

_DOC_NO_PATTERNS = {
    DOC_TYPE_CONTRACT: [
        re.compile(r"(?:合同编号|合同号|Contract\s*No\.?)[：:\s]*([A-Za-z0-9\-_\/]+)", re.I),
        re.compile(r"(HT[-_]?\d{6,})", re.I),
    ],
    DOC_TYPE_ACCEPTANCE: [
        re.compile(r"(?:验收单号|验收编号|Acceptance\s*No\.?)[：:\s]*([A-Za-z0-9\-_\/]+)", re.I),
        re.compile(r"(YS[-_]?\d{6,}|AO[-_]?\d{6,})", re.I),
    ],
    DOC_TYPE_LOGISTICS: [
        re.compile(r"(?:物流单号|运单号|快递单号|签收单号)[：:\s]*([A-Za-z0-9\-_\/]+)", re.I),
        re.compile(r"(SF|YT|YD|ZT|JD)\d{8,}", re.I),
    ],
    DOC_TYPE_BANK: [
        re.compile(r"(?:回单号|交易流水号|电子回单号)[：:\s]*([A-Za-z0-9\-_\/]+)", re.I),
        re.compile(r"(?:流水号)[：:\s]*([A-Za-z0-9\-_\/]+)", re.I),
    ],
    DOC_TYPE_INVOICE: [
        re.compile(r"(?:发票号码|发票号)[：:\s]*([0-9]{8,})", re.I),
        re.compile(r"(?:发票代码)[：:\s]*([0-9]{10,})", re.I),
    ],
}

_COUNTERPARTY_PATTERNS = [
    re.compile(
        r"(?:甲方|乙方|客户|购方|购买方名称|销售方|收款人|付款人|收货人|供应商)"
        r"[：:\s]*([^\n\r，,；;]{2,80})"
    ),
    re.compile(r"(?:公司名称|单位名称)[：:\s]*([^\n\r，,；;]{2,80})"),
]

_TYPE_KEYWORDS = {
    DOC_TYPE_CONTRACT: ["合同", "购销协议", "销售合同", "contract"],
    DOC_TYPE_ACCEPTANCE: ["验收单", "终验收", "验收报告", "FAT", "SAT", "acceptance"],
    DOC_TYPE_LOGISTICS: ["物流签收", "签收单", "运单", "快递", "收货确认", "POD"],
    DOC_TYPE_BANK: ["银行回单", "电子回单", "交易回单", "收款回单", "银行流水"],
    DOC_TYPE_INVOICE: ["发票", "增值税", "invoice", "税号"],
}

_SEAL_YES_KEYWORDS = ["盖章", "公章", "签字", "签署", "已签收", "已盖章", "印章", "签名"]
_SEAL_NO_KEYWORDS = ["未盖章", "无章", "缺章", "未签字", "待签字"]


def _parse_amount(text: str) -> Tuple[Optional[Decimal], Optional[str]]:
    for pat in _AMOUNT_PATTERNS:
        m = pat.search(text)
        if m:
            raw = m.group(1).replace(",", "")
            try:
                return Decimal(raw), m.group(0)
            except (InvalidOperation, ValueError):
                continue
    return None, None


def _parse_date(text: str) -> Tuple[Optional[date], Optional[str]]:
    for pat in _DATE_PATTERNS:
        m = pat.search(text)
        if m:
            try:
                y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
                return date(y, mo, d), m.group(0)
            except (ValueError, IndexError):
                continue
    return None, None


def _parse_doc_no(text: str, doc_type: str) -> Tuple[Optional[str], Optional[str]]:
    patterns = list(_DOC_NO_PATTERNS.get(doc_type, []))
    # 通用兜底
    patterns.append(
        re.compile(r"(?:单号|编号|号码)[：:\s]*([A-Za-z0-9\-_\/]{4,})", re.I)
    )
    for pat in patterns:
        m = pat.search(text)
        if m:
            return m.group(1).strip(), m.group(0)
    return None, None


def _parse_counterparty(text: str) -> Tuple[Optional[str], Optional[str]]:
    for pat in _COUNTERPARTY_PATTERNS:
        m = pat.search(text)
        if m:
            name = m.group(1).strip().strip("。.;；")
            if len(name) >= 2:
                return name, m.group(0)
    return None, None


def _detect_doc_type(text: str, filename: Optional[str] = None) -> Tuple[str, Decimal]:
    blob = f"{filename or ''}\n{text}".lower()
    scores = {}
    for dtype, kws in _TYPE_KEYWORDS.items():
        score = sum(1 for kw in kws if kw.lower() in blob)
        if score:
            scores[dtype] = score
    if not scores:
        return DOC_TYPE_UNKNOWN, Decimal("0.20")
    best = max(scores, key=scores.get)
    conf = min(Decimal("0.95"), Decimal("0.45") + Decimal(scores[best]) * Decimal("0.15"))
    return best, conf


def _detect_seal(text: str) -> str:
    lower = text.lower()
    if any(k in text or k.lower() in lower for k in _SEAL_NO_KEYWORDS):
        return SEAL_NO
    if any(k in text or k.lower() in lower for k in _SEAL_YES_KEYWORDS):
        return SEAL_YES
    return SEAL_UNKNOWN


def extract_text_from_bytes(
    file_bytes: Optional[bytes],
    filename: Optional[str] = None,
    mime_type: Optional[str] = None,
) -> str:
    """从 PDF/图片/纯文本尽量提取文本层；失败返回空串。"""
    if not file_bytes:
        return ""
    name = (filename or "").lower()
    mime = (mime_type or "").lower()

    if mime.startswith("text/") or name.endswith(".txt"):
        try:
            return file_bytes.decode("utf-8")
        except UnicodeDecodeError:
            return file_bytes.decode("gbk", errors="ignore")

    if mime == "application/pdf" or name.endswith(".pdf"):
        text = _extract_pdf_text(file_bytes)
        if text:
            return text

    # 图片无 OCR 环境时返回空，由上层用手动 text 或 vision provider 补齐
    return ""


def _extract_pdf_text(file_bytes: bytes) -> str:
    try:
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(file_bytes))
        parts: List[str] = []
        for page in reader.pages:
            parts.append(page.extract_text() or "")
        return "\n".join(parts).strip()
    except Exception as exc:  # noqa: BLE001
        logger.debug("pypdf extract failed: %s", exc)
    try:
        import PyPDF2

        reader = PyPDF2.PdfReader(io.BytesIO(file_bytes))
        parts = [(p.extract_text() or "") for p in reader.pages]
        return "\n".join(parts).strip()
    except Exception as exc:  # noqa: BLE001
        logger.debug("PyPDF2 extract failed: %s", exc)
    return ""


class RuleFallbackExtractor(DocumentExtractorProvider):
    """正则 + 关键词确定性抽取，保证离线/单测可跑通。"""

    name = PROVIDER_RULE

    def is_available(self) -> bool:
        return True

    def extract(
        self,
        *,
        file_bytes: Optional[bytes] = None,
        filename: Optional[str] = None,
        mime_type: Optional[str] = None,
        text: Optional[str] = None,
        hinted_doc_type: Optional[str] = None,
    ) -> ExtractionResult:
        source = (text or "").strip()
        if not source:
            source = extract_text_from_bytes(file_bytes, filename, mime_type)

        snippets: List[str] = []
        if hinted_doc_type and hinted_doc_type != DOC_TYPE_UNKNOWN:
            doc_type = hinted_doc_type
            type_conf = Decimal("0.85")
        else:
            doc_type, type_conf = _detect_doc_type(source, filename)

        doc_no, snip = _parse_doc_no(source, doc_type)
        if snip:
            snippets.append(snip)
        counterparty, snip = _parse_counterparty(source)
        if snip:
            snippets.append(snip)
        amount, snip = _parse_amount(source)
        if snip:
            snippets.append(snip)
        doc_date, snip = _parse_date(source)
        if snip:
            snippets.append(snip)
        seal = _detect_seal(source) if source else SEAL_UNKNOWN

        field_hits = sum(
            1
            for v in (doc_no, counterparty, amount, doc_date)
            if v is not None
        )
        confidence = type_conf
        if source:
            confidence = min(
                Decimal("0.98"),
                type_conf + Decimal(field_hits) * Decimal("0.08"),
            )
        else:
            confidence = Decimal("0.10")

        fields = {
            "doc_type": doc_type,
            "doc_no": doc_no,
            "counterparty_name": counterparty,
            "amount": str(amount) if amount is not None else None,
            "doc_date": doc_date.isoformat() if doc_date else None,
            "has_seal_or_signature": seal,
            "parsed_at": datetime.utcnow().isoformat() + "Z",
            "evidence_snippets": snippets,
        }
        return ExtractionResult(
            doc_type=doc_type,
            doc_no=doc_no,
            counterparty_name=counterparty,
            amount=amount,
            doc_date=doc_date,
            has_seal_or_signature=seal,
            confidence=confidence,
            extracted_fields=fields,
            evidence_snippets=snippets,
            source_text=source,
            provider=self.name,
        )
