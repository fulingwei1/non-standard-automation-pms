# -*- coding: utf-8 -*-
"""CSV 导出（供会计师审计）。"""

import csv
from io import StringIO
from typing import Iterable, List, Sequence


def _safe_cell(value):
    if value is None:
        return ""
    text = str(value)
    if text.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


def rows_to_csv(header: Sequence[str], rows: Iterable[Sequence]) -> bytes:
    buf = StringIO()
    writer = csv.writer(buf)
    writer.writerow(list(header))
    for row in rows:
        writer.writerow([_safe_cell(c) for c in row])
    return buf.getvalue().encode("utf-8-sig")


def worksheet_csv_rows(lines) -> List[List]:
    header = [
        "customer_id",
        "invoice_id",
        "invoice_code",
        "aging_bucket",
        "unpaid_amount",
        "portfolio_rate_pct",
        "portfolio_provision",
        "individual_provision",
        "final_provision",
        "provision_source",
        "basis_date",
        "aging_days",
    ]
    body = []
    for line in lines:
        body.append(
            [
                line.customer_id,
                line.invoice_id,
                line.invoice_code,
                line.aging_bucket,
                line.unpaid_amount,
                line.portfolio_rate_pct,
                line.portfolio_provision,
                line.individual_provision,
                line.final_provision,
                line.provision_source,
                line.basis_date,
                line.aging_days,
            ]
        )
    return [header] + body


def collection_csv_rows(records) -> List[List]:
    header = [
        "id",
        "customer_id",
        "invoice_id",
        "action_type",
        "action_date",
        "channel",
        "overdue_amount",
        "result",
        "content",
    ]
    body = []
    for r in records:
        body.append(
            [
                r.id,
                r.customer_id,
                r.invoice_id,
                r.action_type,
                r.action_date,
                r.channel,
                r.overdue_amount,
                r.result,
                r.content,
            ]
        )
    return [header] + body
