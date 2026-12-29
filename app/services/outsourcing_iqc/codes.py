# -*- coding: utf-8 -*-
"""外协 IQC 编号：OM/OQ/OD + yymmdd + 序号。"""

from sqlalchemy.orm import Session

from app.utils.number_generator import generate_sequential_no


def generate_track_no(db: Session) -> str:
    """机加进度追踪单号：OM-yymmdd-xxx。"""
    from app.models.outsourcing_iqc import OutsourcingMachiningTrack

    return generate_sequential_no(
        db,
        OutsourcingMachiningTrack,
        "track_no",
        "OM",
        date_format="%y%m%d",
        separator="-",
        seq_length=3,
    )


def generate_iqc_no(db: Session) -> str:
    """来料检验单号：OQI-yymmdd-xxx。"""
    from app.models.outsourcing_iqc import OutsourcingIqcInspection

    return generate_sequential_no(
        db,
        OutsourcingIqcInspection,
        "inspection_no",
        "OQI",
        date_format="%y%m%d",
        separator="-",
        seq_length=3,
    )


def generate_disposition_no(db: Session) -> str:
    """不合格处置单号：OQD-yymmdd-xxx。"""
    from app.models.outsourcing_iqc import OutsourcingIqcDisposition

    return generate_sequential_no(
        db,
        OutsourcingIqcDisposition,
        "disposition_no",
        "OQD",
        date_format="%y%m%d",
        separator="-",
        seq_length=3,
    )


def generate_urgent_order_no(db: Session) -> str:
    """加急补件单号：OUR-yymmdd-xxx（按处置单号序列派生，避免空字段计数）。"""
    from datetime import date

    from app.models.outsourcing_iqc import OutsourcingIqcDisposition

    prefix = f"OUR-{date.today().strftime('%y%m%d')}-"
    count = (
        db.query(OutsourcingIqcDisposition)
        .filter(OutsourcingIqcDisposition.urgent_order_no.isnot(None))
        .filter(OutsourcingIqcDisposition.urgent_order_no.like(f"{prefix}%"))
        .count()
    )
    return f"{prefix}{count + 1:03d}"
