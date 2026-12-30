# -*- coding: utf-8 -*-
"""飞书研发工作台（RDM）只读连接器：离线导入 + 在线 Webhook/API 拉取。"""

from typing import Optional

from app.services.erp_connector.connectors.base import (
    BaseErpConnector,
    Rows,
    date_window,
    extract_rows,
)
from app.services.erp_connector.connectors.transport import HttpSession
from app.services.erp_connector.constants import (
    CONNECTOR_FEISHU_RDM,
    DOC_RD_PROJECT,
    DOCUMENT_TYPES,
    MODE_ONLINE,
)


class FeishuRdmConnector(BaseErpConnector):
    """飞书 RDM：支持研发四类实体与财务四类单据的只读接入。"""

    connector_type = CONNECTOR_FEISHU_RDM
    aliases = {
        "document_no": (
            "document_no", "单据号", "record_id", "记录ID", "立项单号",
            "timesheet_id", "工时单号", "pick_order_no", "领料单号", "voucher_no", "凭证号",
        ),
        "line_no": ("line_no", "行号", "明细行号"),
        "document_date": (
            "document_date", "单据日期", "work_date", "工时日期", "start_date",
            "立项日期", "voucher_date", "凭证日期", "biz_date", "业务日期",
        ),
        "accounting_period": ("accounting_period", "期间", "会计期间", "period"),
        "entity_code": ("entity_code", "主体编码", "org_code", "组织编码", "tenant_org"),
        "entity_name": ("entity_name", "主体名称", "org_name"),
        "project_code": ("project_code", "项目编码", "rd_project_code", "研发项目编码"),
        "project_name": ("project_name", "项目名称", "rd_project_name"),
        "material_code": ("material_code", "物料编码"),
        "account_code": ("account_code", "费用科目", "科目编码"),
        "account_name": ("account_name", "费用科目名称", "科目名称"),
        "amount": ("amount", "金额", "费用金额", "领料金额"),
        "quantity": ("quantity", "数量", "hours", "工时", "工时小时"),
        "summary": ("summary", "摘要", "备注", "tech_goal", "技术目标"),
        "currency": ("currency", "币种"),
        "direction": ("direction", "方向"),
        "employee_code": ("employee_code", "员工编码", "user_code", "工号"),
        "employee_name": ("employee_name", "员工姓名", "user_name"),
        "approver_code": ("approver_code", "审批人编码", "approver"),
        "approver_name": ("approver_name", "审批人姓名"),
        "approval_status": ("approval_status", "审批状态", "立项审批状态"),
        "attendance_hours": ("attendance_hours", "考勤工时", "出勤小时"),
        "attendance_diff_flag": (
            "attendance_diff_flag", "考勤差异标记", "attendance_diff",
        ),
        "disposition_type": (
            "disposition_type", "处置方式", "处置类型",
            "耗用", "样机", "退库", "报废", "转售冲减",
        ),
        "offset_amount": ("offset_amount", "冲减金额"),
        "capitalize_stage": (
            "capitalize_stage", "资本化费用化阶段", "费用化阶段", "资本化阶段",
        ),
        "tech_goal": ("tech_goal", "技术目标"),
        "start_date": ("start_date", "开始日期", "立项开始日"),
        "end_date": ("end_date", "结束日期", "立项结束日"),
        "mixed_use_alert": (
            "mixed_use_alert", "非研发混用告警", "含非研发混用", "is_mixed_use",
        ),
        "pick_order_no": ("pick_order_no", "ERP领料单号", "领料单号"),
        "is_reversal": ("is_reversal", "红字", "冲销"),
    }

    @staticmethod
    def _check_document_type(document_type: str) -> None:
        if document_type not in DOCUMENT_TYPES:
            raise ValueError(f"不支持的单据类型: {document_type}")

    def probe(self, session: HttpSession) -> None:
        self.query(session, DOC_RD_PROJECT, None)

    def query(self, session: HttpSession, document_type: str, period: Optional[str]) -> Rows:
        headers = {}
        if self.access_token:
            headers["Authorization"] = f"Bearer {self.access_token}"
        if self.app_key:
            headers["X-App-Key"] = self.app_key
        if self.app_secret:
            headers["X-App-Secret"] = self.app_secret
        params = {
            "document_type": document_type,
            "source": "FEISHU_RDM",
            **date_window(period),
        }
        path = "/api/rdm/export"
        if self.connection_mode == MODE_ONLINE and self.username:
            path = f"/api/rdm/export/{self.username}"
        return extract_rows(session.request_json("GET", path, headers=headers, params=params))
