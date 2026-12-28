# -*- coding: utf-8 -*-
"""
工时记录服务
提供工时记录的基本CRUD操作
"""

from datetime import date
from typing import List, Optional, Dict, Any

from sqlalchemy.orm import Session

from app.models.timesheet import Timesheet
from app.models.user import User
from app.schemas.timesheet import TimesheetCreate, TimesheetUpdate, TimesheetResponse


def validate_day(db, user, day, hours, exclude=None):
    from fastapi import HTTPException
    from sqlalchemy import func
    from app.services.payroll_cost.locking import ensure_open

    if not day or hours is None:
        raise HTTPException(422, "须填写工时日期和时长")
    ensure_open(db, user.tenant_id, day)
    db.query(User.id).filter_by(id=user.id).with_for_update().first()
    q = db.query(func.sum(Timesheet.hours)).filter(
        Timesheet.user_id == user.id,
        Timesheet.work_date == day,
        Timesheet.status.notin_(["CANCELLED", "REJECTED"]),
    )
    if exclude:
        q = q.filter(Timesheet.id != exclude)
    if (q.scalar() or 0) + hours > 24:
        raise HTTPException(422, "当日工时累计超过 24 小时，请核对重复报工")


def new_record(db, current_user, row):
    from fastapi import HTTPException
    from app.models.project import Project
    from app.models.rd_project import RdProject
    from uuid import uuid4

    if (
        sum(bool(k) for k in (row.project_id, row.rd_project_id, row.other_category))
        > 1
    ):
        raise HTTPException(422, "请选择唯一的项目、研发或其他费用归属")
    if (row.work_type == "LEAVE") != (row.other_category == "LEAVE") and (
        row.project_id or row.rd_project_id or row.other_category
    ):
        raise HTTPException(422, "带薪假期须归入假期，不能直接归入交付或研发")
    title = None
    code = None
    if row.project_id or row.rd_project_id:
        model = Project if row.project_id else RdProject
        p = db.query(model).filter_by(id=row.project_id or row.rd_project_id).first()
        if (
            not p
            or p.tenant_id != current_user.tenant_id
            and not (current_user.is_superuser and p.tenant_id is None)
        ):
            raise HTTPException(404, "项目不存在或不属于当前公司")
        title = p.project_name
        code = p.project_code if row.project_id else p.project_no
    validate_day(db, current_user, row.work_date, row.work_hours)
    from app.services.payroll_cost.links import attach

    record = Timesheet(
        tenant_id=current_user.tenant_id,
        timesheet_no="TS-" + uuid4().hex,
        user_id=current_user.id,
        user_name=current_user.real_name or current_user.username,
        project_id=row.project_id,
        rd_project_id=row.rd_project_id,
        project_code=code,
        project_name=title,
        task_id=row.task_id,
        task_name=row.other_category,
        work_date=row.work_date,
        hours=row.work_hours,
        overtime_type=row.work_type,
        work_content=row.description,
        status="DRAFT",
        created_by=current_user.id,
    )
    return attach(db, record, row)


def response(db, row):
    from app.services.payroll_cost.links import fields, for_rows

    link = for_rows(db, [row], row.tenant_id).get(row.id)
    return TimesheetResponse.model_validate(row).model_copy(update=fields(link))


class TimesheetRecordsService:
    """工时记录服务"""

    def __init__(self, db: Session):
        self.db = db

    def list_timesheets(
        self,
        current_user: User,
        offset: int = 0,
        limit: int = 100,
        user_id: Optional[int] = None,
        project_id: Optional[int] = None,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        status: Optional[str] = None,
    ) -> tuple[List[Timesheet], int]:
        """
        获取工时记录列表（带分页和筛选）

        Args:
            current_user: 当前用户
            offset: 偏移量
            limit: 限制数量
            user_id: 用户ID筛选
            project_id: 项目ID筛选
            start_date: 开始日期筛选
            end_date: 结束日期筛选
            status: 状态筛选

        Returns:
            (工时记录列表, 总数)
        """
        # 构建查询
        query = self.db.query(Timesheet)

        # 权限控制：普通用户只能查看自己的工时
        if not current_user.is_superuser:
            query = query.filter(Timesheet.user_id == current_user.id)

        # 应用筛选条件
        if user_id:
            query = query.filter(Timesheet.user_id == user_id)
        if project_id:
            query = query.filter(Timesheet.project_id == project_id)
        if start_date:
            query = query.filter(Timesheet.work_date >= start_date)
        if end_date:
            query = query.filter(Timesheet.work_date <= end_date)
        if status:
            query = query.filter(Timesheet.status == status)

        # 获取总数
        total = query.count()

        # 应用分页
        timesheets = query.offset(offset).limit(limit).all()

        from app.services.payroll_cost.links import fields, for_rows

        links = for_rows(self.db, timesheets, current_user.tenant_id)
        return [
            TimesheetResponse.model_validate(t).model_copy(
                update=fields(links.get(t.id))
            )
            for t in timesheets
        ], total

    def create_timesheet(
        self, timesheet_in: TimesheetCreate, current_user: User
    ) -> TimesheetResponse:
        """
        创建工时记录

        Args:
            timesheet_in: 工时创建数据
            current_user: 当前用户

        Returns:
            创建的工时记录
        """
        timesheet = new_record(self.db, current_user, timesheet_in)
        self.db.add(timesheet)
        self.db.commit()
        self.db.refresh(timesheet)

        return response(self.db, timesheet)

    def batch_create_timesheets(
        self, timesheets_data: List[TimesheetCreate], current_user: User
    ) -> Dict[str, Any]:
        """
        批量创建工时记录

        Args:
            timesheets_data: 工时创建数据列表
            current_user: 当前用户

        Returns:
            包含成功和失败统计的结果
        """
        try:
            for item in timesheets_data:
                self.db.add(new_record(self.db, current_user, item))
                self.db.flush()
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return {"success_count": len(timesheets_data), "failed_count": 0, "errors": []}

    def get_timesheet_detail(
        self, timesheet_id: int, current_user: User
    ) -> TimesheetResponse:
        """
        获取工时记录详情

        Args:
            timesheet_id: 工时记录ID
            current_user: 当前用户

        Returns:
            工时记录详情
        """
        timesheet = (
            self.db.query(Timesheet).filter(Timesheet.id == timesheet_id).first()
        )

        if not timesheet:
            raise ValueError("工时记录不存在")

        # 权限检查：只能查看自己的工时或管理员可以查看所有
        if timesheet.user_id != current_user.id and not current_user.is_superuser:
            raise ValueError("无权查看此工时记录")

        return response(self.db, timesheet)

    def update_timesheet(
        self, timesheet_id: int, timesheet_in: TimesheetUpdate, current_user: User
    ) -> TimesheetResponse:
        """
        更新工时记录

        Args:
            timesheet_id: 工时记录ID
            timesheet_in: 工时更新数据
            current_user: 当前用户

        Returns:
            更新后的工时记录
        """
        timesheet = (
            self.db.query(Timesheet).filter(Timesheet.id == timesheet_id).first()
        )

        if not timesheet:
            raise ValueError("工时记录不存在")

        # 权限检查：只能更新自己的工时或管理员可以更新所有
        if timesheet.user_id != current_user.id and not current_user.is_superuser:
            raise ValueError("无权更新此工时记录")

        # 检查状态：已提交或已批准的工时不能直接编辑
        if str(timesheet.status).upper() not in ("DRAFT", "REJECTED"):
            raise ValueError("已提交或已批准的工时记录不能直接编辑")

        # 更新字段
        update_data = timesheet_in.model_dump(exclude_unset=True)
        person = self.db.get(User, timesheet.user_id)
        if not person or person.tenant_id != current_user.tenant_id:
            raise ValueError("无权更新此工时记录")
        validate_day(
            self.db,
            person,
            update_data.get("work_date", timesheet.work_date),
            update_data.get("work_hours", timesheet.hours),
            timesheet.id,
        )
        from app.services.payroll_cost.links import check_edit

        check_edit(
            self.db,
            timesheet,
            update_data.get("work_date", timesheet.work_date),
            update_data.get("work_hours", timesheet.hours),
        )
        if "work_type" in update_data and (
            not update_data["work_type"]
            or (update_data["work_type"] == "LEAVE") != (timesheet.task_name == "LEAVE")
        ):
            raise ValueError("核对工时类型和假期归属")
        field_map = {
            "work_hours": "hours",
            "work_type": "overtime_type",
            "description": "work_content",
            "is_billable": None,
        }
        for field, value in update_data.items():
            model_field = field_map.get(field, field)
            if model_field is None:
                continue
            setattr(timesheet, model_field, value)

        self.db.commit()
        self.db.refresh(timesheet)

        return response(self.db, timesheet)

    def delete_timesheet(self, timesheet_id: int, current_user: User):
        """
        删除工时记录

        Args:
            timesheet_id: 工时记录ID
            current_user: 当前用户
        """
        timesheet = (
            self.db.query(Timesheet).filter(Timesheet.id == timesheet_id).first()
        )

        if not timesheet:
            raise ValueError("工时记录不存在")

        # 权限检查：只能删除自己的工时或管理员可以删除所有
        if timesheet.user_id != current_user.id and not current_user.is_superuser:
            raise ValueError("无权删除此工时记录")

        # 检查状态：已提交或已批准的工时不能删除
        if str(timesheet.status).upper() not in ("DRAFT", "REJECTED"):
            raise ValueError("已提交或已批准的工时记录不能删除")

        self.db.delete(timesheet)
        self.db.commit()
