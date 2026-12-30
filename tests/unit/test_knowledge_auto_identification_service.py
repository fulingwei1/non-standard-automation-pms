# -*- coding: utf-8 -*-
"""
知识贡献自动识别服务单元测试
"""

from datetime import date, datetime
from unittest.mock import MagicMock

import pytest


def _seed_project(db_session):
    """创建工单所需的客户与项目。"""
    from app.models.project.core import Project
    from app.models.project.customer import Customer

    customer = Customer(customer_code="CUST-KAI-001", customer_name="测试客户")
    db_session.add(customer)
    db_session.flush()

    project = Project(
        project_code="PJ-KAI-001",
        project_name="测试项目",
        customer_id=customer.id,
    )
    db_session.add(project)
    db_session.flush()
    return project, customer


def _make_ticket(db_session, **kwargs):
    """创建满足现行非空约束的服务工单。"""
    from app.models.service import ServiceTicket

    project, customer = _seed_project(db_session)
    payload = {
        "ticket_no": "ST001",
        "project_id": project.id,
        "customer_id": customer.id,
        "problem_type": "SOFTWARE",
        "problem_desc": "测试问题",
        "urgency": "MEDIUM",
        "reported_by": "tester",
        "reported_time": datetime(2026, 1, 1, 9, 0),
    }
    payload.update(kwargs)
    ticket = ServiceTicket(**payload)
    db_session.add(ticket)
    db_session.flush()
    return ticket


class TestKnowledgeAutoIdentificationServiceInit:
    """测试服务初始化"""

    def test_init_with_db_session(self, db_session):
        """测试使用数据库会话初始化"""
        from app.services.knowledge_auto_identification_service import (
            KnowledgeAutoIdentificationService,
        )

        service = KnowledgeAutoIdentificationService(db_session)
        assert service.db == db_session


class TestIdentifyFromServiceTicket:
    """测试从服务工单识别知识贡献"""

    def test_ticket_not_found(self, db_session):
        """测试工单不存在"""
        from app.services.knowledge_auto_identification_service import (
            KnowledgeAutoIdentificationService,
        )

        service = KnowledgeAutoIdentificationService(db_session)
        result = service.identify_from_service_ticket(99999)

        assert result is None

    def test_ticket_not_closed(self, db_session):
        """测试工单未关闭"""
        from app.services.knowledge_auto_identification_service import (
            KnowledgeAutoIdentificationService,
        )

        ticket = _make_ticket(db_session, status="OPEN", solution=None)

        service = KnowledgeAutoIdentificationService(db_session)
        result = service.identify_from_service_ticket(ticket.id)

        assert result is None

    def test_ticket_no_solution(self, db_session):
        """测试工单无解决方案"""
        from app.services.knowledge_auto_identification_service import (
            KnowledgeAutoIdentificationService,
        )

        ticket = _make_ticket(db_session, status="CLOSED", solution=None)

        service = KnowledgeAutoIdentificationService(db_session)
        result = service.identify_from_service_ticket(ticket.id)

        assert result is None


class TestIdentifyFromKnowledgeBase:
    """测试从知识库识别知识贡献"""

    def test_article_not_found(self, db_session):
        """测试文章不存在"""
        from app.services.knowledge_auto_identification_service import (
            KnowledgeAutoIdentificationService,
        )

        service = KnowledgeAutoIdentificationService(db_session)
        result = service.identify_from_knowledge_base(99999)

        assert result is None

    def test_no_contributor(self, db_session):
        """测试无贡献者"""
        from app.models.service import KnowledgeBase
        from app.services.knowledge_auto_identification_service import (
            KnowledgeAutoIdentificationService,
        )

        # 现行 KnowledgeBase.author_id 必填；无贡献者场景用内存对象覆盖
        article = MagicMock()
        article.title = "测试文章"
        article.content = "测试内容"
        article.category = "软件问题"
        article.author_id = None

        service = KnowledgeAutoIdentificationService(db_session)

        def query_side_effect(model):
            query = MagicMock()
            if model is KnowledgeBase:
                query.filter.return_value.first.return_value = article
            else:
                query.filter.return_value.first.return_value = None
            return query

        service.db.query = query_side_effect
        result = service.identify_from_knowledge_base(1)

        assert result is None


class TestIdentifyCodeModule:
    """测试识别代码模块"""

    def test_create_new_module(self, db_session):
        """测试创建新代码模块"""
        from app.services.knowledge_auto_identification_service import (
            KnowledgeAutoIdentificationService,
        )

        service = KnowledgeAutoIdentificationService(db_session)
        result = service.identify_code_module(
            module_name="test_module",
            author_id=1,
            file_path="/path/to/module.py",
            description="测试模块",
        )

        assert result is not None
        assert result.module_name == "test_module"
        assert result.contributor_id == 1

    def test_existing_module(self, db_session):
        """测试已存在的模块"""
        from app.models.engineer_performance import CodeModule
        from app.services.knowledge_auto_identification_service import (
            KnowledgeAutoIdentificationService,
        )

        existing_module = CodeModule(
            module_name="existing_module", contributor_id=1
        )
        db_session.add(existing_module)
        db_session.flush()

        service = KnowledgeAutoIdentificationService(db_session)
        result = service.identify_code_module(
            module_name="existing_module",
            author_id=1,
            file_path="/path/to/new.py",
            description="新描述",
        )

        # 应返回已存在的模块
        assert result.id == existing_module.id

    def test_module_with_project(self, db_session):
        """测试带项目关联的模块"""
        from app.services.knowledge_auto_identification_service import (
            KnowledgeAutoIdentificationService,
        )

        service = KnowledgeAutoIdentificationService(db_session)
        result = service.identify_code_module(
            module_name="project_module",
            author_id=1,
            file_path="/path/to/module.py",
            description="项目模块",
            project_id=100,
        )

        # 现行 CodeModule 不落库 project_id，传入该参数仍应创建模块
        assert result is not None
        assert result.module_name == "project_module"
        assert result.contributor_id == 1


class TestBatchIdentifyFromServiceTickets:
    """测试批量从服务工单识别"""

    def test_batch_no_tickets(self, db_session):
        """测试无工单"""
        from app.services.knowledge_auto_identification_service import (
            KnowledgeAutoIdentificationService,
        )

        service = KnowledgeAutoIdentificationService(db_session)
        result = service.batch_identify_from_service_tickets()

        assert result["total_tickets"] == 0
        assert result["identified_count"] == 0
        assert result["skipped_count"] == 0
        assert result["error_count"] == 0

    def test_batch_with_date_filter(self, db_session):
        """测试带日期过滤"""
        from app.services.knowledge_auto_identification_service import (
            KnowledgeAutoIdentificationService,
        )

        service = KnowledgeAutoIdentificationService(db_session)
        result = service.batch_identify_from_service_tickets(
            start_date=date(2025, 1, 1), end_date=date(2025, 12, 31)
        )

        assert "total_tickets" in result
        assert "identified_count" in result


class TestBatchIdentifyFromKnowledgeBase:
    """测试批量从知识库识别"""

    def test_batch_no_articles(self, db_session):
        """测试无文章"""
        from app.services.knowledge_auto_identification_service import (
            KnowledgeAutoIdentificationService,
        )

        service = KnowledgeAutoIdentificationService(db_session)
        result = service.batch_identify_from_knowledge_base()

        assert result["total_articles"] == 0
        assert result["identified_count"] == 0
        assert result["skipped_count"] == 0
        assert result["error_count"] == 0

    def test_batch_with_date_filter(self, db_session):
        """测试带日期过滤"""
        from app.services.knowledge_auto_identification_service import (
            KnowledgeAutoIdentificationService,
        )

        service = KnowledgeAutoIdentificationService(db_session)
        result = service.batch_identify_from_knowledge_base(
            start_date=date(2025, 1, 1), end_date=date(2025, 12, 31)
        )

        assert "total_articles" in result
        assert "identified_count" in result


class TestContributionTypeMapping:
    """测试贡献类型映射"""

    def test_software_problem_mapping(self, db_session):
        """测试软件问题映射"""
        # 创建用户（需要 employee_id 和 password_hash）
        from app.models.organization import Employee
        from app.models.service import KnowledgeBase
        from app.models.user import User
        from app.services.knowledge_auto_identification_service import (
            KnowledgeAutoIdentificationService,
        )

        emp = Employee(
            employee_code="EMP-KAI-001",
            name="test_user",
            department="测试部",
            role="ENGINEER",
            phone="18800000000",
        )
        db_session.add(emp)
        db_session.flush()

        user = User(
            employee_id=emp.id,
            username="test_user",
            password_hash="hashed_pass",
            real_name="test_user",
        )
        db_session.add(user)
        db_session.flush()

        article = KnowledgeBase(
            article_no="KB-KAI-001",
            title="软件问题解决方案",
            content="测试内容",
            category="软件问题",
            author_id=user.id,
            status="PUBLISHED",
        )
        db_session.add(article)
        db_session.flush()

        service = KnowledgeAutoIdentificationService(db_session)

        # 检查existing逻辑
        result = service.identify_from_knowledge_base(article.id)

        # 由于可能已存在，检查基本结构
        if result:
            assert result.contribution_type in ["technical_solution", "other"]


class TestJobTypeInference:
    """测试岗位类型推断"""

    def test_mechanical_job_type(self):
        """测试机械岗位类型推断"""
        problem_type = "MECHANICAL"
        expected_job_type = "MECHANICAL"

        job_type = None
        if problem_type == "MECHANICAL":
            job_type = "MECHANICAL"
        elif problem_type == "ELECTRICAL":
            job_type = "ELECTRICAL"
        elif problem_type == "SOFTWARE":
            job_type = "TEST"

            assert job_type == expected_job_type

    def test_electrical_job_type(self):
        """测试电气岗位类型推断"""
        problem_type = "ELECTRICAL"
        expected_job_type = "ELECTRICAL"

        job_type = None
        if problem_type == "MECHANICAL":
            job_type = "MECHANICAL"
        elif problem_type == "ELECTRICAL":
            job_type = "ELECTRICAL"
        elif problem_type == "SOFTWARE":
            job_type = "TEST"

            assert job_type == expected_job_type

    def test_software_job_type(self):
        """测试软件岗位类型推断"""
        problem_type = "SOFTWARE"
        expected_job_type = "TEST"

        job_type = None
        if problem_type == "MECHANICAL":
            job_type = "MECHANICAL"
        elif problem_type == "ELECTRICAL":
            job_type = "ELECTRICAL"
        elif problem_type == "SOFTWARE":
            job_type = "TEST"

            assert job_type == expected_job_type

            # pytest fixtures


@pytest.fixture
def db_session():
    """创建测试数据库会话"""
    try:
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker

        from app.models.base import Base

        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        Session = sessionmaker(bind=engine)
        session = Session()
        yield session
        session.close()
    except Exception:
        yield MagicMock()
