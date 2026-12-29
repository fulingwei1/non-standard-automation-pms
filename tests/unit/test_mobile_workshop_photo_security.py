# -*- coding: utf-8 -*-
"""异常照片安全校验单元测试"""
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException

from app.services.mobile_workshop.photo_service import MobileExceptionPhotoService


@pytest.mark.unit
class TestPhotoSecurity:
    def setup_method(self):
        self.service = MobileExceptionPhotoService(db=MagicMock(), tenant_id=1)

    def test_rejects_path_traversal_filename(self):
        with pytest.raises(HTTPException) as exc:
            self.service._validate_filename("../../etc/passwd.png")
        assert exc.value.status_code == 400

    def test_rejects_absolute_filename(self):
        with pytest.raises(HTTPException):
            self.service._validate_filename("/tmp/evil.png")

    def test_safe_resolve_blocks_escape(self):
        with pytest.raises(HTTPException) as exc:
            self.service._safe_resolve("../outside.png", must_exist=False)
        assert exc.value.status_code == 403

    def test_accepts_normal_filename(self):
        self.service._validate_filename("scene.jpg")
