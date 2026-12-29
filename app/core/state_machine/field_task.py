# -*- coding: utf-8 -*-
"""
现场调试任务状态机

状态转换规则：
- pending → in_progress: 开始执行
- pending → completed: 直接完工（客户确认等）
- pending → cancelled: 取消
- in_progress → completed: 完工
- in_progress → cancelled: 取消
"""

from datetime import datetime
from typing import Optional

from sqlalchemy.orm import Session

from app.core.state_machine.base import StateMachine
from app.core.state_machine.decorators import transition
from app.models.field_commissioning import FieldTask


class FieldTaskStateMachine(StateMachine):
    """现场调试任务状态机。"""

    def __init__(self, task: FieldTask, db: Session):
        super().__init__(task, db, state_field="status")

    @transition(
        from_state="pending",
        to_state="in_progress",
        action_type="START",
    )
    def start(self, from_state: str, to_state: str, **kwargs):
        """开始执行现场调试任务。"""

    @transition(
        from_state="pending",
        to_state="completed",
        action_type="COMPLETE",
    )
    def complete_from_pending(self, from_state: str, to_state: str, **kwargs):
        """从待开始直接完工（如客户签字确认）。"""
        self._mark_completed(**kwargs)

    @transition(
        from_state="in_progress",
        to_state="completed",
        action_type="COMPLETE",
    )
    def complete(self, from_state: str, to_state: str, **kwargs):
        """完工。"""
        self._mark_completed(**kwargs)

    @transition(
        from_state="pending",
        to_state="cancelled",
        action_type="CANCEL",
    )
    def cancel_from_pending(self, from_state: str, to_state: str, **kwargs):
        """取消待开始任务。"""

    @transition(
        from_state="in_progress",
        to_state="cancelled",
        action_type="CANCEL",
    )
    def cancel_from_in_progress(self, from_state: str, to_state: str, **kwargs):
        """取消进行中任务。"""

    def _mark_completed(self, **kwargs) -> None:
        completion_time = kwargs.get("completion_time") or datetime.now()
        self.model.completion_time = self.model.completion_time or completion_time
        if self.model.progress is None or self.model.progress < 100:
            self.model.progress = 100


def transition_field_task_status(
    db: Session,
    task: FieldTask,
    target_status: str,
    *,
    current_user=None,
    completion_time: Optional[datetime] = None,
) -> FieldTask:
    """
    通过状态机校验并执行现场任务状态流转。

    已是目标状态时视为幂等成功；非法跳转抛出 InvalidStateTransitionError。
    """
    if (task.status or "pending") == target_status:
        return task

    machine = FieldTaskStateMachine(task, db)
    kwargs = {}
    if completion_time is not None:
        kwargs["completion_time"] = completion_time
    machine.transition_to(target_status, current_user=current_user, **kwargs)
    return task
