# -*- coding: utf-8 -*-
"""在线多模态 / OCR Vision LLM Provider（OpenAI-compatible）。"""

from __future__ import annotations

import base64
import logging
import os
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, Optional

from app.services.ai_evidence.constants import (
    DOC_TYPES,
    DOC_TYPE_UNKNOWN,
    PROVIDER_VISION,
    SEAL_UNKNOWN,
)
from app.services.ai_evidence.extractors.base import (
    DocumentExtractorProvider,
    ExtractionResult,
)
from app.services.ai_structured_output import extract_json_payload

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = (
    "You are a document OCR and structured extraction engine for Chinese "
    "business evidence. Return ONLY a JSON object with keys: doc_type "
    "(CONTRACT|ACCEPTANCE|LOGISTICS_RECEIPT|BANK_RECEIPT|INVOICE|UNKNOWN), "
    "doc_no, counterparty_name, amount (number), doc_date (YYYY-MM-DD), "
    "has_seal_or_signature (YES|NO|UNKNOWN), confidence (0-1), "
    "evidence_snippets (string array)."
)


def _env_truthy(name: str) -> bool:
    return (os.getenv(name) or "").strip().lower() in {"1", "true", "yes", "on"}


def _has_api_key() -> bool:
    return any(
        (os.getenv(k) or "").strip()
        for k in (
            "OPENAI_API_KEY",
            "ZHIPU_API_KEY",
            "KIMI_API_KEY",
            "ALIBABA_API_KEY",
            "AI_EVIDENCE_API_KEY",
        )
    )


def _resolve_client_config() -> Optional[Dict[str, str]]:
    """解析可用的 OpenAI-compatible 客户端配置。"""
    dedicated = (os.getenv("AI_EVIDENCE_API_KEY") or "").strip()
    if dedicated:
        return {
            "api_key": dedicated,
            "base_url": (os.getenv("AI_EVIDENCE_BASE_URL") or "").strip() or None,
            "model": (os.getenv("AI_EVIDENCE_MODEL") or "gpt-4o-mini").strip(),
        }
    openai_key = (os.getenv("OPENAI_API_KEY") or "").strip()
    if openai_key:
        return {
            "api_key": openai_key,
            "base_url": (os.getenv("OPENAI_BASE_URL") or "").strip() or None,
            "model": (
                os.getenv("OPENAI_MODEL")
                or os.getenv("AI_DEFAULT_MODEL")
                or "gpt-4o-mini"
            ).strip(),
        }
    zhipu = (os.getenv("ZHIPU_API_KEY") or "").strip()
    if zhipu:
        return {
            "api_key": zhipu,
            "base_url": "https://open.bigmodel.cn/api/paas/v4/",
            "model": (os.getenv("ZHIPU_MODEL") or "glm-4v").strip(),
        }
    return None


def _to_decimal(value: Any) -> Optional[Decimal]:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value).replace(",", "").replace("¥", "").replace("￥", ""))
    except (InvalidOperation, ValueError):
        return None


def _to_date(value: Any) -> Optional[date]:
    if not value:
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    text = str(value).strip()[:10]
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


class VisionLlmExtractor(DocumentExtractorProvider):
    """调用 OpenAI-compatible Vision / OCR 接口做结构化抽取。"""

    name = PROVIDER_VISION

    def is_available(self) -> bool:
        if _env_truthy("AI_EVIDENCE_FORCE_RULE_FALLBACK"):
            return False
        return _has_api_key() and _resolve_client_config() is not None

    def extract(
        self,
        *,
        file_bytes: Optional[bytes] = None,
        filename: Optional[str] = None,
        mime_type: Optional[str] = None,
        text: Optional[str] = None,
        hinted_doc_type: Optional[str] = None,
    ) -> ExtractionResult:
        if not self.is_available():
            raise RuntimeError("Vision LLM provider is not configured")

        cfg = _resolve_client_config()
        assert cfg is not None

        source_text = (text or "").strip()
        is_pdf = bool(
            file_bytes
            and (
                (mime_type or "") == "application/pdf"
                or (filename or "").lower().endswith(".pdf")
            )
        )
        if not source_text and file_bytes:
            from app.services.ai_evidence.extractors.rule_fallback import (
                extract_text_from_bytes,
            )

            source_text = extract_text_from_bytes(
                file_bytes, filename=filename, mime_type=mime_type
            ).strip()

        user_content: list = []
        if source_text:
            user_content.append(
                {
                    "type": "text",
                    "text": f"OCR/source text:\n{source_text[:12000]}",
                }
            )
        if file_bytes and mime_type and mime_type.startswith("image/"):
            b64 = base64.b64encode(file_bytes).decode("ascii")
            user_content.append(
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:{mime_type};base64,{b64}"},
                }
            )
        elif is_pdf and not source_text:
            # 无文本层 PDF：无法可靠送 Vision，明确失败交给上层 fallback
            raise RuntimeError(
                f"PDF has no extractable text layer (filename={filename}); "
                "falling back to rule extractor"
            )
        if hinted_doc_type:
            user_content.append(
                {"type": "text", "text": f"Hinted doc_type={hinted_doc_type}"}
            )
        if not user_content:
            raise RuntimeError("No readable content for Vision LLM extraction")

        payload = self._call_chat(cfg, user_content)
        return self._map_payload(payload, source_text=source_text)

    def _call_chat(self, cfg: Dict[str, str], user_content: list) -> Dict[str, Any]:
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise RuntimeError("openai package not installed") from exc

        kwargs = {"api_key": cfg["api_key"]}
        if cfg.get("base_url"):
            kwargs["base_url"] = cfg["base_url"]
        client = OpenAI(**kwargs)
        resp = client.chat.completions.create(
            model=cfg["model"],
            messages=[
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": user_content},
            ],
            temperature=0,
        )
        content = resp.choices[0].message.content or ""
        parsed = extract_json_payload(content)
        if not isinstance(parsed, dict):
            raise RuntimeError("Vision LLM did not return JSON object")
        return parsed

    def _map_payload(
        self, payload: Dict[str, Any], *, source_text: str
    ) -> ExtractionResult:
        doc_type = str(payload.get("doc_type") or DOC_TYPE_UNKNOWN).upper()
        if doc_type not in DOC_TYPES:
            doc_type = DOC_TYPE_UNKNOWN
        amount = _to_decimal(payload.get("amount"))
        doc_date = _to_date(payload.get("doc_date"))
        conf_raw = payload.get("confidence", 0.7)
        try:
            confidence = Decimal(str(conf_raw))
        except (InvalidOperation, ValueError):
            confidence = Decimal("0.70")
        confidence = max(Decimal("0"), min(Decimal("1"), confidence))
        seal = str(payload.get("has_seal_or_signature") or SEAL_UNKNOWN).upper()
        if seal not in {"YES", "NO", "UNKNOWN"}:
            seal = SEAL_UNKNOWN
        snippets = payload.get("evidence_snippets") or []
        if not isinstance(snippets, list):
            snippets = [str(snippets)]
        fields = {
            **payload,
            "provider": self.name,
            "parsed_at": datetime.utcnow().isoformat() + "Z",
        }
        return ExtractionResult(
            doc_type=doc_type,
            doc_no=(str(payload["doc_no"]) if payload.get("doc_no") else None),
            counterparty_name=(
                str(payload["counterparty_name"])
                if payload.get("counterparty_name")
                else None
            ),
            amount=amount,
            doc_date=doc_date,
            has_seal_or_signature=seal,
            confidence=confidence,
            extracted_fields=fields,
            evidence_snippets=[str(s) for s in snippets],
            source_text=source_text,
            provider=self.name,
        )
