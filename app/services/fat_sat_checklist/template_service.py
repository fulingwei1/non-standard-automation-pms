# -*- coding: utf-8 -*-
"""FAT/SAT 点检模板服务。"""

from typing import List, Optional

from sqlalchemy.orm import Session

from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.models.fat_sat_checklist import FatSatChecklistTemplate, FatSatChecklistTemplateItem
from app.schemas.fat_sat_checklist import (
    TemplateCreate,
    TemplateItemCreate,
    TemplateItemUpdate,
    TemplateUpdate,
)
from app.services.fat_sat_checklist.constants import CHECKLIST_TYPES, ITEM_GROUPS


class FatSatTemplateService:
    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id

    def list_templates(
        self,
        *,
        checklist_type: Optional[str] = None,
        equipment_type: Optional[str] = None,
        keyword: Optional[str] = None,
        active_only: bool = True,
        offset: int = 0,
        limit: int = 20,
    ):
        query = self.db.query(FatSatChecklistTemplate).filter(
            FatSatChecklistTemplate.tenant_id == self.tenant_id
        )
        if active_only:
            query = query.filter(FatSatChecklistTemplate.is_active.is_(True))
        if checklist_type:
            query = query.filter(FatSatChecklistTemplate.checklist_type == checklist_type)
        if equipment_type:
            query = query.filter(FatSatChecklistTemplate.equipment_type == equipment_type)
        query = apply_keyword_filter(
            query,
            FatSatChecklistTemplate,
            keyword,
            ["template_code", "template_name", "equipment_type"],
        )
        total = query.count()
        rows = apply_pagination(
            query.order_by(FatSatChecklistTemplate.id.desc()), offset, limit
        ).all()
        return rows, total

    def get_template(self, template_id: int) -> FatSatChecklistTemplate:
        template = (
            self.db.query(FatSatChecklistTemplate)
            .filter(
                FatSatChecklistTemplate.id == template_id,
                FatSatChecklistTemplate.tenant_id == self.tenant_id,
            )
            .first()
        )
        if not template:
            raise ValueError("点检模板不存在")
        return template

    def create_template(
        self, data: TemplateCreate, created_by: Optional[int] = None
    ) -> FatSatChecklistTemplate:
        if data.checklist_type not in CHECKLIST_TYPES:
            raise ValueError("checklist_type 必须是 FAT 或 SAT")
        exists = (
            self.db.query(FatSatChecklistTemplate)
            .filter(
                FatSatChecklistTemplate.tenant_id == self.tenant_id,
                FatSatChecklistTemplate.template_code == data.template_code,
            )
            .first()
        )
        if exists:
            raise ValueError("模板编码已存在")
        template = FatSatChecklistTemplate(
            tenant_id=self.tenant_id,
            template_code=data.template_code,
            template_name=data.template_name,
            checklist_type=data.checklist_type,
            equipment_type=data.equipment_type,
            version=data.version or "1.0",
            description=data.description,
            is_active=True,
            created_by=created_by,
        )
        self.db.add(template)
        self.db.flush()
        for item in data.items:
            self._add_item(template.id, item)
        self.db.commit()
        self.db.refresh(template)
        return template

    def update_template(
        self, template_id: int, data: TemplateUpdate
    ) -> FatSatChecklistTemplate:
        template = self.get_template(template_id)
        payload = data.model_dump(exclude_unset=True)
        for key, value in payload.items():
            setattr(template, key, value)
        self.db.commit()
        self.db.refresh(template)
        return template

    def add_item(
        self, template_id: int, data: TemplateItemCreate
    ) -> FatSatChecklistTemplateItem:
        self.get_template(template_id)
        item = self._add_item(template_id, data)
        self.db.commit()
        self.db.refresh(item)
        return item

    def update_item(
        self, item_id: int, data: TemplateItemUpdate
    ) -> FatSatChecklistTemplateItem:
        item = self._get_item(item_id)
        payload = data.model_dump(exclude_unset=True)
        if "item_group" in payload and payload["item_group"] not in ITEM_GROUPS:
            raise ValueError("无效的检查项分组")
        for key, value in payload.items():
            setattr(item, key, value)
        self.db.commit()
        self.db.refresh(item)
        return item

    def delete_item(self, item_id: int) -> None:
        item = self._get_item(item_id)
        self.db.delete(item)
        self.db.commit()

    def _get_item(self, item_id: int) -> FatSatChecklistTemplateItem:
        item = (
            self.db.query(FatSatChecklistTemplateItem)
            .filter(
                FatSatChecklistTemplateItem.id == item_id,
                FatSatChecklistTemplateItem.tenant_id == self.tenant_id,
            )
            .first()
        )
        if not item:
            raise ValueError("模板检查项不存在")
        return item

    def _add_item(
        self, template_id: int, data: TemplateItemCreate
    ) -> FatSatChecklistTemplateItem:
        if data.item_group not in ITEM_GROUPS:
            raise ValueError("无效的检查项分组")
        dup = (
            self.db.query(FatSatChecklistTemplateItem)
            .filter(
                FatSatChecklistTemplateItem.template_id == template_id,
                FatSatChecklistTemplateItem.item_code == data.item_code,
            )
            .first()
        )
        if dup:
            raise ValueError("同一模板下检查项编码不可重复")
        item = FatSatChecklistTemplateItem(
            tenant_id=self.tenant_id,
            template_id=template_id,
            item_code=data.item_code,
            item_name=data.item_name,
            item_group=data.item_group,
            standard_value=data.standard_value,
            check_method=data.check_method,
            acceptance_criteria=data.acceptance_criteria,
            unit=data.unit,
            is_blocker=bool(data.is_blocker),
            sort_order=data.sort_order or 0,
        )
        self.db.add(item)
        self.db.flush()
        return item

    def list_groups(self) -> List[dict]:
        return [{"code": k, "name": v} for k, v in ITEM_GROUPS.items()]
