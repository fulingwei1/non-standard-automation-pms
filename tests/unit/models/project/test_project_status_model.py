# -*- coding: utf-8 -*-
"""ProjectStatus Model 测试"""

from app.models.project.lifecycle import ProjectStage, ProjectStatus


class TestProjectStatusModel:
    """项目状态模型测试"""

    def _make_stage(self, db_session, project_id):
        stage = ProjectStage(
            project_id=project_id,
            stage_code="S1",
            stage_name="需求进入",
            stage_order=1,
        )
        db_session.add(stage)
        db_session.commit()
        db_session.refresh(stage)
        return stage

    def _make_status(self, stage_id, code="ST01"):
        return ProjectStatus(
            stage_id=stage_id,
            status_code=code,
            status_name="进行中",
            status_order=1,
        )

    def test_create_projectstatus(self, db_session, sample_project):
        stage = self._make_stage(db_session, sample_project.id)
        obj = self._make_status(stage.id)
        db_session.add(obj)
        db_session.commit()
        db_session.refresh(obj)
        assert obj.id is not None

    def test_query_projectstatus(self, db_session, sample_project):
        stage = self._make_stage(db_session, sample_project.id)
        db_session.add(self._make_status(stage.id))
        db_session.commit()
        assert db_session.query(ProjectStatus).filter_by(stage_id=stage.id).count() >= 1

    def test_update_projectstatus(self, db_session, sample_project):
        stage = self._make_stage(db_session, sample_project.id)
        obj = self._make_status(stage.id)
        db_session.add(obj)
        db_session.commit()
        obj.status_name = "已完成"
        db_session.commit()
        db_session.refresh(obj)
        assert obj.status_name == "已完成"

    def test_delete_projectstatus(self, db_session, sample_project):
        stage = self._make_stage(db_session, sample_project.id)
        obj = self._make_status(stage.id)
        db_session.add(obj)
        db_session.commit()
        obj_id = obj.id
        db_session.delete(obj)
        db_session.commit()
        assert db_session.query(ProjectStatus).filter_by(id=obj_id).first() is None

    def test_projectstatus_attributes(self):
        assert ProjectStatus.__tablename__ == "project_statuses"
        assert hasattr(ProjectStatus, "status_code")
