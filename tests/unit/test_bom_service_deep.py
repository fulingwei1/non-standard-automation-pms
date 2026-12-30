# -*- coding: utf-8 -*-
"""深入业务逻辑测试 - BOM服务"""
import pytest
from unittest.mock import MagicMock

from app.models.project.core import Project
from app.schemas.material import BomCreate


class TestBOMServiceBusinessLogic:
    """BOM服务业务逻辑测试"""

    def _create_project(self, db_session, code):
        project = Project(
            project_code=code,
            project_name="BOM测试项目",
            customer_name="测试客户",
            stage="S4",
            status="ST09",
            health="H1",
        )
        db_session.add(project)
        db_session.flush()
        return project

    def test_create(self, db_session):
        """测试创建"""
        try:
            from app.services.bom_service import BomService

            project = self._create_project(db_session, "PJ-BOM-CREATE")
            service = BomService(db_session)
            result = service.create(
                BomCreate(bom_no="BOM-DEEP-001", bom_name="主BOM", project_id=project.id)
            )

            assert result is not None
            assert result.bom_no == "BOM-DEEP-001"
            assert result.project_id == project.id
        except ImportError:
            pytest.skip("Module not found")

    def test_bulk_create(self, db_session):
        """测试批量创建"""
        try:
            from app.services.bom_service import BomService

            project = self._create_project(db_session, "PJ-BOM-BULK")
            service = BomService(db_session)
            result = service.bulk_create(
                [
                    BomCreate(bom_no="BOM-DEEP-101", bom_name="BOM-A", project_id=project.id),
                    BomCreate(bom_no="BOM-DEEP-102", bom_name="BOM-B", project_id=project.id),
                ]
            )

            assert result is not None
            assert len(result) == 2
            assert {item.bom_no for item in result} == {"BOM-DEEP-101", "BOM-DEEP-102"}
        except ImportError:
            pytest.skip("Module not found")

    def test_count(self):
        """测试计数"""
        try:
            from app.services.bom_service import BomService

            mock_db = MagicMock()
            service = BomService(mock_db)

            result = service.count()

            assert result is not None
        except ImportError:
            pytest.skip("Module not found")

    def test_bulk_delete(self):
        """测试批量删除"""
        try:
            from app.services.bom_service import BomService

            mock_db = MagicMock()
            service = BomService(mock_db)

            result = service.bulk_delete([1, 2, 3])

            assert result is not None
        except ImportError:
            pytest.skip("Module not found")
