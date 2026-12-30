# -*- coding: utf-8 -*-
"""
工时报表自动生成系统 - 单元测试
"""

import os
from datetime import datetime

import pytest
from sqlalchemy.orm import Session

from app.models import (
    ReportArchive,
    ReportRecipient,
    User,
)
from app.models.report import TimesheetReportTemplate as ReportTemplate
from app.models.report import (
    ArchiveStatusEnum,
    DeliveryMethodEnum,
    FrequencyEnum,
    GeneratedByEnum,
    OutputFormatEnum,
    RecipientTypeEnum,
    ReportTypeEnum,
)
from app.services.report_excel_service import ReportExcelService
from app.services.report_service import ReportService

_TEMPLATE_SEQ = 0


def _make_template(name: str, report_type: str, **kwargs) -> ReportTemplate:
    """共享 report_template 表同时要求报表中心的 template_code/template_name。"""
    global _TEMPLATE_SEQ
    _TEMPLATE_SEQ += 1
    payload = {
        "name": name,
        "template_name": name,
        "template_code": f"TS-RPT-{_TEMPLATE_SEQ:03d}",
        "report_type": report_type,
        "output_format": OutputFormatEnum.EXCEL.value,
        "frequency": FrequencyEnum.MONTHLY.value,
        "enabled": True,
        "created_by": 1,
    }
    payload.update(kwargs)
    return ReportTemplate(**payload)


# ==================== Fixture ====================


@pytest.fixture
def test_template(db: Session):
    """创建测试模板"""
    template = _make_template(
        "测试人员月度工时报表",
        ReportTypeEnum.USER_MONTHLY.value,
        description="测试用模板",
        config={"fields": ["user_name", "total_hours", "work_days"], "filters": {}},
    )
    db.add(template)
    db.commit()
    db.refresh(template)
    return template


# ==================== 数据模型测试 (3个) ====================


def test_create_report_template(db: Session):
    """测试创建报表模板"""
    template = _make_template("人员工时报表", ReportTypeEnum.USER_MONTHLY.value)
    db.add(template)
    db.commit()

    assert template.id is not None
    assert template.name == "人员工时报表"
    assert template.enabled is True


def test_create_report_archive(db: Session, test_template):
    """测试创建报表归档"""
    archive = ReportArchive(
        template_id=test_template.id,
        report_type=test_template.report_type,
        period="2026-01",
        file_path="/reports/2026/01/test.xlsx",
        file_size=1024000,
        row_count=100,
        generated_by=GeneratedByEnum.SYSTEM.value,
        status=ArchiveStatusEnum.SUCCESS.value,
    )
    db.add(archive)
    db.commit()

    assert archive.id is not None
    assert archive.period == "2026-01"
    assert archive.status == ArchiveStatusEnum.SUCCESS.value


def test_create_report_recipient(db: Session, test_template):
    """测试创建收件人"""
    recipient = ReportRecipient(
        template_id=test_template.id,
        recipient_type=RecipientTypeEnum.USER.value,
        recipient_id=1,
        delivery_method=DeliveryMethodEnum.EMAIL.value,
        enabled=True,
    )
    db.add(recipient)
    db.commit()

    assert recipient.id is not None
    assert recipient.template_id == test_template.id


# ==================== ReportService 测试 (10个) ====================


def test_get_active_monthly_templates(db: Session, test_template):
    """测试获取启用的月度模板"""
    templates = ReportService.get_active_monthly_templates(db)

    assert len(templates) > 0
    assert all(t.enabled for t in templates)
    assert all(t.frequency == FrequencyEnum.MONTHLY.value for t in templates)


def test_get_last_month_period():
    """测试获取上月周期"""
    period = ReportService.get_last_month_period()

    assert len(period) == 7  # 格式: YYYY-MM
    assert period.count("-") == 1


def test_generate_user_monthly_report(db: Session, test_template):
    """测试生成人员月度报表"""
    data = ReportService.generate_report(db=db, template_id=test_template.id, period="2026-01")

    assert "summary" in data
    assert "detail" in data
    assert data["year"] == 2026
    assert data["month"] == 1


def test_generate_dept_monthly_report(db: Session):
    """测试生成部门月度报表"""
    template = _make_template("部门工时报表", ReportTypeEnum.DEPT_MONTHLY.value)
    db.add(template)
    db.commit()

    data = ReportService.generate_report(db=db, template_id=template.id, period="2026-01")

    assert "summary" in data
    assert isinstance(data["summary"], list)


def test_generate_project_monthly_report(db: Session):
    """测试生成项目月度报表"""
    template = _make_template("项目工时报表", ReportTypeEnum.PROJECT_MONTHLY.value)
    db.add(template)
    db.commit()

    data = ReportService.generate_report(db=db, template_id=template.id, period="2026-01")

    assert "summary" in data


def test_generate_company_monthly_report(db: Session):
    """测试生成公司整体报表"""
    template = _make_template("公司整体工时报表", ReportTypeEnum.COMPANY_MONTHLY.value)
    db.add(template)
    db.commit()

    data = ReportService.generate_report(db=db, template_id=template.id, period="2026-01")

    assert "summary" in data
    if data["summary"]:
        assert "total_users" in data["summary"][0]
        assert "total_hours" in data["summary"][0]


def test_generate_overtime_monthly_report(db: Session):
    """测试生成加班统计报表"""
    template = _make_template("加班统计报表", ReportTypeEnum.OVERTIME_MONTHLY.value)
    db.add(template)
    db.commit()

    data = ReportService.generate_report(db=db, template_id=template.id, period="2026-01")

    assert "summary" in data


def test_archive_report(db: Session, test_template):
    """测试归档报表"""
    archive = ReportService.archive_report(
        db=db,
        template_id=test_template.id,
        period="2026-01",
        file_path="/reports/2026/01/test.xlsx",
        file_size=1024000,
        row_count=50,
        generated_by=GeneratedByEnum.SYSTEM.value,
        status=ArchiveStatusEnum.SUCCESS.value,
    )

    assert archive.id is not None
    assert archive.template_id == test_template.id
    assert archive.period == "2026-01"
    assert archive.status == ArchiveStatusEnum.SUCCESS.value
    assert archive.download_count == 0


def test_increment_download_count(db: Session, test_template):
    """测试增加下载次数"""
    archive = ReportService.archive_report(
        db=db,
        template_id=test_template.id,
        period="2026-01",
        file_path="/reports/test.xlsx",
        file_size=1024,
        row_count=10,
        generated_by=GeneratedByEnum.SYSTEM.value,
    )

    initial_count = archive.download_count

    ReportService.increment_download_count(db, archive.id)

    db.refresh(archive)
    assert archive.download_count == initial_count + 1


def test_generate_report_with_invalid_template(db: Session):
    """测试使用无效模板生成报表"""
    with pytest.raises(ValueError, match="报表模板不存在"):
        ReportService.generate_report(db=db, template_id=99999, period="2026-01")


# ==================== Excel 导出测试 (5个) ====================


def test_export_to_excel_basic(tmp_path):
    """测试基本 Excel 导出"""
    try:
        from openpyxl import load_workbook
    except ImportError:
        pytest.skip("openpyxl 未安装")

    data = {
        "period": "2026-01",
        "year": 2026,
        "month": 1,
        "summary": [
            {"user_name": "张三", "department": "研发部", "total_hours": 160.0, "work_days": 20}
        ],
        "detail": [],
    }

    output_dir = str(tmp_path)
    file_path = ReportExcelService.export_to_excel(
        data=data, template_name="测试报表", output_dir=output_dir
    )

    assert os.path.exists(file_path)
    assert file_path.endswith(".xlsx")

    # 验证文件可以打开
    wb = load_workbook(file_path)
    assert "总览" in wb.sheetnames


def test_export_with_detail_sheet(tmp_path):
    """测试包含明细的 Excel 导出"""
    try:
        from openpyxl import load_workbook
    except ImportError:
        pytest.skip("openpyxl 未安装")

    data = {
        "period": "2026-01",
        "year": 2026,
        "month": 1,
        "summary": [{"user_name": "张三", "total_hours": 160.0}],
        "detail": [{"user_name": "张三", "work_date": "2026-01-10", "hours": 8.0}],
    }

    output_dir = str(tmp_path)
    file_path = ReportExcelService.export_to_excel(
        data=data, template_name="明细报表", output_dir=output_dir
    )

    wb = load_workbook(file_path)
    assert "明细" in wb.sheetnames


def test_export_with_chart_sheet(tmp_path):
    """测试包含图表的 Excel 导出"""
    try:
        from openpyxl import load_workbook
    except ImportError:
        pytest.skip("openpyxl 未安装")

    data = {
        "period": "2026-01",
        "year": 2026,
        "month": 1,
        "summary": [
            {"user_name": "张三", "total_hours": 160.0},
            {"user_name": "李四", "total_hours": 150.0},
        ],
        "detail": [],
    }

    output_dir = str(tmp_path)
    file_path = ReportExcelService.export_to_excel(
        data=data, template_name="图表报表", output_dir=output_dir
    )

    wb = load_workbook(file_path)
    assert "图表" in wb.sheetnames


def test_translate_header():
    """测试表头翻译"""
    assert ReportExcelService._translate_header("user_name") == "姓名"
    assert ReportExcelService._translate_header("total_hours") == "总工时"
    assert ReportExcelService._translate_header("work_days") == "工作天数"
    assert ReportExcelService._translate_header("unknown") == "unknown"


def test_export_empty_data(tmp_path):
    """测试导出空数据"""
    try:
        from openpyxl import load_workbook
    except ImportError:
        pytest.skip("openpyxl 未安装")

    data = {"period": "2026-01", "year": 2026, "month": 1, "summary": [], "detail": []}

    output_dir = str(tmp_path)
    file_path = ReportExcelService.export_to_excel(
        data=data, template_name="空报表", output_dir=output_dir
    )

    assert os.path.exists(file_path)


# ==================== 定时任务测试 (2个) ====================


def test_monthly_report_generation_task(db: Session):
    """测试月度报表生成任务"""
    from app.utils.scheduled_tasks.report_tasks import monthly_report_generation_task

    # 创建一个启用的模板
    template = _make_template("自动生成测试", ReportTypeEnum.USER_MONTHLY.value)
    db.add(template)
    db.commit()

    result = monthly_report_generation_task()

    assert "success" in result
    assert "template_count" in result
    assert result["success"] is True


def test_send_report_to_recipients(db: Session, test_template):
    """测试发送报表给收件人"""
    from app.utils.scheduled_tasks.report_tasks import send_report_to_recipients

    # 创建收件人
    recipient = ReportRecipient(
        template_id=test_template.id,
        recipient_type=RecipientTypeEnum.USER.value,
        recipient_id=1,
        delivery_method=DeliveryMethodEnum.EMAIL.value,
        enabled=True,
    )
    db.add(recipient)
    db.commit()

    # 创建归档
    archive = ReportArchive(
        template_id=test_template.id,
        report_type=test_template.report_type,
        period="2026-01",
        file_path="/reports/test.xlsx",
        file_size=1024,
        row_count=10,
        generated_by=GeneratedByEnum.SYSTEM.value,
        status=ArchiveStatusEnum.SUCCESS.value,
    )
    db.add(archive)
    db.commit()

    # 测试发送（实际不会真的发送，只是日志）
    send_report_to_recipients(db, archive)

    # 没有异常即通过


# ==================== 总结 ====================

"""
单元测试总结：
- 数据模型测试: 3个
- ReportService 测试: 10个
- Excel 导出测试: 5个
- 定时任务测试: 2个

总计: 20个单元测试

覆盖范围：
✅ 数据模型创建
✅ 报表数据生成（5种类型）
✅ 报表归档
✅ Excel 导出（总览、明细、图表）
✅ 定时任务执行
✅ 收件人管理
"""
