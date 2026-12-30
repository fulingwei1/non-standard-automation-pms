# -*- coding: utf-8 -*-
"""meeting_report_docx_service单元测试"""
from app.services.meeting_report_docx_service import MeetingReportDocxService

class TestMeetingReportDocxServiceInit:
    def test_init_with_db(self):
        service = MeetingReportDocxService()
        assert service is not None
