# -*- coding: utf-8 -*-
"""售前五件套同源文档服务。"""

from .acceptance_sync import sync_acceptance_baseline
from .contract_draft_service import (
    convert_draft_to_formal_contract,
    generate_contract_draft,
    get_contract_draft,
    list_contract_drafts,
    update_contract_draft_content,
)
from .export_service import export_contract_draft, export_technical_agreement
from .redline_service import evaluate_redline_deviations, get_or_create_redline_config
from .technical_agreement_service import (
    finalize_technical_agreement,
    generate_technical_agreement,
    get_technical_agreement,
    list_technical_agreements,
    submit_technical_agreement_review,
    update_technical_agreement_content,
)
from .version_chain import get_document_suite, mark_downstream_out_of_sync, regenerate_from_upstream

__all__ = [
    "generate_technical_agreement",
    "list_technical_agreements",
    "get_technical_agreement",
    "update_technical_agreement_content",
    "submit_technical_agreement_review",
    "finalize_technical_agreement",
    "sync_acceptance_baseline",
    "generate_contract_draft",
    "list_contract_drafts",
    "get_contract_draft",
    "update_contract_draft_content",
    "convert_draft_to_formal_contract",
    "evaluate_redline_deviations",
    "get_or_create_redline_config",
    "export_technical_agreement",
    "export_contract_draft",
    "get_document_suite",
    "mark_downstream_out_of_sync",
    "regenerate_from_upstream",
]
