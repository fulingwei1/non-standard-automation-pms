# -*- coding: utf-8 -*-
"""ProjectMilestone Model 测试"""

from datetime import date, timedelta

from app.models.project.financial import ProjectMilestone


class TestProjectMilestoneModel:
    """项目里程碑模型测试"""

    def _make_milestone(self, project_id, name="需求评审", days=15, code=None):
        return ProjectMilestone(
            project_id=project_id,
            milestone_code=code or name,
            milestone_name=name,
            planned_date=date.today() + timedelta(days=days),
            status="PENDING",
        )

    def test_create_milestone(self, db_session, sample_project):
        milestone = self._make_milestone(sample_project.id)
        db_session.add(milestone)
        db_session.commit()
        assert milestone.id is not None
        assert milestone.milestone_name == "需求评审"
        assert milestone.status == "PENDING"

    def test_milestone_project_relationship(self, db_session, sample_project):
        milestone = self._make_milestone(sample_project.id, "设计完成", 30)
        db_session.add(milestone)
        db_session.commit()
        db_session.refresh(milestone)
        assert milestone.project is not None
        assert milestone.project.id == sample_project.id

    def test_milestone_dates(self, db_session, sample_project):
        planned = date.today() + timedelta(days=20)
        milestone = self._make_milestone(sample_project.id, "日期测试")
        milestone.planned_date = planned
        db_session.add(milestone)
        db_session.commit()
        assert milestone.planned_date == planned

    def test_milestone_status_transition(self, db_session, sample_project):
        milestone = self._make_milestone(sample_project.id, "状态测试")
        db_session.add(milestone)
        db_session.commit()
        milestone.status = "COMPLETED"
        milestone.actual_date = date.today()
        db_session.commit()
        db_session.refresh(milestone)
        assert milestone.status == "COMPLETED"
        assert milestone.actual_date == date.today()

    def test_milestone_key_flag(self, db_session, sample_project):
        milestone = self._make_milestone(sample_project.id, "关键节点")
        milestone.is_key = True
        db_session.add(milestone)
        db_session.commit()
        assert milestone.is_key is True

    def test_milestone_update(self, db_session, sample_project):
        milestone = self._make_milestone(sample_project.id, "待更新")
        db_session.add(milestone)
        db_session.commit()
        milestone.milestone_name = "已更新"
        db_session.commit()
        db_session.refresh(milestone)
        assert milestone.milestone_name == "已更新"

    def test_milestone_delete(self, db_session, sample_project):
        milestone = self._make_milestone(sample_project.id, "待删除")
        db_session.add(milestone)
        db_session.commit()
        mid = milestone.id
        db_session.delete(milestone)
        db_session.commit()
        assert db_session.query(ProjectMilestone).filter_by(id=mid).first() is None

    def test_multiple_milestones(self, db_session, sample_project):
        db_session.add_all(
            [
                self._make_milestone(sample_project.id, f"节点{i}", days=i * 10, code=f"MS{i}")
                for i in range(1, 6)
            ]
        )
        db_session.commit()
        count = (
            db_session.query(ProjectMilestone)
            .filter_by(project_id=sample_project.id)
            .count()
        )
        assert count >= 5
