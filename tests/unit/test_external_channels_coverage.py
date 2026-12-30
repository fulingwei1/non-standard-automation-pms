# -*- coding: utf-8 -*-
"""external_channels单元测试"""
from app.services.approval_engine.notify.external_channels import ExternalChannelsMixin

class TestExternalChannelsMixinInit:
    def test_init(self):
        service = ExternalChannelsMixin()
        assert service is not None
