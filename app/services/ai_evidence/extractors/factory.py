# -*- coding: utf-8 -*-
"""抽取器工厂：优先在线 Vision，回退本地规则。"""

from __future__ import annotations

import logging
from typing import Optional

from app.services.ai_evidence.extractors.base import (
    DocumentExtractorProvider,
    ExtractionResult,
)
from app.services.ai_evidence.extractors.rule_fallback import RuleFallbackExtractor
from app.services.ai_evidence.extractors.vision_llm import VisionLlmExtractor

logger = logging.getLogger(__name__)


class CompositeDocumentExtractor(DocumentExtractorProvider):
    """两层 Provider：Vision LLM → Rule Fallback。"""

    name = "composite"

    def __init__(
        self,
        vision: Optional[VisionLlmExtractor] = None,
        fallback: Optional[RuleFallbackExtractor] = None,
    ):
        self.vision = vision or VisionLlmExtractor()
        self.fallback = fallback or RuleFallbackExtractor()

    def is_available(self) -> bool:
        return self.vision.is_available() or self.fallback.is_available()

    def extract(
        self,
        *,
        file_bytes=None,
        filename=None,
        mime_type=None,
        text=None,
        hinted_doc_type=None,
    ) -> ExtractionResult:
        if self.vision.is_available():
            try:
                return self.vision.extract(
                    file_bytes=file_bytes,
                    filename=filename,
                    mime_type=mime_type,
                    text=text,
                    hinted_doc_type=hinted_doc_type,
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning("Vision LLM extract failed, fallback to rules: %s", exc)
        return self.fallback.extract(
            file_bytes=file_bytes,
            filename=filename,
            mime_type=mime_type,
            text=text,
            hinted_doc_type=hinted_doc_type,
        )


def get_default_extractor() -> DocumentExtractorProvider:
    return CompositeDocumentExtractor()
