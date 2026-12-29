# -*- coding: utf-8 -*-
"""外协对账服务：生成、锁定与 CSV 行。"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session, selectinload

from app.common.pagination import PaginationParams
from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.models.outsourcing import OutsourcingOrder
from app.models.outsourcing_closed_loop import (
    OutsourcingQcInbound,
    OutsourcingReconciliation,
    OutsourcingReconciliationItem,
)
from app.models.user import User
from app.schemas.outsourcing_closed_loop import ReconciliationCreate, ReconciliationGenerate
from app.services.outsourcing_closed_loop.codes import generate_statement_no
from app.services.outsourcing_closed_loop.constants import QC_POSTED_STATUSES, RECON_LOCKED
from app.services.outsourcing_closed_loop.decimal_utils import calc_tax, calc_total, money
from app.services.outsourcing_closed_loop.query_utils import apply_tenant, tenant_id_of


class ReconciliationService:
    """对账单业务。"""

    def __init__(self, db: Session):
        self.db = db

    def list_statements(
        self,
        user: User,
        pagination: PaginationParams,
        keyword: Optional[str] = None,
        vendor_id: Optional[int] = None,
        project_id: Optional[int] = None,
        recon_status: Optional[str] = None,
    ) -> Dict[str, Any]:
        """分页列出对账单。"""
        query = apply_tenant(
            self.db.query(OutsourcingReconciliation), OutsourcingReconciliation, user
        )
        query = apply_keyword_filter(
            query, OutsourcingReconciliation, keyword, ["statement_no", "remark"]
        )
        if vendor_id:
            query = query.filter(OutsourcingReconciliation.vendor_id == vendor_id)
        if project_id:
            query = query.filter(OutsourcingReconciliation.project_id == project_id)
        if recon_status:
            query = query.filter(OutsourcingReconciliation.status == recon_status)
        total = query.count()
        rows = apply_pagination(
            query.options(selectinload(OutsourcingReconciliation.items)).order_by(
                OutsourcingReconciliation.id.desc()
            ),
            pagination.offset,
            pagination.limit,
        ).all()
        return pagination.to_response(rows, total)

    def get_statement(self, statement_id: int, user: User) -> OutsourcingReconciliation:
        """获取对账单详情。"""
        query = apply_tenant(
            self.db.query(OutsourcingReconciliation).options(
                selectinload(OutsourcingReconciliation.items)
            ),
            OutsourcingReconciliation,
            user,
        )
        row = query.filter(OutsourcingReconciliation.id == statement_id).first()
        if not row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="对账单不存在")
        return row

    def create_statement(
        self, data: ReconciliationCreate, user: User
    ) -> OutsourcingReconciliation:
        """手工创建对账单。"""
        statement = self._new_header(
            user,
            vendor_id=data.vendor_id,
            project_id=data.project_id,
            period_start=data.period_start,
            period_end=data.period_end,
            process_fee=data.process_fee,
            defect_deduction=data.defect_deduction,
            rush_fee=data.rush_fee,
            tax_rate=data.tax_rate,
            remark=data.remark,
        )
        self.db.add(statement)
        self.db.commit()
        return self.get_statement(statement.id, user)

    def generate(self, data: ReconciliationGenerate, user: User) -> OutsourcingReconciliation:
        """按供应商+账期或项目汇总生成对账单。"""
        if not data.vendor_id and not data.project_id:
            raise HTTPException(status_code=400, detail="请指定供应商或项目")
        if data.period_end < data.period_start:
            raise HTTPException(status_code=400, detail="账期结束不能早于开始")
        vendor_id = data.vendor_id or self._vendor_from_project(data.project_id, user)
        orders = self._orders_in_period(user, vendor_id, data.project_id, data)
        inbounds = self._inbounds_in_period(user, vendor_id, data.project_id, data)
        statement = self._new_header(
            user,
            vendor_id=vendor_id,
            project_id=data.project_id,
            period_start=data.period_start,
            period_end=data.period_end,
            process_fee=0,
            defect_deduction=0,
            rush_fee=data.rush_fee,
            tax_rate=data.tax_rate,
            remark=data.remark,
        )
        self.db.add(statement)
        self.db.flush()
        self._fill_items(statement, orders, inbounds, data.rush_fee, user)
        self._recalc_header(statement)
        self.db.commit()
        return self.get_statement(statement.id, user)

    def confirm_statement(self, statement_id: int, user: User) -> OutsourcingReconciliation:
        """确认对账并锁定金额。"""
        statement = self.get_statement(statement_id, user)
        if statement.status == RECON_LOCKED:
            raise HTTPException(status_code=400, detail="对账单已锁定")
        now = datetime.now()
        statement.status = RECON_LOCKED
        statement.locked_at = now
        statement.confirmed_by = user.id
        statement.confirmed_at = now
        self.db.commit()
        return self.get_statement(statement.id, user)

    def csv_rows(self, statement_id: int, user: User) -> List[List[Any]]:
        """生成 CSV 行（含表头）。"""
        statement = self.get_statement(statement_id, user)
        rows: List[List[Any]] = [
            [
                "statement_no",
                "vendor_id",
                "project_id",
                "period_start",
                "period_end",
                "description",
                "process_fee",
                "defect_deduction",
                "rush_fee",
                "tax_amount",
                "line_total",
            ]
        ]
        for item in statement.items:
            rows.append(
                [
                    statement.statement_no,
                    statement.vendor_id,
                    statement.project_id or "",
                    str(statement.period_start),
                    str(statement.period_end),
                    item.description or "",
                    str(money(item.process_fee)),
                    str(money(item.defect_deduction)),
                    str(money(item.rush_fee)),
                    str(money(item.tax_amount)),
                    str(money(item.line_total)),
                ]
            )
        rows.append(
            [
                statement.statement_no,
                statement.vendor_id,
                statement.project_id or "",
                str(statement.period_start),
                str(statement.period_end),
                "TOTAL",
                str(money(statement.process_fee)),
                str(money(statement.defect_deduction)),
                str(money(statement.rush_fee)),
                str(money(statement.tax_amount)),
                str(money(statement.total_amount)),
            ]
        )
        return rows

    def _new_header(self, user: User, **kwargs: Any) -> OutsourcingReconciliation:
        """构造对账单头并计算税额合计。"""
        process_fee = money(kwargs["process_fee"])
        defect = money(kwargs["defect_deduction"])
        rush = money(kwargs["rush_fee"])
        tax_rate = money(kwargs["tax_rate"])
        taxable = money(process_fee + rush - defect)
        tax_amount = calc_tax(taxable, tax_rate)
        return OutsourcingReconciliation(
            tenant_id=tenant_id_of(user),
            statement_no=generate_statement_no(self.db),
            vendor_id=kwargs["vendor_id"],
            project_id=kwargs["project_id"],
            period_start=kwargs["period_start"],
            period_end=kwargs["period_end"],
            process_fee=process_fee,
            defect_deduction=defect,
            rush_fee=rush,
            tax_rate=tax_rate,
            tax_amount=tax_amount,
            total_amount=calc_total(process_fee, rush, defect, tax_amount),
            status="DRAFT",
            remark=kwargs.get("remark"),
            created_by=user.id,
        )

    def _fill_items(
        self,
        statement: OutsourcingReconciliation,
        orders: List[OutsourcingOrder],
        inbounds: List[OutsourcingQcInbound],
        rush_fee: Any,
        user: User,
    ) -> None:
        """按订单与质检入库写入对账明细。"""
        inbound_by_order: Dict[int, List[OutsourcingQcInbound]] = {}
        for inbound in inbounds:
            inbound_by_order.setdefault(inbound.order_id, []).append(inbound)
        rush_left = money(rush_fee)
        for order in orders:
            related = inbound_by_order.pop(order.id, [])
            defect = sum((money(i.scrap_deduction) for i in related), money(0))
            process_fee = money(order.total_amount)
            line_rush = rush_left
            rush_left = money(0)
            tax_amount = calc_tax(process_fee + line_rush - defect, statement.tax_rate)
            statement.items.append(
                OutsourcingReconciliationItem(
                    tenant_id=tenant_id_of(user),
                    order_id=order.id,
                    inbound_id=related[0].id if related else None,
                    description=f"订单 {order.order_no}",
                    process_fee=process_fee,
                    defect_deduction=defect,
                    rush_fee=line_rush,
                    tax_amount=tax_amount,
                    line_total=calc_total(process_fee, line_rush, defect, tax_amount),
                )
            )
        self._append_orphan_inbounds(statement, inbound_by_order, user)

    def _append_orphan_inbounds(
        self,
        statement: OutsourcingReconciliation,
        inbound_by_order: Dict[int, List[OutsourcingQcInbound]],
        user: User,
    ) -> None:
        """账期内无对应订单行的质检扣款单独入账。"""
        for order_id, related in inbound_by_order.items():
            defect = sum((money(i.scrap_deduction) for i in related), money(0))
            tax_amount = calc_tax(money(0) - defect, statement.tax_rate)
            statement.items.append(
                OutsourcingReconciliationItem(
                    tenant_id=tenant_id_of(user),
                    order_id=order_id,
                    inbound_id=related[0].id,
                    description=f"质检扣款 {related[0].inbound_no}",
                    process_fee=money(0),
                    defect_deduction=defect,
                    rush_fee=money(0),
                    tax_amount=tax_amount,
                    line_total=calc_total(0, 0, defect, tax_amount),
                )
            )

    def _recalc_header(self, statement: OutsourcingReconciliation) -> None:
        """按明细重算头表金额。LOCKED 前调用。"""
        statement.process_fee = sum((money(i.process_fee) for i in statement.items), money(0))
        statement.defect_deduction = sum(
            (money(i.defect_deduction) for i in statement.items), money(0)
        )
        statement.rush_fee = sum((money(i.rush_fee) for i in statement.items), money(0))
        taxable = money(statement.process_fee + statement.rush_fee - statement.defect_deduction)
        statement.tax_amount = calc_tax(taxable, statement.tax_rate)
        statement.total_amount = calc_total(
            statement.process_fee,
            statement.rush_fee,
            statement.defect_deduction,
            statement.tax_amount,
        )

    def _orders_in_period(
        self, user: User, vendor_id: int, project_id: Optional[int], data: ReconciliationGenerate
    ) -> List[OutsourcingOrder]:
        """账期内的外协订单。"""
        query = self.db.query(OutsourcingOrder).filter(OutsourcingOrder.vendor_id == vendor_id)
        if getattr(user, "tenant_id", None) is not None:
            query = query.filter(OutsourcingOrder.tenant_id == user.tenant_id)
        if project_id:
            query = query.filter(OutsourcingOrder.project_id == project_id)
        query = query.filter(OutsourcingOrder.order_date >= data.period_start)
        query = query.filter(OutsourcingOrder.order_date <= data.period_end)
        return query.order_by(OutsourcingOrder.id).all()

    def _inbounds_in_period(
        self, user: User, vendor_id: int, project_id: Optional[int], data: ReconciliationGenerate
    ) -> List[OutsourcingQcInbound]:
        """账期内已确认的质检入库。"""
        query = apply_tenant(self.db.query(OutsourcingQcInbound), OutsourcingQcInbound, user)
        query = query.filter(OutsourcingQcInbound.vendor_id == vendor_id)
        query = query.filter(OutsourcingQcInbound.status.in_(QC_POSTED_STATUSES))
        if project_id:
            query = query.filter(OutsourcingQcInbound.project_id == project_id)
        query = query.filter(OutsourcingQcInbound.actual_return_date >= data.period_start)
        query = query.filter(OutsourcingQcInbound.actual_return_date <= data.period_end)
        return query.all()

    def _vendor_from_project(self, project_id: Optional[int], user: User) -> int:
        """仅按项目生成时，从该项目外协订单推断供应商。"""
        query = self.db.query(OutsourcingOrder).filter(OutsourcingOrder.project_id == project_id)
        if getattr(user, "tenant_id", None) is not None:
            query = query.filter(OutsourcingOrder.tenant_id == user.tenant_id)
        order = query.order_by(OutsourcingOrder.id.desc()).first()
        if not order:
            raise HTTPException(status_code=400, detail="该项目没有外协订单，无法推断供应商")
        return order.vendor_id
