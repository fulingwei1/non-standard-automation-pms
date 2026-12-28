"""旧业务入口仍可读取原单，同一张受审报价或合同只经一次业务流程变更。"""

from fastapi import HTTPException
from sqlalchemy import inspect
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Session

from app.modules.presale.models.lifecycle import PresaleFlow


def _installed(db):
    if not isinstance(db, Session):
        return False
    connection = db.connection()
    return isinstance(connection, Connection) and inspect(connection).has_table(
        PresaleFlow.__tablename__
    )


def binding(db: Session, kind: str, entity_id: int):
    """兼容尚未安装增量表的旧环境。查询只返回流程标识，不读取附件及核价。"""
    if kind not in ("QUOTE", "CONTRACT") or not entity_id:
        return None
    if not _installed(db):
        return None
    column = PresaleFlow.quote_id if kind == "QUOTE" else PresaleFlow.contract_id
    return (
        db.query(PresaleFlow.id, PresaleFlow.status).filter(column == entity_id).first()
    )


def require_independent(db, kind, entity_id, *, only_before_handover=False):
    row = binding(db, kind, entity_id)
    if not row or (only_before_handover and row.status in ("HANDED_OVER", "CLOSED")):
        return
    raise HTTPException(409, "单据已关联售前流程，请在原工单核对审批版本和交接记录")


def require_independent_tasks(db, task_ids):
    """批次先整体检查，避免普通任务已提交后才遇到受控单据。"""
    from sqlalchemy import or_
    from app.models.approval import ApprovalInstance, ApprovalTask

    if not task_ids or not _installed(db):
        return
    managed = (
        db.query(PresaleFlow.id)
        .join(
            ApprovalInstance,
            or_(
                (ApprovalInstance.entity_type == "QUOTE")
                & (PresaleFlow.quote_id == ApprovalInstance.entity_id),
                (ApprovalInstance.entity_type == "CONTRACT")
                & (PresaleFlow.contract_id == ApprovalInstance.entity_id),
            ),
        )
        .join(ApprovalTask, ApprovalTask.instance_id == ApprovalInstance.id)
        .filter(ApprovalTask.id.in_(task_ids))
        .first()
    )
    if managed:
        raise HTTPException(
            409, "包含售前流程待办，请到售前到交付的“我的审批”核对原单后处理"
        )


def ensure_approval_channel(engine, instance):
    """限制统一审批、转审和其他旧服务入口。只允许工单事务处理绑定的当前实例。"""
    if getattr(instance, "entity_type", None) == "PAYROLL_CLOSE":
        run = getattr(engine, "labor_run", None)
        if (
            not run
            or run.id != instance.entity_id
            or run.tenant_id != instance.tenant_id
            or run.approval_id != instance.id
        ):
            raise ValueError("请到财务成本中心的人工月结办理该审批")
        return
    if not instance or getattr(instance, "entity_type", None) not in (
        "QUOTE",
        "CONTRACT",
    ):
        return
    bound = binding(engine.db, instance.entity_type, instance.entity_id)
    if not bound:
        return
    flow = getattr(engine, "flow_record", None)
    if not flow or bound.id != flow.id or instance.tenant_id != flow.tenant_id:
        raise ValueError("请从售前到交付的原工单办理该审批")
    expected = (
        flow.quote_approval_id
        if instance.entity_type == "QUOTE"
        else flow.contract_approval_id
    )
    if expected != instance.id or flow.status != instance.entity_type + "_REVIEW":
        raise ValueError("该审批不是工单正在办理的实例")
