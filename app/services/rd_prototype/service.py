# -*- coding: utf-8 -*-
"""研发样机与报废处置台账业务服务入口。"""

from .prototype_ops import PrototypeOpsMixin
from .scrap_ops import ScrapOpsMixin


class RdPrototypeService(PrototypeOpsMixin, ScrapOpsMixin):
    """样机与报废台账统一服务。"""

    pass
