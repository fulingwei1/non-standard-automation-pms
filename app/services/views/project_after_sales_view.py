# -*- coding: utf-8 -*-
"""项目售后关联视图 - 完整版"""

from datetime import date
from typing import Any, Dict

from sqlalchemy import inspect
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session


def _empty_after_sales_overview() -> Dict[str, Any]:
    return {
        "warranty": {
            "has_warranty": False,
            "warranty_type": None,
            "warranty_end": None,
            "days_remaining": 0,
            "is_expired": True,
        },
        "feedbacks": {"total": 0, "pending": 0, "resolved": 0, "complaints": 0},
        "maintenance": {"total": 0, "scheduled": 0, "completed": 0, "overdue": 0},
        "support_tickets": {"total": 0, "open": 0, "in_progress": 0, "resolved": 0, "urgent": 0},
        "spare_parts": {"total": 0, "in_stock": 0, "low_stock": 0, "out_of_stock": 0},
        "field_services": {
            "total": 0,
            "planned": 0,
            "completed": 0,
            "total_hours": 0,
            "warranty_services": 0,
        },
        "sla": {"total": 0, "response_met_rate": 0, "resolve_met_rate": 0},
        "satisfaction": {"total": 0, "avg_score": 0, "avg_nps": 0},
    }


def get_project_after_sales_overview(db: Session, project_id: int) -> Dict[str, Any]:
    """获取项目售后完整总览"""
    from app.models.after_sales import (
        AfterSalesFeedback,
        AfterSalesMaintenance,
        AfterSalesWarranty,
        AfterSalesSparePart,
        AfterSalesFieldService,
        AfterSalesSLA,
        AfterSalesSatisfaction,
    )
    from app.models.service import ServiceTicket

    required_tables = [
        model.__tablename__
        for model in (
            AfterSalesFeedback,
            AfterSalesMaintenance,
            AfterSalesWarranty,
            AfterSalesSparePart,
            AfterSalesFieldService,
            AfterSalesSLA,
            AfterSalesSatisfaction,
            ServiceTicket,
        )
    ]
    inspector = inspect(db.get_bind())
    if any(not inspector.has_table(table_name) for table_name in required_tables):
        return _empty_after_sales_overview()
    
    # 客户反馈
    try:
        feedbacks = db.query(AfterSalesFeedback).filter(AfterSalesFeedback.project_id == project_id).all()
        
        # 维修保养
        maintenance = db.query(AfterSalesMaintenance).filter(AfterSalesMaintenance.project_id == project_id).all()
        
        # 支持工单：统一走中心 service_tickets
        tickets = db.query(ServiceTicket).filter(ServiceTicket.project_id == project_id).all()
        
        # 质保
        warranties = db.query(AfterSalesWarranty).filter(AfterSalesWarranty.project_id == project_id).all()
        
        # 备件
        spare_parts = db.query(AfterSalesSparePart).filter(AfterSalesSparePart.project_id == project_id).all()
        
        # 现场服务
        field_services = db.query(AfterSalesFieldService).filter(AfterSalesFieldService.project_id == project_id).all()
        
        # SLA
        sla_records = db.query(AfterSalesSLA).filter(AfterSalesSLA.project_id == project_id).all()
        
        # 满意度
        satisfaction = db.query(AfterSalesSatisfaction).filter(AfterSalesSatisfaction.project_id == project_id).all()
    except OperationalError as exc:
        if "no such table" in str(exc).lower():
            db.rollback()
            return _empty_after_sales_overview()
        raise
    
    today = date.today()
    # 按日期判定质保有效性，避免 ACTIVE 但已过期仍显示在保
    active_warranty = next(
        (
            w
            for w in warranties
            if w.status in {"ACTIVE", "EXTENDED"}
            and w.warranty_start
            and w.warranty_end
            and w.warranty_start <= today <= w.warranty_end
        ),
        None,
    )
    if active_warranty is None:
        # 回退：取最近一条有结束日的记录，按日期判断是否过期
        dated = [w for w in warranties if w.warranty_end]
        dated.sort(key=lambda item: item.warranty_end, reverse=True)
        active_warranty = dated[0] if dated else None
    sla_total = len(sla_records)
    sat_total = len(satisfaction)
    warranty_end = active_warranty.warranty_end if active_warranty else None
    is_under_warranty = bool(
        active_warranty
        and active_warranty.status in {"ACTIVE", "EXTENDED"}
        and active_warranty.warranty_start
        and warranty_end
        and active_warranty.warranty_start <= today <= warranty_end
    )
    
    return {
        # 质保状态
        "warranty": {
            "has_warranty": is_under_warranty,
            "warranty_type": active_warranty.warranty_type if active_warranty else None,
            "warranty_end": str(warranty_end) if warranty_end else None,
            "days_remaining": (warranty_end - today).days if warranty_end and is_under_warranty else 0,
            "is_expired": (not is_under_warranty),
        },
        
        # 客户反馈
        "feedbacks": {
            "total": len(feedbacks),
            "pending": sum(1 for f in feedbacks if f.status == "PENDING"),
            "resolved": sum(1 for f in feedbacks if f.status == "RESOLVED"),
            "complaints": sum(1 for f in feedbacks if f.feedback_type == "COMPLAINT"),
        },
        
        # 维修保养
        "maintenance": {
            "total": len(maintenance),
            "scheduled": sum(1 for m in maintenance if m.status == "SCHEDULED"),
            "completed": sum(1 for m in maintenance if m.status == "COMPLETED"),
            "overdue": sum(1 for m in maintenance if m.status == "SCHEDULED" and m.scheduled_date and m.scheduled_date < date.today()),
        },
        
        # 支持工单
        "support_tickets": {
            "total": len(tickets),
            "open": sum(1 for t in tickets if t.status in {"OPEN", "PENDING"}),
            "in_progress": sum(1 for t in tickets if t.status == "IN_PROGRESS"),
            "resolved": sum(1 for t in tickets if t.status == "RESOLVED"),
            "urgent": sum(1 for t in tickets if getattr(t, "urgency", None) == "URGENT"),
        },
        
        # 备件
        "spare_parts": {
            "total": len(spare_parts),
            "in_stock": sum(1 for p in spare_parts if p.status == "IN_STOCK"),
            "low_stock": sum(1 for p in spare_parts if p.quantity <= p.min_stock and p.quantity > 0),
            "out_of_stock": sum(1 for p in spare_parts if p.quantity == 0),
        },
        
        # 现场服务
        "field_services": {
            "total": len(field_services),
            "planned": sum(1 for s in field_services if s.status == "PLANNED"),
            "completed": sum(1 for s in field_services if s.status == "COMPLETED"),
            "total_hours": sum(s.service_hours or 0 for s in field_services),
            "warranty_services": sum(1 for s in field_services if s.is_warranty),
        },
        
        # SLA
        "sla": {
            "total": sla_total,
            "response_met_rate": round(sum(1 for s in sla_records if s.response_met) / sla_total * 100, 1) if sla_total else 0,
            "resolve_met_rate": round(sum(1 for s in sla_records if s.resolve_met) / sla_total * 100, 1) if sla_total else 0,
        },
        
        # 满意度
        "satisfaction": {
            "total": sat_total,
            "avg_score": round(sum(s.overall_score or 0 for s in satisfaction) / sat_total, 1) if sat_total else 0,
            "avg_nps": round(sum(s.nps_score or 0 for s in satisfaction) / sat_total, 1) if sat_total else 0,
        },
    }
