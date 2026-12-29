# -*- coding: utf-8 -*-
"""样机/报废台账服务公共基类。"""

from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.rd_project import RdProject
from app.models.rd_prototype import RdPrototype, RdScrapDisposal
from app.models.user import User


class RdPrototypeBaseService:
    """租户校验与实体加载。"""

    def __init__(self, db: Session):
        self.db = db

    def _require_tenant(self, user: User) -> Optional[int]:
        tenant_id = getattr(user, "tenant_id", None)
        if tenant_id is None and not getattr(user, "is_superuser", False):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="缺少租户上下文",
            )
        return tenant_id

    def _tenant_filter(self, query, model, user: User):
        tenant_id = self._require_tenant(user)
        if tenant_id is None:
            return query
        return query.filter(model.tenant_id == tenant_id)

    def _get_prototype(self, prototype_id: int, user: User) -> RdPrototype:
        query = self.db.query(RdPrototype).filter(
            RdPrototype.id == prototype_id,
            RdPrototype.is_active.is_(True),
        )
        query = self._tenant_filter(query, RdPrototype, user)
        item = query.first()
        if not item:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="样机不存在"
            )
        return item

    def _get_scrap(self, scrap_id: int, user: User) -> RdScrapDisposal:
        query = self.db.query(RdScrapDisposal).filter(RdScrapDisposal.id == scrap_id)
        query = self._tenant_filter(query, RdScrapDisposal, user)
        item = query.first()
        if not item:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="报废单不存在"
            )
        return item

    def _validate_rd_project(self, rd_project_id: Optional[int], user: User) -> None:
        if rd_project_id is None:
            return
        query = self.db.query(RdProject).filter(RdProject.id == rd_project_id)
        query = self._tenant_filter(query, RdProject, user)
        if not query.first():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="研发项目不存在"
            )
