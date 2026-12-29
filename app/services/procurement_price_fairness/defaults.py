# -*- coding: utf-8 -*-
"""采购比价公允性默认阈值。"""

from decimal import Decimal

DEFAULT_COMPARISON_THRESHOLD = Decimal("10000.00")
DEFAULT_MIN_QUOTE_COUNT = 3
DEFAULT_DEVIATION_RATIO = Decimal("0.1000")
MONEY_QUANT = Decimal("0.01")
PRICE_QUANT = Decimal("0.0001")
RATIO_QUANT = Decimal("0.0001")
