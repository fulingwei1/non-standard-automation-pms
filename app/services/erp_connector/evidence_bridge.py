# -*- coding: utf-8 -*-
"""把清洗通过的销售发票、银行回单登记到现有凭证外部证据勾稽模块。"""

from decimal import Decimal
from typing import Dict, List

from sqlalchemy.orm import Session

from app.models.erp_connector import ErpCleanedRecord
from app.models.project import Project
from app.models.user import User
from app.models.voucher_evidence import VoucherExternalEvidence
from app.services.erp_connector.constants import DOC_BANK_RECEIPT, DOC_SALES_INVOICE
from app.services.erp_connector.errors import transaction
from app.services.erp_connector.ledger_service import ErpLedgerService
from app.services.voucher_evidence.constants import (
    EVIDENCE_BANK_RECEIPT,
    EVIDENCE_INVOICE,
    SOURCE_IMPORT,
)
from app.services.voucher_evidence.evidence_service import create_evidence

EVIDENCE_BY_DOCUMENT = {DOC_SALES_INVOICE: EVIDENCE_INVOICE, DOC_BANK_RECEIPT: EVIDENCE_BANK_RECEIPT}


def _group(records: List[ErpCleanedRecord]) -> Dict[str, List[ErpCleanedRecord]]:
    grouped: Dict[str, List[ErpCleanedRecord]] = {}
    for rec in records:
        grouped.setdefault(rec.document_no, []).append(rec)
    return grouped


def publish_evidence(db: Session, user: User, batch_id: int) -> Dict[str, int]:
    """按单号汇总登记；已存在的外部证据保持原样。"""
    tenant_id = int(user.tenant_id)
    batch = ErpLedgerService(db).get_batch(tenant_id, batch_id)
    evidence_type = EVIDENCE_BY_DOCUMENT.get(batch.document_type)
    if not evidence_type:
        raise ValueError("仅销售发票和银行回单可登记为凭证证据")
    if batch.source_key.startswith("SAMPLE:"):
        raise ValueError("模板样例数据不能登记为凭证证据")
    records = db.query(ErpCleanedRecord).filter(
        ErpCleanedRecord.tenant_id == tenant_id, ErpCleanedRecord.batch_id == batch_id
    ).order_by(ErpCleanedRecord.id).all()
    if not records:
        raise ValueError("该批次没有清洗通过的记录")
    grouped = _group(records)
    existing = {ref for (ref,) in db.query(VoucherExternalEvidence.external_ref_no).filter(
        VoucherExternalEvidence.tenant_id == tenant_id,
        VoucherExternalEvidence.evidence_type == evidence_type,
        VoucherExternalEvidence.external_ref_no.in_(list(grouped)),
    )}
    codes = {r.pms_project_code for r in records if r.pms_project_code}
    projects = dict(db.query(Project.project_code, Project.id).filter(
        Project.tenant_id == tenant_id, Project.project_code.in_(codes)
    ).all()) if codes else {}
    with transaction(db):
        for doc_no, lines in grouped.items():
            if doc_no in existing:
                continue
            head = lines[0]
            code = head.pms_project_code if len(head.pms_project_code or "") <= 32 else None
            create_evidence(db, user, {
                "evidence_type": evidence_type,
                "external_ref_no": doc_no,
                "counterparty_name": head.counterparty_name or head.counterparty_code,
                "amount": sum((Decimal(r.amount) for r in lines), Decimal("0")),
                "evidence_date": head.document_date,
                "period": head.accounting_period,
                "project_id": projects.get(code),
                "project_code": code,
                "source_ref_table": ErpCleanedRecord.__tablename__,
                "source_ref_id": head.id,
                "meta": {"source_key": head.source_key, "direction": head.direction, "batch_no": batch.batch_no},
            }, source_system=SOURCE_IMPORT)
    return {"created": len(grouped) - len(existing), "skipped": len(existing)}
