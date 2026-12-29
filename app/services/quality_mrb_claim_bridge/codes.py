# -*- coding: utf-8 -*-
"""业务单号生成。"""

from datetime import datetime, timezone


def _stamp(prefix: str, seq: int) -> str:
    stamp = datetime.now(timezone.utc).strftime("%y%m%d")
    return f"{prefix}{stamp}{seq:04d}"


def ncr_no(seq: int) -> str:
    return _stamp("NCR", seq)


def lot_no(seq: int) -> str:
    return _stamp("ISO", seq)


def mrb_no(seq: int) -> str:
    return _stamp("MRB", seq)


def doc_no(prefix: str, seq: int) -> str:
    return _stamp(prefix, seq)


def claim_no(seq: int) -> str:
    return _stamp("CLM", seq)


def cost_no(seq: int) -> str:
    return _stamp("COQ", seq)


def urgent_pr_no(seq: int) -> str:
    return _stamp("PRU", seq)
