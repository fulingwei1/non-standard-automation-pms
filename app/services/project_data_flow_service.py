# -*- coding: utf-8 -*-
"""
项目数据流通服务

提供项目→生产/采购/交付/售后的数据自动关联功能
实现项目全生命周期的数据流转
"""

import logging
from calendar import monthrange
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


class ProjectDataFlowService:
    """项目数据流通服务"""
    
    def __init__(self, db: Session):
        self.db = db
    
    # ==================== 项目→生产 ====================
    
    def create_work_orders_from_wbs(self, project_id: int) -> Dict[str, Any]:
        """从项目 WBS 任务自动生成生产工单"""
        from app.models.project import Project
        from app.models.production import WorkOrder
        
        project = self.db.query(Project).filter(Project.id == project_id).first()
        if not project:
            return {"error": "项目不存在"}

        from app.services.project_final_acceptance_guard import (
            assert_can_create_work_order,
            is_project_finally_accepted,
        )

        if is_project_finally_accepted(self.db, project):
            # WBS 生成均为常规生产工单，终验后一律拦截
            from fastapi import HTTPException

            try:
                assert_can_create_work_order(self.db, project, task_type="ASSEMBLY")
            except HTTPException as exc:
                return {"error": exc.detail}

        # 查询项目 WBS 中会进入生产执行的任务
        from app.models.progress import Task

        tasks = self.db.query(Task).filter(
            Task.project_id == project_id,
            Task.stage.in_(["S4", "S5"]),
        ).all()
        
        created_orders = []
        skipped = 0
        
        for task in tasks:
            task_code = task.task_code or str(task.id)
            wo_no = f"WO-{project.project_code}-{task_code}"

            # 检查是否已有工单
            existing = self.db.query(WorkOrder).filter(
                WorkOrder.project_id == project_id,
                WorkOrder.work_order_no == wo_no,
            ).first()
            
            if existing:
                skipped += 1
                continue
            
            work_order = WorkOrder(
                work_order_no=wo_no,
                project_id=project_id,
                task_name=task.task_name or task_code,
                task_type=_work_order_type_for_stage(task.stage),
                plan_start_date=task.plan_start,
                plan_end_date=task.plan_end,
                status="PENDING",
            )
            
            self.db.add(work_order)
            created_orders.append(wo_no)
        
        self.db.commit()
        
        logger.info(f"项目 {project_id}: 从 WBS 生成 {len(created_orders)} 个工单，跳过 {skipped} 个已存在")
        
        return {
            "project_id": project_id,
            "created_count": len(created_orders),
            "skipped_count": skipped,
            "created_orders": created_orders,
        }
    
    # ==================== 项目→采购 ====================
    
    def create_purchase_requests_from_bom(self, project_id: int, group_by: str = "supplier") -> Dict[str, Any]:
        """从项目 BOM 自动生成采购申请"""
        from app.models.material import BomHeader
        from app.models.purchase import PurchaseRequest, PurchaseRequestItem
        from app.models.inventory_tracking import MaterialStock
        
        from app.services.purchase_request_from_bom_service import (
            INACTIVE_REQUEST_STATUSES, generate_request_no, remaining_purchase_items,
        )

        headers = (
            self.db.query(BomHeader)
            .filter(BomHeader.project_id == project_id, BomHeader.status == "RELEASED",
                    BomHeader.is_latest.is_(True))
            .order_by(BomHeader.id).with_for_update().all()
        )
        if not headers:
            return {"error": "项目无已发布的有效 BOM"}
        if len({(b.bom_no, b.machine_id) for b in headers}) != len(headers):
            return {"error": "同一 BOM 存在多个有效版本，请先核对版本"}

        # 每份 BOM 保留独立来源和行号；同一库存不能重复抵扣多台机的需求。
        stock = {}
        requests = []
        material_keys = set()
        items_created = 0
        for bom in headers:
            lines = []
            for item, remaining in remaining_purchase_items(self.db, bom):
                mid = item.material_id
                material_keys.add(mid or item.material_code)
                if mid is not None:
                    if mid not in stock:
                        available = (
                            self.db.query(func.sum(MaterialStock.available_quantity))
                            .filter(MaterialStock.material_id == mid).scalar()
                        )
                        stock[mid] = max(Decimal(0), Decimal(str(available or 0)))
                    used = min(stock[mid], remaining)
                    remaining -= used
                    stock[mid] -= used
                if remaining <= 0:
                    continue
                price = item.unit_price or Decimal(0)
                lines.append(PurchaseRequestItem(
                    bom_item_id=item.id, material_id=mid, material_code=item.material_code,
                    material_name=item.material_name, specification=item.specification,
                    unit=item.unit or "件", quantity=remaining, unit_price=price,
                    amount=remaining * price, required_date=item.required_date,
                ))
            if not lines:
                continue
            pr = PurchaseRequest(
                request_no=generate_request_no(self.db), project_id=project_id, machine_id=bom.machine_id,
                source_type="BOM", source_id=bom.id, request_reason="项目 BOM 自动生成",
                status="DRAFT",total_amount=sum(line.amount for line in lines),
            )
            self.db.add(pr)
            self.db.flush()
            for line in lines:
                line.request_id = pr.id
            self.db.add_all(lines)
            requests.append(pr)
            items_created += len(lines)

        if not requests:
            existing = self.db.query(PurchaseRequest).filter(
                PurchaseRequest.project_id == project_id, PurchaseRequest.source_type == "BOM",
                PurchaseRequest.source_id.in_([bom.id for bom in headers]),
                ~PurchaseRequest.status.in_(INACTIVE_REQUEST_STATUSES),
            ).first()
            return {
                "project_id": project_id, "request_no": existing.request_no if existing else None,
                "request_id": existing.id if existing else None, "total_materials": 0,
                "items_with_net_demand": 0, "skipped_existing": bool(existing),
            }

        self.db.commit()
        return {
            "project_id": project_id, "request_no": requests[0].request_no,
            "request_id": requests[0].id, "request_ids": [r.id for r in requests],
            "total_materials": len(material_keys), "items_with_net_demand": items_created,
        }

    # ==================== 项目→交付 ====================
    
    def create_delivery_schedule_from_project(self, project_id: int, initiator_id: int) -> Dict[str, Any]:
        """从项目里程碑自动生成交付排产计划"""
        from app.models.project import Project
        from app.models.project_delivery import ProjectDeliverySchedule, ProjectDeliveryTask
        
        project = self.db.query(Project).filter(Project.id == project_id).first()
        if not project:
            return {"error": "项目不存在"}

        existing_schedule = self.db.query(ProjectDeliverySchedule).filter(
            ProjectDeliverySchedule.project_id == project_id,
            ProjectDeliverySchedule.is_active.is_(True),
        ).first()
        if existing_schedule:
            return {
                "project_id": project_id,
                "schedule_id": existing_schedule.id,
                "schedule_no": existing_schedule.schedule_no,
                "tasks_created": 0,
                "skipped_existing": True,
            }
        
        # 生成计划编号
        schedule_no = f"PDS-{datetime.now().strftime('%Y')}-{project_id:03d}"
        
        # 创建交付排产计划
        schedule = ProjectDeliverySchedule(
            schedule_no=schedule_no,
            schedule_name=f"{project.project_name} - 交付排产计划",
            project_id=project_id,
            usage_type="INTERNAL",
            initiator_id=initiator_id,
            status="DRAFT",
            is_active=True,
        )
        
        self.db.add(schedule)
        self.db.flush()
        
        # 从项目里程碑生成交付任务
        from app.models.project import ProjectMilestone
        
        milestones = self.db.query(ProjectMilestone).filter(
            ProjectMilestone.project_id == project_id
        ).order_by(ProjectMilestone.planned_date).all()
        
        tasks_created = 0
        for i, ms in enumerate(milestones):
            if not ms.planned_date:
                continue
            task = ProjectDeliveryTask(
                schedule_id=schedule.id,
                task_no=f"T{i+1:03d}",
                task_type="PRODUCTION",
                task_name=ms.milestone_name or ms.milestone_code or f"里程碑 {ms.id}",
                planned_start=ms.planned_date,
                planned_end=ms.planned_date,
                status="PENDING",
            )
            self.db.add(task)
            tasks_created += 1
        
        self.db.commit()
        
        logger.info(f"项目 {project_id}: 从里程碑生成交付计划 {schedule_no}，{tasks_created} 个任务")
        
        return {
            "project_id": project_id,
            "schedule_id": schedule.id,
            "schedule_no": schedule_no,
            "tasks_created": tasks_created,
        }
    
    # ==================== 交付→售后 ====================
    
    def transfer_to_after_sales(self, project_id: int, *, commit: bool = True) -> Dict[str, Any]:
        """项目验收后转入售后服务"""
        from app.models.project import Machine, Project
        from app.models.after_sales import AfterSalesMaintenance, AfterSalesWarranty
        
        project = self.db.query(Project).filter(Project.id == project_id).first()
        if not project:
            return {"error": "项目不存在"}
        
        from app.models.acceptance import AcceptanceOrder

        final = (
            self.db.query(AcceptanceOrder)
            .filter(
                AcceptanceOrder.project_id == project_id,
                AcceptanceOrder.acceptance_type == "FINAL",
                AcceptanceOrder.status == "COMPLETED",
                AcceptanceOrder.overall_result == "PASSED",
            )
            .order_by(AcceptanceOrder.actual_end_date.desc(), AcceptanceOrder.id.desc())
            .first()
        )
        if not final:
            return {"error": "终验收尚未通过，不能移交售后"}

        existing_regular = self.db.query(AfterSalesMaintenance).filter(
            AfterSalesMaintenance.project_id == project_id,
            AfterSalesMaintenance.maintenance_type == "REGULAR",
        ).all()
        existing_contents = {item.maintenance_content for item in existing_regular}

        handover_start = (
            project.warranty_start_date
            or (final.actual_end_date.date() if final.actual_end_date else None)
            or project.actual_end_date
        )
        if not handover_start:
            return {"error": "缺少质保起算日期或实际终验日期"}
        warranty_months = project.warranty_period_months or 12
        warranty_end = project.warranty_end_date or _add_months(handover_start, warranty_months)

        existing_warranty = self.db.query(AfterSalesWarranty).filter(
            AfterSalesWarranty.project_id == project_id,
            AfterSalesWarranty.status == "ACTIVE",
        ).first()
        warranty_created = False
        if existing_warranty:
            warranty = existing_warranty
            handover_start = warranty.warranty_start or handover_start
        else:
            warranty_no_base = f"WAR-{project_id}-{handover_start.strftime('%Y%m%d')}"
            warranty_no_count = self.db.query(AfterSalesWarranty).filter(
                AfterSalesWarranty.warranty_no.like(f"{warranty_no_base}%")
            ).count()
            warranty_no = (
                warranty_no_base
                if warranty_no_count == 0
                else f"{warranty_no_base}-{warranty_no_count + 1}"
            )
            warranty = AfterSalesWarranty(
                project_id=project_id,
                customer_id=project.customer_id,
                warranty_no=warranty_no,
                warranty_type="STANDARD",
                warranty_start=handover_start,
                warranty_end=warranty_end,
                warranty_months=warranty_months,
                scope="终验收通过自动移交售后",
                status="ACTIVE",
            )
            self.db.add(warranty)
            self.db.flush()
            warranty_created = True

        project_backfilled = False
        if not project.warranty_period_months:
            project.warranty_period_months = warranty.warranty_months or warranty_months
            project_backfilled = True
        if not project.warranty_start_date:
            project.warranty_start_date = warranty.warranty_start or handover_start
            project_backfilled = True
        if not project.warranty_end_date:
            project.warranty_end_date = warranty.warranty_end or warranty_end
            project_backfilled = True
        if project_backfilled:
            self.db.add(project)

        machines_backfilled = 0
        machines = self.db.query(Machine).filter(Machine.project_id == project_id).all()
        warranty_text = (
            f"{project.warranty_start_date.isoformat()} ~ "
            f"{project.warranty_end_date.isoformat()}（{project.warranty_period_months}个月）"
            if project.warranty_start_date and project.warranty_end_date
            else None
        )
        for machine in machines:
            changed = False
            if warranty_text and not machine.warranty:
                machine.warranty = warranty_text
                changed = True
            if project.customer_id and not machine.customer_id:
                machine.customer_id = project.customer_id
                changed = True
            if changed:
                self.db.add(machine)
                machines_backfilled += 1

        maintenance_plan = [
            (1, "1 个月保养", "交付后 1 个月定期保养"),
            (3, "3 个月保养", "交付后 3 个月定期保养"),
            (6, "6 个月保养", "交付后 6 个月定期保养"),
            (12, "12 个月保养", "交付后 12 个月定期保养（质保期内）"),
        ]

        maintenance_records = []
        skipped_existing = 0

        for months, label, content in maintenance_plan:
            if content in existing_contents:
                skipped_existing += 1
                continue

            maintenance = AfterSalesMaintenance(
                project_id=project_id,
                customer_id=project.customer_id,
                maintenance_type="REGULAR",
                maintenance_content=content,
                scheduled_date=_add_months(handover_start, months),
                status="SCHEDULED",
            )
            self.db.add(maintenance)
            maintenance_records.append(label)

        if maintenance_records or warranty_created or project_backfilled or machines_backfilled:
            if commit:
                self.db.commit()
            else:
                self.db.flush()
        
        logger.info(
            "项目 %s: 已转入售后，质保%s，创建 %s 个保养计划，回填 %s 台机台",
            project_id,
            "已创建" if warranty_created else "已存在",
            len(maintenance_records),
            machines_backfilled,
        )
        
        return {
            "project_id": project_id,
            "warranty_created": warranty_created,
            "warranty_id": warranty.id,
            "warranty_no": warranty.warranty_no,
            "warranty_start": warranty.warranty_start.isoformat() if warranty.warranty_start else None,
            "warranty_end": warranty.warranty_end.isoformat() if warranty.warranty_end else None,
            "machines_backfilled": machines_backfilled,
            "maintenance_created": len(maintenance_records),
            "maintenance_records": maintenance_records,
            "skipped_existing": skipped_existing,
        }
    
    # ==================== 项目全链路状态 ====================
    
    def get_project_full_status(self, project_id: int) -> Dict[str, Any]:
        """获取项目全链路状态（生产+采购+交付+售后）"""
        from app.services.views.project_production_view import get_project_production_overview
        from app.services.views.project_procurement_view import get_project_procurement_overview
        from app.services.views.project_delivery_view import get_project_delivery_overview
        from app.services.views.project_after_sales_view import get_project_after_sales_overview
        
        return {
            "project_id": project_id,
            "production": get_project_production_overview(self.db, project_id),
            "procurement": get_project_procurement_overview(self.db, project_id),
            "delivery": get_project_delivery_overview(self.db, project_id),
            "after_sales": get_project_after_sales_overview(self.db, project_id),
        }


def get_project_data_flow_service(db: Session) -> ProjectDataFlowService:
    """获取项目数据流通服务"""
    return ProjectDataFlowService(db)


def _work_order_type_for_stage(stage: Optional[str]) -> str:
    """把项目 WBS 阶段映射为生产工单类型"""
    return {
        "S4": "PRODUCTION",
        "S5": "ASSEMBLY",
    }.get(stage or "", "OTHER")


def _add_months(value: date, months: int) -> date:
    """按自然月推算计划日期，自动处理月末天数"""
    month_index = value.month - 1 + months
    year = value.year + month_index // 12
    month = month_index % 12 + 1
    day = min(value.day, monthrange(year, month)[1])
    return date(year, month, day)
