# -*- coding: utf-8 -*-
"""ProjectStage Model 测试"""

from app.models.project.lifecycle import ProjectStage


class TestProjectStageModel:
    """项目阶段模型测试"""

    def _make_stage(self, project_id, code="S1"):
        return ProjectStage(
            project_id=project_id,
            stage_code=code,
            stage_name="需求进入",
            stage_order=1,
        )

    def test_create_projectstage(self, db_session, sample_project):
        obj = self._make_stage(sample_project.id)
        db_session.add(obj)
        db_session.commit()
        db_session.refresh(obj)
        assert obj.id is not None

    def test_query_projectstage(self, db_session, sample_project):
        db_session.add(self._make_stage(sample_project.id))
        db_session.commit()
        count = (
            db_session.query(ProjectStage)
            .filter_by(project_id=sample_project.id)
            .count()
        )
        assert count >= 1

    def test_update_projectstage(self, db_session, sample_project):
        obj = self._make_stage(sample_project.id)
        db_session.add(obj)
        db_session.commit()
        obj.status = "IN_PROGRESS"
        db_session.commit()
        db_session.refresh(obj)
        assert obj.status == "IN_PROGRESS"

    def test_delete_projectstage(self, db_session, sample_project):
        obj = self._make_stage(sample_project.id)
        db_session.add(obj)
        db_session.commit()
        obj_id = obj.id
        db_session.delete(obj)
        db_session.commit()
        assert db_session.query(ProjectStage).filter_by(id=obj_id).first() is None

    def test_projectstage_attributes(self):
        assert ProjectStage.__tablename__ == "project_stages"
        assert ProjectStage.S2.value == "S2"
