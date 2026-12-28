"""月结工作区。入参校验、复核和入账共用一份冻结版本。"""

from datetime import datetime
import json, os
from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError, OperationalError
from app.core.state_machine.base import StateMachine
from app.core.state_machine.decorators import transition
from app.models.payroll_cost import PayrollPeriod, PayrollRun, PayrollEvent, CostPosting
from app.models.user import User
from . import approval, bridge
from .reconcile import reconcile, company_for
from .rules import ImportData, bounds, digest
from .posting import post


class CloseMachine(StateMachine):
    @transition("DRAFT", "REVIEW")
    def submit(self, *_):
        pass

    @transition("REVIEW", "RETURNED")
    def reject(self, *_):
        pass

    @transition("REVIEW", "CLOSED")
    def approve(self, *_):
        pass

    @transition("CLOSED", "REVERSING")
    def reopen(self, *_):
        pass

    @transition("REVERSING", "REVERSED")
    def reverse(self, *_):
        pass

    @transition("REVERSING", "CLOSED")
    def keep(self, *_):
        pass


def cipher():
    if not os.getenv("DATA_ENCRYPTION_KEY"):
        raise HTTPException(503, "保存工资版本前需要配置持久化数据加密密钥")
    from app.core.encryption import DataEncryption

    try:
        service = DataEncryption()
        if len(service.key) != 32:
            raise ValueError
        return service
    except (ValueError, TypeError) as exc:
        raise HTTPException(503, "人工核算加密配置无效，请核对持久化密钥") from exc


def unseal(run):
    try:
        content = json.loads(cipher().decrypt(run.data))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(409, "无法读取原薪酬快照，请核对密钥及版本") from exc
    if digest(content) != run.fingerprint:
        raise HTTPException(409, "薪酬版本核对不符")
    return content


def snapshot(db, tid, batch, source):
    cfg = bridge.configured(tid, company_for(db, tid))
    if cfg and source != "RELEASE" and cfg.get("allow_file") is not True:
        raise ValueError("当前公司已绑定工资发布版本，不能跳过核对")
    data = reconcile(db, tid, batch)
    if source == "RELEASE":
        signature = bridge.verify_release(tid, batch)
        data["release"] = signature
    return data


def rights(db, user):
    if not user.tenant_id or not user.is_active:
        raise HTTPException(403, "需要本公司有效账号")
    can = approval.capabilities(db, user)
    if not can["read"]:
        raise HTTPException(403, "须有薪酬敏感数据和财务核算权限")
    return can


def view(db, user, month, *, version=None):
    can = rights(db, user)
    tid = user.tenant_id
    company = company_for(db, tid)
    bounds(month)
    cfg = bridge.configured(tid, company)
    period = db.query(PayrollPeriod).filter_by(tenant_id=tid, period=month).first()
    result = dict(
        month=month,
        company=company,
        permissions=can,
        revision=period.revision if period else 0,
        status=period.status if period else "OPEN",
        bridge=bool(cfg),
        allow_file=not cfg or cfg.get("allow_file") is True,
        versions=[],
        events=[],
        current=None,
        protected=bool(os.getenv("DATA_ENCRYPTION_KEY")),
    )
    if not period:
        if version:
            raise HTTPException(404, "该月尚无核算版本")
        return result
    current = db.query(PayrollRun).filter_by(tenant_id=tid, period_id=period.id)
    job = (
        current.filter_by(version=version).first()
        if version
        else current.filter_by(id=period.current_id).first()
    )
    if not job:
        raise HTTPException(404, "未找到该核算版本")
    result["versions"] = [
        dict(version=v, status=s)
        for v, s in current.with_entities(
            PayrollRun.version, PayrollRun.status
        ).order_by(PayrollRun.version.desc())
    ]
    result["events"] = [
        dict(
            action=e.action,
            revision=e.revision,
            actor=e.actor_id,
            note=e.note,
            at=e.created_at,
            run_id=e.run_id,
        )
        for e in db.query(PayrollEvent)
        .filter_by(tenant_id=tid, period_id=period.id)
        .order_by(PayrollEvent.revision.desc())
    ]
    data = unseal(job)
    from app.models.approval import ApprovalInstance

    pending = (
        db.query(ApprovalInstance.initiator_id)
        .filter_by(tenant_id=tid, id=job.approval_id, status="PENDING")
        .scalar()
        if job.approval_id
        else None
    )
    result["current"] = dict(
        can_withdraw=pending == user.id,
        release=data.get("release"),
        id=job.id,
        status=job.status,
        version=job.version,
        is_latest=period.current_id == job.id,
        source=job.source,
        source_ref=data["source"]["source_ref"],
        maker=job.maker_id,
        reviewer=job.reviewer_id,
        snapshot=job.fingerprint,
        approval_id=job.approval_id,
        closed_at=job.closed_at,
        people=data["people"],
        lines=data["lines"],
        issues=data["issues"],
        totals=data["totals"],
        control_total=data["source"]["control_total"],
        staff_count=data["source"]["staff_count"],
        mine=job.maker_id == user.id,
        assigned=job.reviewer_id == user.id,
        entries=[
            dict(
                id=p.id,
                code=p.destination,
                kind=p.kind,
                amount=str(p.amount),
                original=p.original_id,
                project_cost_id=p.project_cost_id,
                rd_cost_id=p.rd_cost_id,
            )
            for p in db.query(CostPosting)
            .filter_by(run_id=job.id, tenant_id=tid)
            .order_by(CostPosting.id)
        ],
    )
    return result


def execute(outer, user, month, cmd, source="FILE"):
    bounds(month)
    tid = user.tenant_id
    uid = user.id
    rights(outer, user)
    key = str(cmd.request_id)
    hash_value = digest([month, source, cmd.model_dump(mode="json")])
    try:
        # 统一审批引擎的内部 commit 不提前提交外层分录、事件和版本。
        conn = outer.connection()
        if (
            conn.dialect.name == "sqlite"
            and not conn.connection.driver_connection.in_transaction
        ):
            conn.exec_driver_sql("BEGIN IMMEDIATE")
        with Session(
            bind=conn, join_transaction_mode="rollback_only", expire_on_commit=False
        ) as db:
            actor = db.query(User).filter_by(tenant_id=tid, id=uid).one()
            can = rights(db, actor)
            period = (
                db.query(PayrollPeriod)
                .filter_by(tenant_id=tid, period=month)
                .with_for_update()
                .first()
            )
            prior = (
                db.query(PayrollEvent).filter_by(tenant_id=tid, request_id=key).first()
            )
            if prior:
                if prior.digest != hash_value or prior.actor_id != uid:
                    raise HTTPException(409, "本次请求号已用于其他操作")
                previous_revision = prior.revision
                outer.rollback()
                return dict(replayed=True, revision=previous_revision)
            if not period:
                if cmd.action != "stage" or cmd.revision != 0:
                    raise HTTPException(409, "请先导入该月工资")
                period = PayrollPeriod(tenant_id=tid, period=month)
                db.add(period)
                db.flush()
            if period.revision != cmd.revision:
                raise HTTPException(409, "本月已有新操作，请刷新确认")
            success = (
                db.query(PayrollPeriod)
                .filter_by(id=period.id, revision=cmd.revision)
                .update(
                    {PayrollPeriod.revision: cmd.revision + 1},
                    synchronize_session=False,
                )
            )
            if success != 1:
                raise HTTPException(409, "本月已被更新")
            db.refresh(period)
            run = _apply(db, period, actor, can, cmd, source)
            period.status = run.status
            period.current_id = run.id
            db.add(
                PayrollEvent(
                    tenant_id=tid,
                    period_id=period.id,
                    run_id=run.id,
                    revision=period.revision,
                    actor_id=uid,
                    action=cmd.action,
                    request_id=key,
                    digest=hash_value,
                    note=cmd.note,
                )
            )
            db.flush()
            result = dict(
                replayed=False,
                revision=period.revision,
                status=run.status,
                version=run.version,
            )
        outer.commit()
        outer.expire_all()
        return result
    except (IntegrityError, OperationalError) as exc:
        outer.rollback()
        raise HTTPException(
            409, "账期发生并发操作或写入冲突，本次未入账，请刷新核对"
        ) from exc
    except Exception:
        outer.rollback()
        raise


def _apply(db, period, actor, can, cmd, source):
    tid = period.tenant_id
    a = cmd.action
    if a == "stage":
        if not can["prepare"]:
            raise HTTPException(403, "无薪酬制单资格")
        if (
            not cmd.batch
            or cmd.batch.period != period.period
            or period.status not in ("OPEN", "DRAFT", "RETURNED", "REVERSED")
        ):
            raise HTTPException(409, "核对所属月份，已送审或已关账月份不可覆盖")
        data = snapshot(db, tid, cmd.batch, source)
        version = (
            db.query(func.max(PayrollRun.version))
            .filter_by(tenant_id=tid, period_id=period.id)
            .scalar()
            or 0
        )
        run = PayrollRun(
            tenant_id=tid,
            period_id=period.id,
            version=version + 1,
            maker_id=actor.id,
            source=source,
            fingerprint=digest(data),
            data=cipher().encrypt(
                json.dumps(data, ensure_ascii=False, separators=(",", ":"))
            ),
        )
        db.add(run)
        db.flush()
        return run
    if cmd.batch or len(cmd.note) < 2:
        raise ValueError("请填写操作原因或复核意见")
    run = (
        db.query(PayrollRun)
        .filter_by(tenant_id=tid, period_id=period.id, id=period.current_id)
        .one()
    )
    step = CloseMachine(run, db)
    if run.status != period.status:
        raise HTTPException(409, "版本状态异常")
    submitting = a in ("submit", "request_reversal")
    if submitting:
        if not can["prepare"] or (a == "submit" and run.maker_id != actor.id):
            raise HTTPException(403, "只允许制单人送审，或核算人员申请冲销")
        if run.status != ("DRAFT" if a == "submit" else "CLOSED"):
            raise HTTPException(409, "该操作与当前状态不符")
        if not cmd.reviewer_id:
            raise ValueError("请选择独立财务复核人")
        run.reviewer_id = cmd.reviewer_id
    elif not (
        (run.status == "REVIEW" and a in ("withdraw", "approve", "reject"))
        or (
            run.status == "REVERSING"
            and a in ("withdraw", "reverse", "reject_reversal")
        )
    ):
        raise HTTPException(409, "当前版本不能执行该操作")
    data = unseal(run)
    if a in ("approve", "submit"):
        if data["issues"]:
            raise ValueError("本版存在未处理差异，请重新核对导入")
        live = snapshot(db, tid, ImportData.model_validate(data["source"]), run.source)
        if digest(live) != run.fingerprint:
            raise HTTPException(409, "工时、考勤或薪资版本已变化，请退回重新导入")
    if submitting:
        step.transition_to("REVIEW" if a == "submit" else "REVERSING")
        approval.submit(db, period, run, actor, a == "request_reversal")
    else:
        was_reverse = run.status == "REVERSING"
        approval.decide(db, run, actor, a)
        if a in ("approve", "reverse"):
            post(db, period, run, data, actor, a == "reverse")
            if a == "approve":
                run.closed_at = datetime.now()
            step.transition_to("CLOSED" if a == "approve" else "REVERSED")
        else:
            step.transition_to("CLOSED" if was_reverse else "RETURNED")
    return run
