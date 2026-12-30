# -*- coding: utf-8 -*-
"""文档抽取 Provider 抽象。"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional


@dataclass
class ExtractionResult:
    """统一结构化抽取输出。"""

    doc_type: str = "UNKNOWN"
    doc_no: Optional[str] = None
    counterparty_name: Optional[str] = None
    amount: Optional[Decimal] = None
    doc_date: Optional[date] = None
    has_seal_or_signature: str = "UNKNOWN"
    confidence: Decimal = Decimal("0")
    extracted_fields: Dict[str, Any] = field(default_factory=dict)
    evidence_snippets: List[str] = field(default_factory=list)
    source_text: str = ""
    provider: str = "rule_fallback"

    def to_snapshot(self) -> Dict[str, Any]:
        return {
            "doc_type": self.doc_type,
            "doc_no": self.doc_no,
            "counterparty_name": self.counterparty_name,
            "amount": str(self.amount) if self.amount is not None else None,
            "doc_date": self.doc_date.isoformat() if self.doc_date else None,
            "has_seal_or_signature": self.has_seal_or_signature,
            "confidence": float(self.confidence),
            "extracted_fields": self.extracted_fields,
            "evidence_snippets": self.evidence_snippets,
            "provider": self.provider,
        }


class DocumentExtractorProvider(ABC):
    """可插拔文档抽取器。"""

    name: str = "base"

    @abstractmethod
    def is_available(self) -> bool:
        """当前环境是否可用。"""

    @abstractmethod
    def extract(
        self,
        *,
        file_bytes: Optional[bytes] = None,
        filename: Optional[str] = None,
        mime_type: Optional[str] = None,
        text: Optional[str] = None,
        hinted_doc_type: Optional[str] = None,
    ) -> ExtractionResult:
        """执行抽取。"""
