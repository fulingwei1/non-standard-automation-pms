# -*- coding: utf-8 -*-
"""外协发料服务：CRUD、确认发料与在制台账。"""

from datetime import date
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session, selectinload

from app.common.pagination import PaginationParams
from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.models.outsourcing_closed_loop import (
    OutsourcingMaterialIssue,
    OutsourcingMaterialIssueItem,
)
from app.models.user import User
from app.schemas.outsourcing_closed_loop import IssueCreate, IssueUpdate
from app.services.outsourcing_closed_loop.codes import generate_issue_no
from app.services.outsourcing_closed_loop.constants import (
    ISSUE_EDITABLE,
    ISSUE_WIP_STATUSES,
    PROCESS_TYPES,
)
from app.services.outsourcing_closed_loop.decimal_utils import qty
from app.services.outsourcing_closed_loop.query_utils import (
    apply_tenant,
    assert_project_match,
    load_order,
    tenant_id_of,
)


class IssueService:
    """发料单业务。"""

    def __init__(self, db: Session):
        self.db = db

    def list_issues(
        self,
        user: User,
        pagination: PaginationParams,
        keyword: Optional[str] = None,
        order_id: Optional[int] = None,
        project_id: Optional[int] = None,
        vendor_id: Optional[int] = None,
        issue_status: Optional[str] = None,
    ) -> Dict[str, Any]:
        """分页列出发料单。"""
        query = apply_tenant(self.db.query(OutsourcingMaterialIssue), OutsourcingMaterialIssue, user)
        query = apply_keyword_filter(
            query, OutsourcingMaterialIssue, keyword, ["issue_no", "remark"]
        )
        if order_id:
            query = query.filter(OutsourcingMaterialIssue.order_id == order_id)
        if project_id:
            query = query.filter(OutsourcingMaterialIssue.project_id == project_id)
        if vendor_id:
            query = query.filter(OutsourcingMaterialIssue.vendor_id == vendor_id)
        if issue_status:
            query = query.filter(OutsourcingMaterialIssue.status == issue_status)
        total = query.count()
        rows = (
            apply_pagination(
                query.options(selectinload(OutsourcingMaterialIssue.items)).order_by(
                    OutsourcingMaterialIssue.id.desc()
                ),
                pagination.offset,
                pagination.limit,
            )
            .all()
        )
        return pagination.to_response(rows, total)

    def get_issue(self, issue_id: int, user: User) -> OutsourcingMaterialIssue:
        """获取发料单详情。"""
        query = apply_tenant(
            self.db.query(OutsourcingMaterialIssue).options(
                selectinload(OutsourcingMaterialIssue.items)
            ),
            OutsourcingMaterialIssue,
            user,
        )
        issue = query.filter(OutsourcingMaterialIssue.id == issue_id).first()
        if not issue:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="发料单不存在")
        return issue

    def create_issue(self, data: IssueCreate, user: User) -> OutsourcingMaterialIssue:
        """创建草稿发料单。"""
        order = load_order(self.db, data.order_id, user)
        assert_project_match(order, data.project_id)
        if data.vendor_id != order.vendor_id:
            raise HTTPException(status_code=400, detail="外协商与订单不一致")
        self._check_process_type(data.process_type)
        issue = OutsourcingMaterialIssue(
            tenant_id=tenant_id_of(user),
            issue_no=generate_issue_no(self.db),
            order_id=data.order_id,
            project_id=data.project_id,
            vendor_id=data.vendor_id,
            process_type=data.process_type,
            issue_date=data.issue_date or date.today(),
            status="DRAFT",
            remark=data.remark,
            created_by=user.id,
        )
        self.db.add(issue)
        self.db.flush()
        self._replace_items(issue, data.items, user)
        self.db.commit()
        self.db.refresh(issue)
        return self.get_issue(issue.id, user)

    def update_issue(self, issue_id: int, data: IssueUpdate, user: User) -> OutsourcingMaterialIssue:
        """更新草稿发料单；已发料不可改明细。"""
        issue = self.get_issue(issue_id, user)
        if issue.status not in ISSUE_EDITABLE:
            raise HTTPException(status_code=400, detail="发料后不可修改明细")
        if data.process_type is not None:
            self._check_process_type(data.process_type)
            issue.process_type = data.process_type
        if data.issue_date is not None:
            issue.issue_date = data.issue_date
        if data.remark is not None:
            issue.remark = data.remark
        if data.items is not None:
            self._replace_items(issue, data.items, user)
        self.db.commit()
        return self.get_issue(issue.id, user)

    def confirm_issue(self, issue_id: int, user: User) -> OutsourcingMaterialIssue:
        """DRAFT → ISSUED，写入在制余额。"""
        issue = self.get_issue(issue_id, user)
        if issue.status != "DRAFT":
            raise HTTPException(status_code=400, detail="仅草稿发料单可确认发料")
        if not issue.items:
            raise HTTPException(status_code=400, detail="发料明细不能为空")
        for item in issue.items:
            item.returned_qty = qty(item.returned_qty)
            item.consumed_qty = qty(item.consumed_qty)
            item.balance_qty = qty(item.quantity) - item.returned_qty - item.consumed_qty
        issue.status = "ISSUED"
        if not issue.issue_date:
            issue.issue_date = date.today()
        self.db.commit()
        return self.get_issue(issue.id, user)

    def list_wip_ledger(
        self,
        user: User,
        pagination: PaginationParams,
        keyword: Optional[str] = None,
        project_id: Optional[int] = None,
        vendor_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """在制发料台账：已发料且余额大于 0 的明细。"""
        query = (
            self.db.query(OutsourcingMaterialIssueItem, OutsourcingMaterialIssue)
            .join(
                OutsourcingMaterialIssue,
                OutsourcingMaterialIssueItem.issue_id == OutsourcingMaterialIssue.id,
            )
            .filter(OutsourcingMaterialIssue.status.in_(ISSUE_WIP_STATUSES))
            .filter(OutsourcingMaterialIssueItem.balance_qty > 0)
        )
        query = apply_tenant(query, OutsourcingMaterialIssue, user)
        if getattr(user, "tenant_id", None) is not None:
            query = query.filter(OutsourcingMaterialIssueItem.tenant_id == user.tenant_id)
        query = apply_keyword_filter(
            query,
            OutsourcingMaterialIssueItem,
            keyword,
            ["material_code", "material_name", "drawing_no", "part_no"],
        )
        if project_id:
            query = query.filter(OutsourcingMaterialIssue.project_id == project_id)
        if vendor_id:
            query = query.filter(OutsourcingMaterialIssue.vendor_id == vendor_id)
        total = query.count()
        rows = apply_pagination(
            query.order_by(OutsourcingMaterialIssueItem.id.desc()),
            pagination.offset,
            pagination.limit,
        ).all()
        items = [self._wip_row(item, issue) for item, issue in rows]
        return pagination.to_response(items, total)

    def _replace_items(self, issue: OutsourcingMaterialIssue, items: List[Any], user: User) -> None:
        """替换草稿明细并初始化数量。"""
        issue.items.clear()
        self.db.flush()
        for idx, raw in enumerate(items, start=1):
            project_id = raw.project_id or issue.project_id
            if project_id != issue.project_id:
                raise HTTPException(status_code=400, detail="明细项目归属与发料单不一致，禁止串料")
            quantity = qty(raw.quantity)
            if quantity <= 0:
                raise HTTPException(status_code=400, detail="发料数量必须大于 0")
            issue.items.append(
                OutsourcingMaterialIssueItem(
                    tenant_id=tenant_id_of(user),
                    item_no=raw.item_no or idx,
                    material_id=raw.material_id,
                    material_code=raw.material_code,
                    material_name=raw.material_name,
                    drawing_no=raw.drawing_no,
                    part_no=raw.part_no,
                    unit=raw.unit or "件",
                    quantity=quantity,
                    weight=qty(raw.weight) if raw.weight is not None else None,
                    batch_no=raw.batch_no,
                    project_id=project_id,
                    returned_qty=qty(0),
                    consumed_qty=qty(0),
                    balance_qty=qty(0),
                    remark=raw.remark,
                )
            )

    def _check_process_type(self, process_type: Optional[str]) -> None:
        """校验加工类型。"""
        if process_type and process_type not in PROCESS_TYPES:
            raise HTTPException(status_code=400, detail="无效的加工类型")

    def _wip_row(
        self, item: OutsourcingMaterialIssueItem, issue: OutsourcingMaterialIssue
    ) -> Dict[str, Any]:
        """组装台账行。"""
        return {
            "issue_id": issue.id,
            "issue_no": issue.issue_no,
            "issue_item_id": item.id,
            "order_id": issue.order_id,
            "project_id": issue.project_id,
            "vendor_id": issue.vendor_id,
            "material_code": item.material_code,
            "material_name": item.material_name,
            "drawing_no": item.drawing_no,
            "part_no": item.part_no,
            "quantity": qty(item.quantity),
            "returned_qty": qty(item.returned_qty),
            "consumed_qty": qty(item.consumed_qty),
            "balance_qty": qty(item.balance_qty),
            "status": issue.status,
        }
