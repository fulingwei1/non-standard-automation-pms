# -*- coding: utf-8 -*-
"""外协质检入库服务：确认时核销发料余额。"""

from datetime import date
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session, selectinload

from app.common.pagination import PaginationParams
from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.models.outsourcing_closed_loop import (
    OutsourcingMaterialIssue,
    OutsourcingMaterialIssueItem,
    OutsourcingQcInbound,
    OutsourcingQcInboundItem,
)
from app.models.user import User
from app.schemas.outsourcing_closed_loop import QcInboundCreate, QcInboundUpdate
from app.services.outsourcing_closed_loop.codes import generate_inbound_no
from app.services.outsourcing_closed_loop.constants import QC_EDITABLE, QC_RESULTS
from app.services.outsourcing_closed_loop.decimal_utils import money, qty
from app.services.outsourcing_closed_loop.query_utils import (
    apply_tenant,
    assert_project_match,
    load_order,
    tenant_id_of,
)


class QcInboundService:
    """质检入库业务。"""

    def __init__(self, db: Session):
        self.db = db

    def list_inbounds(
        self,
        user: User,
        pagination: PaginationParams,
        keyword: Optional[str] = None,
        order_id: Optional[int] = None,
        project_id: Optional[int] = None,
        vendor_id: Optional[int] = None,
        inbound_status: Optional[str] = None,
    ) -> Dict[str, Any]:
        """分页列出质检入库单。"""
        query = apply_tenant(self.db.query(OutsourcingQcInbound), OutsourcingQcInbound, user)
        query = apply_keyword_filter(
            query, OutsourcingQcInbound, keyword, ["inbound_no", "remark"]
        )
        if order_id:
            query = query.filter(OutsourcingQcInbound.order_id == order_id)
        if project_id:
            query = query.filter(OutsourcingQcInbound.project_id == project_id)
        if vendor_id:
            query = query.filter(OutsourcingQcInbound.vendor_id == vendor_id)
        if inbound_status:
            query = query.filter(OutsourcingQcInbound.status == inbound_status)
        total = query.count()
        rows = apply_pagination(
            query.options(selectinload(OutsourcingQcInbound.items)).order_by(
                OutsourcingQcInbound.id.desc()
            ),
            pagination.offset,
            pagination.limit,
        ).all()
        return pagination.to_response(rows, total)

    def get_inbound(self, inbound_id: int, user: User) -> OutsourcingQcInbound:
        """获取质检入库单详情。"""
        query = apply_tenant(
            self.db.query(OutsourcingQcInbound).options(selectinload(OutsourcingQcInbound.items)),
            OutsourcingQcInbound,
            user,
        )
        inbound = query.filter(OutsourcingQcInbound.id == inbound_id).first()
        if not inbound:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="质检入库单不存在")
        return inbound

    def create_inbound(self, data: QcInboundCreate, user: User) -> OutsourcingQcInbound:
        """创建草稿质检入库单。"""
        order = load_order(self.db, data.order_id, user)
        assert_project_match(order, data.project_id)
        if data.vendor_id != order.vendor_id:
            raise HTTPException(status_code=400, detail="外协商与订单不一致")
        self._check_result(data.inspect_result)
        inbound = OutsourcingQcInbound(
            tenant_id=tenant_id_of(user),
            inbound_no=generate_inbound_no(self.db),
            order_id=data.order_id,
            project_id=data.project_id,
            vendor_id=data.vendor_id,
            issue_id=data.issue_id,
            expected_return_date=data.expected_return_date,
            actual_return_date=data.actual_return_date,
            voucher_path=data.voucher_path,
            inspect_result=data.inspect_result,
            status="DRAFT",
            remark=data.remark,
            created_by=user.id,
        )
        self.db.add(inbound)
        self.db.flush()
        self._replace_items(inbound, data.items, user)
        self._rollup_header(inbound)
        self.db.commit()
        return self.get_inbound(inbound.id, user)

    def update_inbound(
        self, inbound_id: int, data: QcInboundUpdate, user: User
    ) -> OutsourcingQcInbound:
        """更新草稿质检入库单。"""
        inbound = self.get_inbound(inbound_id, user)
        if inbound.status not in QC_EDITABLE:
            raise HTTPException(status_code=400, detail="已确认的质检单不可修改")
        if data.issue_id is not None:
            inbound.issue_id = data.issue_id
        if data.expected_return_date is not None:
            inbound.expected_return_date = data.expected_return_date
        if data.actual_return_date is not None:
            inbound.actual_return_date = data.actual_return_date
        if data.voucher_path is not None:
            inbound.voucher_path = data.voucher_path
        if data.inspect_result is not None:
            self._check_result(data.inspect_result)
            inbound.inspect_result = data.inspect_result
        if data.remark is not None:
            inbound.remark = data.remark
        if data.items is not None:
            self._replace_items(inbound, data.items, user)
        self._rollup_header(inbound)
        self.db.commit()
        return self.get_inbound(inbound.id, user)

    def confirm_inbound(self, inbound_id: int, user: User) -> OutsourcingQcInbound:
        """确认质检：计算逾期并核销发料余额。"""
        inbound = self.get_inbound(inbound_id, user)
        if inbound.status != "DRAFT":
            raise HTTPException(status_code=400, detail="仅草稿质检单可确认")
        inbound.overdue_days = self._overdue_days(inbound)
        self._writeoff_items(inbound, user)
        self._rollup_header(inbound)
        inbound.status = "CONFIRMED"
        if not inbound.actual_return_date:
            inbound.actual_return_date = date.today()
        self.db.commit()
        return self.get_inbound(inbound.id, user)

    def _writeoff_items(self, inbound: OutsourcingQcInbound, user: User) -> None:
        """按明细核销发料 consumed_qty / balance_qty。"""
        for item in inbound.items:
            writeoff = qty(item.writeoff_qty or item.received_qty)
            item.writeoff_qty = writeoff
            if not item.issue_item_id:
                continue
            issue_item = self._load_issue_item(item.issue_item_id, inbound, user)
            balance = qty(issue_item.balance_qty)
            if writeoff > balance:
                raise HTTPException(status_code=400, detail="核销数量超过在制余额")
            issue_item.consumed_qty = qty(issue_item.consumed_qty) + writeoff
            issue_item.balance_qty = (
                qty(issue_item.quantity)
                - qty(issue_item.returned_qty)
                - qty(issue_item.consumed_qty)
            )
            self._refresh_issue_status(issue_item.issue_id, user)

    def _load_issue_item(
        self, issue_item_id: int, inbound: OutsourcingQcInbound, user: User
    ) -> OutsourcingMaterialIssueItem:
        """加载发料明细并校验项目/租户。"""
        query = apply_tenant(
            self.db.query(OutsourcingMaterialIssueItem), OutsourcingMaterialIssueItem, user
        )
        issue_item = query.filter(OutsourcingMaterialIssueItem.id == issue_item_id).first()
        if not issue_item:
            raise HTTPException(status_code=404, detail="关联发料明细不存在")
        if issue_item.project_id and issue_item.project_id != inbound.project_id:
            raise HTTPException(status_code=400, detail="发料明细项目与入库单不一致，禁止串料")
        return issue_item

    def _refresh_issue_status(self, issue_id: int, user: User) -> None:
        """余额清零则关闭发料单。"""
        issue = apply_tenant(
            self.db.query(OutsourcingMaterialIssue).options(
                selectinload(OutsourcingMaterialIssue.items)
            ),
            OutsourcingMaterialIssue,
            user,
        ).filter(OutsourcingMaterialIssue.id == issue_id).first()
        if not issue:
            return
        remain = sum((qty(i.balance_qty) for i in issue.items), qty(0))
        if remain <= 0 and issue.status in ("ISSUED", "PARTIAL_RETURNED"):
            issue.status = "CLOSED"

    def _replace_items(self, inbound: OutsourcingQcInbound, items: List[Any], user: User) -> None:
        """替换草稿明细。"""
        inbound.items.clear()
        self.db.flush()
        for raw in items:
            writeoff = raw.writeoff_qty if raw.writeoff_qty is not None else raw.received_qty
            inbound.items.append(
                OutsourcingQcInboundItem(
                    tenant_id=tenant_id_of(user),
                    issue_item_id=raw.issue_item_id,
                    drawing_no=raw.drawing_no,
                    part_no=raw.part_no,
                    material_code=raw.material_code,
                    material_name=raw.material_name,
                    received_qty=qty(raw.received_qty),
                    qualified_qty=qty(raw.qualified_qty),
                    defective_qty=qty(raw.defective_qty),
                    rework_qty=qty(raw.rework_qty),
                    scrap_qty=qty(raw.scrap_qty),
                    scrap_deduction=money(raw.scrap_deduction),
                    writeoff_qty=qty(writeoff),
                )
            )

    def _rollup_header(self, inbound: OutsourcingQcInbound) -> None:
        """汇总头表数量与扣款。"""
        inbound.qualified_qty = sum((qty(i.qualified_qty) for i in inbound.items), qty(0))
        inbound.defective_qty = sum((qty(i.defective_qty) for i in inbound.items), qty(0))
        inbound.rework_qty = sum((qty(i.rework_qty) for i in inbound.items), qty(0))
        inbound.scrap_qty = sum((qty(i.scrap_qty) for i in inbound.items), qty(0))
        inbound.scrap_deduction = sum((money(i.scrap_deduction) for i in inbound.items), money(0))

    def _overdue_days(self, inbound: OutsourcingQcInbound) -> int:
        """实际回厂日相对预计回厂日的逾期天数。"""
        if not inbound.expected_return_date:
            return 0
        actual = inbound.actual_return_date or date.today()
        delta = (actual - inbound.expected_return_date).days
        return max(delta, 0)

    def _check_result(self, inspect_result: Optional[str]) -> None:
        """校验检验结果。"""
        if inspect_result and inspect_result not in QC_RESULTS:
            raise HTTPException(status_code=400, detail="无效的检验结果")
