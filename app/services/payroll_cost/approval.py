"""人工月结专用审批。只向统一待办提供期间、版本和处理类型。"""

from datetime import datetime
from fastapi import HTTPException
from app.core.auth import check_permission
from app.models.user import User
from app.models.payroll_cost import PayrollRun
from app.models.approval import (
    ApprovalTemplate,
    ApprovalFlowDefinition,
    ApprovalNodeDefinition,
    ApprovalTask,
    ApprovalInstance,
)
from app.services.approval_engine import ApprovalEngineService
from app.services.approval_engine.adapters.base import ApprovalAdapter

ENTITY = "PAYROLL_CLOSE"


def capabilities(db, user):
    def has(code):
        return check_permission(user, code, db)

    sensitive = has("hr:read_sensitive")
    return dict(
        prepare=sensitive and has("cost:manage"),
        review=sensitive and has("finance:report:read") and has("approval:approve"),
        read=sensitive and (has("cost:manage") or has("finance:report:read")),
    )


def reviewer(db, tid, uid, maker):
    person = db.query(User).filter_by(tenant_id=tid, is_active=True, id=uid).first()
    if (
        not person
        or person.is_superuser
        or maker == uid
        or not capabilities(db, person)["review"]
    ):
        raise HTTPException(403, "需选择本公司有财务复核资格的独立人员")
    return person


class LaborAdapter(ApprovalAdapter):
    entity_type = ENTITY

    def get_entity(self, entity_id):
        return self.db.get(PayrollRun, entity_id)

    def get_entity_data(self, entity_id):
        entity = self.get_entity(entity_id)
        return {"version": entity.version} if entity else {}

    def validate_submit(self, entity_id):
        return self.db.info.get(
            "labor_submission"
        ) == entity_id, "月结只允许在人工核算页发起"

    def on_submit(self, entity_id, instance):
        job = self.get_entity(entity_id)
        instance.tenant_id = job.tenant_id
        job.approval_id = instance.id

    def on_approved(self, entity_id, instance):
        if self.db.info.get("labor_submission") != entity_id:
            raise HTTPException(409, "请在人工核算页办理")

    on_rejected = on_approved
    on_withdrawn = on_approved


class ClosingEngine(ApprovalEngineService):
    """选定的财务复核人对应一个审批任务。禁用自动跳过、转审与外部通知。"""

    def __init__(self, db, run):
        super().__init__(db)
        self.labor_run = run
        self.db.info["labor_submission"] = run.id
        self.notify = InternalOnly()

    def _create_node_tasks(self, instance, node, context):
        run = self.labor_run
        if (
            not node.is_active
            or node.tenant_id != run.tenant_id
            or node.flow_id != instance.flow_id
        ):
            raise HTTPException(409, "财务审批节点异常")
        tasks = self.executor.create_tasks_for_node(
            instance=instance, node=node, approver_ids=[run.reviewer_id]
        )
        if len(tasks) != 1 or tasks[0].status != "PENDING":
            raise HTTPException(409, "未创建有效人工核算待办")
        tasks[0].tenant_id = run.tenant_id
        self.db.flush()


class InternalOnly:
    """薪酬审批仅挂系统内部待办，不通过外部消息传递。"""

    def notify_approved(self, *a, **kw):
        pass

    notify_rejected = notify_approved
    notify_withdrawn = notify_approved


def submit(db, period, run, actor, reversing):
    reviewer(db, run.tenant_id, run.reviewer_id, actor.id)
    if run.reviewer_id == run.maker_id:
        raise HTTPException(403, "本批次制单人不能办理复核或复核冲销")
    code = f"LABOR_CLOSE_{run.tenant_id}"
    template = db.query(ApprovalTemplate).filter_by(template_code=code).first()
    if not template:
        template = ApprovalTemplate(
            tenant_id=run.tenant_id,
            template_code=code,
            entity_type=ENTITY,
            template_name="项目人工月结",
            category="FINANCE",
            is_published=True,
            published_at=datetime.now(),
            is_active=True,
            created_by=actor.id,
        )
        db.add(template)
        db.flush()
        flow = ApprovalFlowDefinition(
            tenant_id=run.tenant_id,
            template_id=template.id,
            flow_name="独立财务复核",
            is_active=True,
            is_default=True,
        )
        db.add(flow)
        db.flush()
        db.add(
            ApprovalNodeDefinition(
                tenant_id=run.tenant_id,
                flow_id=flow.id,
                node_name="财务复核",
                node_code="LABOR_CHECK",
                node_type="APPROVAL",
                node_order=1,
                approver_type="DYNAMIC",
                approval_mode="SINGLE",
                can_delegate=False,
                is_active=True,
            )
        )
        db.flush()
    if (
        template.tenant_id != run.tenant_id
        or template.entity_type != ENTITY
        or not template.is_published
        or not template.is_active
    ):
        raise HTTPException(409, "当前公司人工月结模板未启用")
    label = "冲销" if reversing else "关账"
    service = ClosingEngine(db, run)
    record = service.submit(
        template_code=code,
        entity_type=ENTITY,
        entity_id=run.id,
        form_data={"period": period.period, "action": label, "version": run.version},
        initiator_id=actor.id,
        title=f"人工核算 {period.period} 第{run.version}版 {label}复核",
        summary="请到财务成本中心的人工月结核对原始版本",
    )
    if (
        not record.current_node_id
        or record.status != "PENDING"
        or record.id != run.approval_id
    ):
        raise HTTPException(409, "未能创建独立财务待办")


def decide(db, run, actor, action):
    record = (
        db.query(ApprovalInstance)
        .filter_by(
            tenant_id=run.tenant_id,
            id=run.approval_id,
            entity_type=ENTITY,
            entity_id=run.id,
            status="PENDING",
        )
        .with_for_update()
        .first()
    )
    if not record:
        raise HTTPException(409, "审批记录已变化")
    service = ClosingEngine(db, run)
    if action == "withdraw":
        if actor.id != record.initiator_id:
            raise HTTPException(403, "仅提交人可撤回")
        service.withdraw(record.id, actor.id, comment="撤回月结申请")
        return
    reviewer(db, run.tenant_id, actor.id, record.initiator_id)
    task = (
        db.query(ApprovalTask)
        .filter_by(
            instance_id=record.id,
            tenant_id=run.tenant_id,
            node_id=record.current_node_id,
            status="PENDING",
            assignee_id=actor.id,
        )
        .with_for_update()
        .first()
    )
    if (
        actor.id == run.maker_id
        or not task
        or actor.id != run.reviewer_id
        or not task.node
        or not task.node.is_active
        or task.node.tenant_id != run.tenant_id
        or task.node.flow_id != record.flow_id
        or not record.flow.is_active
        or record.flow.tenant_id != run.tenant_id
    ):
        raise HTTPException(403, "仅当前有效节点的指定复核人可办理")
    if action in ("reject", "reject_reversal"):
        service.reject(task.id, actor.id, comment="退回，原因保留在人工核算记录")
        terminal = "REJECTED"
    else:
        service.approve(task.id, actor.id, comment="已核对来源及人工分配")
        terminal = "APPROVED"
    if record.status != terminal:
        raise HTTPException(409, "月结审批流程已变化")
