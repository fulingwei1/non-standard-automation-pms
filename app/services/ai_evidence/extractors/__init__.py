# -*- coding: utf-8 -*-
"""可插拔文档抽取器。"""

from app.services.ai_evidence.extractors.base import (
    DocumentExtractorProvider,
    ExtractionResult,
)
from app.services.ai_evidence.extractors.factory import (
    CompositeDocumentExtractor,
    get_default_extractor,
)
from app.services.ai_evidence.extractors.rule_fallback import RuleFallbackExtractor
from app.services.ai_evidence.extractors.vision_llm import VisionLlmExtractor

__all__ = [
    "DocumentExtractorProvider",
    "ExtractionResult",
    "CompositeDocumentExtractor",
    "get_default_extractor",
    "RuleFallbackExtractor",
    "VisionLlmExtractor",
]
