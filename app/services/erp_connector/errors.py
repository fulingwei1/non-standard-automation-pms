# -*- coding: utf-8 -*-
"""ERP 连接器业务异常与事务辅助。"""

import logging
from contextlib import contextmanager
from typing import Iterator

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session


logger = logging.getLogger(__name__)


class NotFoundError(LookupError):
    """当前租户下记录不存在。"""


@contextmanager
def transaction(db: Session, conflict: str = "数据已被其他操作修改，请重试") -> Iterator[None]:
    try:
        yield
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        logger.warning("ERP 数据写入冲突: %s", exc.orig)
        raise ValueError(conflict) from exc
    except Exception:
        db.rollback()
        raise
