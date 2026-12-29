# -*- coding: utf-8 -*-
"""外协闭环编号：OI/OQ/OR + yymmdd + 序号。"""

from sqlalchemy.orm import Session

from app.utils.number_generator import generate_sequential_no


def generate_issue_no(db: Session) -> str:
    """生成发料单号：OI-yymmdd-xxx。"""
    from app.models.outsourcing_closed_loop import OutsourcingMaterialIssue

    return generate_sequential_no(
        db,
        OutsourcingMaterialIssue,
        "issue_no",
        "OI",
        date_format="%y%m%d",
        separator="-",
        seq_length=3,
    )


def generate_inbound_no(db: Session) -> str:
    """生成质检入库单号：OQ-yymmdd-xxx。"""
    from app.models.outsourcing_closed_loop import OutsourcingQcInbound

    return generate_sequential_no(
        db,
        OutsourcingQcInbound,
        "inbound_no",
        "OQ",
        date_format="%y%m%d",
        separator="-",
        seq_length=3,
    )


def generate_statement_no(db: Session) -> str:
    """生成对账单号：OR-yymmdd-xxx。"""
    from app.models.outsourcing_closed_loop import OutsourcingReconciliation

    return generate_sequential_no(
        db,
        OutsourcingReconciliation,
        "statement_no",
        "OR",
        date_format="%y%m%d",
        separator="-",
        seq_length=3,
    )
