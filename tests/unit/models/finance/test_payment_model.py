# -*- coding: utf-8 -*-
"""ProjectPaymentPlan（原 Payment）Model 测试"""

from datetime import date, timedelta
from decimal import Decimal

from app.models.project.financial import ProjectPaymentPlan


class TestPaymentModel:
    """收款计划模型测试"""

    def _make_plan(self, project_id, payment_no=1, payment_type="ADVANCE", amount="5000.00"):
        return ProjectPaymentPlan(
            project_id=project_id,
            payment_no=payment_no,
            payment_name=f"第{payment_no}期",
            payment_type=payment_type,
            planned_amount=Decimal(amount),
            planned_date=date.today(),
        )

    def test_create_payment(self, db_session, sample_project):
        payment = self._make_plan(sample_project.id)
        db_session.add(payment)
        db_session.commit()
        assert payment.id is not None
        assert payment.planned_amount == Decimal("5000.00")
        assert payment.payment_type == "ADVANCE"

    def test_payment_type(self, db_session, sample_project):
        types = ["ADVANCE", "DELIVERY", "ACCEPTANCE", "WARRANTY"]
        for i, payment_type in enumerate(types, start=1):
            db_session.add(
                self._make_plan(
                    sample_project.id, payment_no=i, payment_type=payment_type
                )
            )
        db_session.commit()
        count = (
            db_session.query(ProjectPaymentPlan)
            .filter(ProjectPaymentPlan.payment_type.in_(types))
            .count()
        )
        assert count == len(types)

    def test_payment_dates(self, db_session, sample_project):
        planned = date.today()
        actual = planned + timedelta(days=3)
        payment = self._make_plan(sample_project.id, payment_no=2)
        payment.planned_date = planned
        payment.actual_date = actual
        db_session.add(payment)
        db_session.commit()
        assert payment.planned_date == planned
        assert payment.actual_date == actual

    def test_payment_status_amounts(self, db_session, sample_project):
        payment = self._make_plan(sample_project.id, payment_no=3, amount="10000.00")
        payment.actual_amount = Decimal("4000.00")
        db_session.add(payment)
        db_session.commit()
        assert payment.actual_amount == Decimal("4000.00")

    def test_payment_update(self, db_session, sample_payment):
        sample_payment.payment_name = "更新后的款项"
        sample_payment.actual_amount = Decimal("5000.00")
        db_session.commit()
        db_session.refresh(sample_payment)
        assert sample_payment.payment_name == "更新后的款项"
        assert sample_payment.actual_amount == Decimal("5000.00")

    def test_payment_delete(self, db_session, sample_project):
        payment = self._make_plan(sample_project.id, payment_no=9)
        db_session.add(payment)
        db_session.commit()
        pid = payment.id
        db_session.delete(payment)
        db_session.commit()
        assert db_session.query(ProjectPaymentPlan).filter_by(id=pid).first() is None

    def test_multiple_payments(self, db_session, sample_project):
        db_session.add_all(
            [self._make_plan(sample_project.id, payment_no=i) for i in range(1, 6)]
        )
        db_session.commit()
        count = (
            db_session.query(ProjectPaymentPlan)
            .filter_by(project_id=sample_project.id)
            .count()
        )
        assert count >= 5
