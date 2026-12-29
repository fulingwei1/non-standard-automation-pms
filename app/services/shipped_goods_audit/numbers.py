# -*- coding: utf-8 -*-
"""编号生成（租户内唯一前缀）。"""

from datetime import date


def build_no(prefix: str, seq: int, on_date: date | None = None) -> str:
    d = on_date or date.today()
    return f"{prefix}{d.strftime('%Y%m%d')}{seq:04d}"
