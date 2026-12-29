"""售前逐行核价。以不含税人民币成本和目标毛利率反推未税售价。"""

from datetime import date
from decimal import Decimal, ROUND_HALF_UP, ROUND_CEILING
from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy import inspect

from app.core.sales_permissions import can_manage_sales_opportunity
from app.models.material import BomItem
from app.models.procurement_price_fairness import PpfQuote, PpfRfq
from app.models.purchase import PurchaseOrderItem
from app.models.sales.leads import Opportunity
from app.models.standard_cost import StandardCost
from app.modules.presale.models.presale_ai_quotation import (
    PresaleAIQuotation,
    QuotationVersion,
    QuotationStatus,
    QuotationType,
)
from app.modules.presale.services.project_library import (
    active_bom,
    allowed,
    require_ticket,
    require_modules,
    require_project,
    valid_purchases,
    valid_standards,
    purchase_info,
    standard_info,
    same_material,
    standard_matches,
    tenant,
)

from .line_cost import LineModel, estimate as line_estimate

MODEL = "cost-evidence-v1"
CENT = Decimal("0.01")


class CostLine(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=200)
    unit: str = Field(min_length=1, max_length=20)
    quantity: Decimal = Field(gt=0, max_digits=12, decimal_places=4)
    source: Literal["purchase", "standard", "estimate", "rfq"]
    source_id: int | None = Field(default=None, gt=0)
    bom_item_id: int | None = Field(default=None, gt=0)
    unit_cost: Decimal = Field(gt=0, max_digits=14, decimal_places=4)
    reason: str = Field(default="", max_length=500)
    specification: str | None = Field(default=None, max_length=200)
    category: str = Field(default="材料", min_length=1, max_length=50)
    # 加耗率以净用量为分母。保留净 BOM，正常损耗独立计价。
    loss_rate: Decimal = Field(default=Decimal(0), ge=0, le=1, decimal_places=4)
    loss_reason: str = Field(default="", max_length=300)
    # 工站 / 功能单元，写入方案成本明细供版本对比
    station_group: str | None = Field(default=None, max_length=100)


class CostRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticket_id: int = Field(gt=0)
    line_model: LineModel | None = None
    margin_pct: Decimal = Field(ge=0, lt=100, decimal_places=2)
    tax_pct: Decimal = Field(ge=0, le=100, decimal_places=2)
    items: list[CostLine] = Field(min_length=1, max_length=200)
    tier: QuotationType = QuotationType.STANDARD


class SaveRequest(CostRequest):
    request_id: UUID
    confirmed: Literal[True]


def money(value):
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def _rfq_info(db, user, rfq_id: int) -> dict:
    """校验已定标询比价单，作为核价证据来源。"""
    rfq = (
        db.query(PpfRfq)
        .filter(PpfRfq.id == rfq_id, tenant(PpfRfq, user))
        .first()
    )
    if not rfq or rfq.status != "AWARDED" or rfq.award_unit_price is None:
        raise ValueError("询比价单未定标或不可用")
    if rfq.presale_ticket_id and not allowed(db, user, "presale:rfq:read"):
        if not allowed(db, user, "purchase:read"):
            raise HTTPException(403, "无询比价价格权限")
    quote = None
    if rfq.awarded_quote_id:
        quote = (
            db.query(PpfQuote)
            .filter(
                PpfQuote.id == rfq.awarded_quote_id,
                PpfQuote.rfq_id == rfq.id,
                tenant(PpfQuote, user),
            )
            .first()
        )
    valid_until = rfq.quote_valid_until or (quote.valid_until if quote else None)
    if valid_until and valid_until < date.today():
        raise ValueError("询比价定标报价已过期，请重新询价或刷新核价")
    return {
        "id": rfq.id,
        "rfq_id": rfq.id,
        "name": rfq.material_name,
        "unit": "件",
        "price": str(rfq.award_unit_price),
        "code": rfq.material_code,
        "specification": rfq.specification or "",
        "reference": f"RFQ {rfq.rfq_no}",
        "date": (
            rfq.awarded_at.date().isoformat()
            if rfq.awarded_at
            else (quote.quoted_at.isoformat() if quote and quote.quoted_at else None)
        ),
        "supplier_name": quote.supplier_name if quote else None,
        "quoted_at": quote.quoted_at.isoformat() if quote and quote.quoted_at else None,
        "valid_until": valid_until.isoformat() if valid_until else None,
        "category": "MATERIAL",
    }


def omit_unused_loss(items):
    """新字段未启用时沿用存量核价草稿和命令的幂等摘要。"""
    for item in items:
        if (
            "loss_rate" in item
            and not Decimal(item["loss_rate"])
            and not item.get("loss_reason")
        ):
            item.pop("loss_rate")
            item.pop("loss_reason", None)
        if not item.get("station_group"):
            item.pop("station_group", None)


def resolve_line(db, user, line):
    source = line.source
    bom = None
    evidence = {
        "source": source,
        "source_id": line.source_id,
        "bom_item_id": line.bom_item_id,
    }
    if line.bom_item_id:
        require_modules(db, user, "bom-material", "project")
        if not allowed(db, user, "project:read"):
            raise HTTPException(403, "无权查看历史项目")
        pair = active_bom(db, user).filter(BomItem.id == line.bom_item_id).first()
        if not pair:
            raise ValueError("所选 BOM 行已失效，请重选最新发布版")
        bom, header = pair
        require_project(db, user, header.project_id)
        if (line.name, line.unit) != (bom.material_name, bom.unit):
            raise ValueError("物料或单位与 BOM 不一致")
        evidence.update(
            project_id=header.project_id,
            bom_no=header.bom_no,
            bom_version=header.version,
            material_code=bom.material_code,
            specification=bom.specification,
        )
    if source == "estimate":
        if not line.reason or line.source_id:
            raise ValueError("工程估算需填写取价依据，不能附带其他价格编号")
        evidence.update(reference=line.reason, estimated_by=user.id)
        if line.specification and not bom:
            evidence["specification"] = line.specification
    elif source == "rfq":
        if not line.source_id:
            raise ValueError("缺少询比价单编号")
        info = _rfq_info(db, user, line.source_id)
        if not bom and line.name != info["name"]:
            raise ValueError("名称与询比价单不符")
        if line.specification and info["specification"] and (
            line.specification != info["specification"]
        ):
            raise ValueError("规格与询比价单不一致")
        if Decimal(info["price"]) != line.unit_cost:
            raise ValueError("询比价定标价格已变化，请刷新并重新确认")
        evidence.update(
            reference=info["reference"],
            date=info["date"],
            source_code=info["code"],
            specification=info["specification"] or line.specification,
            supplier_name=info["supplier_name"],
            valid_until=info["valid_until"],
            quoted_at=info["quoted_at"],
            rfq_id=info["rfq_id"],
        )
    else:
        if not line.source_id:
            raise ValueError("缺少价格来源编号")
        if source == "purchase":
            if not allowed(db, user, "purchase:read"):
                raise HTTPException(403, "无采购价格权限")
            pair = (
                valid_purchases(db, user)
                .filter(PurchaseOrderItem.id == line.source_id)
                .first()
            )
            if not pair or (bom and not same_material(bom, pair[0])):
                raise ValueError("采购行不可用，或物料、规格、单位不一致")
            info = purchase_info(*pair)
        else:
            item = (
                valid_standards(db, user)
                .filter(StandardCost.id == line.source_id)
                .first()
            )
            if not item or (bom and not standard_matches(bom, item)):
                raise ValueError("标准成本已过期、停用或与物料不符")
            info = standard_info(item)
            if line.loss_rate and info["category"] not in (
                "MATERIAL",
                "材料",
                "直接材料",
                "物料",
            ):
                raise ValueError("非材料标准成本不能计入正常材料损耗")
        if line.unit != info["unit"] or (not bom and line.name != info["name"]):
            raise ValueError("名称或单位与来源不符")
        if Decimal(info["price"]) != line.unit_cost:
            raise ValueError("来源价格已变化，请刷新并重新确认")
        evidence.update(
            reference=info["reference"],
            date=info["date"],
            source_code=info["code"],
            specification=info["specification"],
            source_project_id=info.get("project_id"),
        )
    if line.station_group:
        evidence["station_group"] = line.station_group
    if line.specification and line.specification != evidence.get("specification"):
        raise ValueError("规格与已选 BOM 或价格依据不一致")
    price = (
        line.unit_cost
        if line.unit_cost != money(line.unit_cost)
        else money(line.unit_cost)
    )
    if price <= 0:
        raise ValueError("成本小于报价最小精度，请改用批量单位")
    return price, evidence


def _check_quantity_storage(db, items):
    """旧 MySQL 和 PostgreSQL 库不允许先写入再静默截断三、四位小数。"""
    if not any(
        line.quantity != money(line.quantity) or line.unit_cost != money(line.unit_cost)
        for line in items
    ):
        return
    connection = db.connection()
    if connection.dialect.name not in {"mysql", "mariadb", "postgresql"}:
        return
    inspector = inspect(connection)
    fields = []
    if any(line.quantity != money(line.quantity) for line in items):
        fields.extend((("quote_items", "qty"), ("presale_solution_cost", "quantity")))
    if any(line.unit_cost != money(line.unit_cost) for line in items):
        fields.extend(
            (("quote_items", "cost"), ("presale_solution_cost", "unit_price"))
        )
    for table, field in fields:
        column = next(
            (c["type"] for c in inspector.get_columns(table) if c["name"] == field),
            None,
        )
        scale = getattr(column, "scale", None)
        if (
            scale is None
            and connection.dialect.name == "postgresql"
            and getattr(column, "asdecimal", False)
        ):
            continue
        if scale is None or scale < 4:
            raise HTTPException(
                503,
                "请完成 20261223_payroll_cost 单位成本精度迁移"
                if field in ("unit_price", "cost")
                else "当前数据库不支持四位小数数量，请完成 20261222_presale_quantity 迁移后重试",
            )


def calculate(db, user, request):
    require_modules(db, user, "project", "cost-finance")
    ticket = require_ticket(db, user, request.ticket_id)
    _check_quantity_storage(db, request.items)
    rows = []
    losses = []
    cost = subtotal = Decimal(0)
    bom_ids = set()
    for idx, line in enumerate(request.items, 1):
        if line.bom_item_id:
            if line.bom_item_id in bom_ids:
                raise ValueError(f"第{idx}行重复引用同一 BOM 行，请合并数量")
            bom_ids.add(line.bom_item_id)
        try:
            unit_cost, proof = resolve_line(db, user, line)
        except ValueError as exc:
            raise ValueError(f"第{idx}行：{exc}") from exc
        raw_price = unit_cost * 100 / (100 - request.margin_pct)
        unit_price = money(raw_price)
        # 低单价大批量可能因按分舍入显著跌破目标。普通核价仍按销售单价报价。
        if (
            unit_cost != money(unit_cost)
            and unit_price * (100 - request.margin_pct) < unit_cost * 100
        ):
            unit_price = raw_price.quantize(CENT, rounding=ROUND_CEILING)
        line_total = money(unit_price * line.quantity)
        line_cost = money(unit_cost * line.quantity)
        if min(line_total, line_cost) <= 0 or unit_price >= 10**10:
            raise ValueError(f"第{idx}行金额超出报价精度")
        cost += line_cost
        subtotal += line_total
        rows.append(
            dict(
                name=line.name,
                unit=line.unit,
                quantity=str(line.quantity),
                category=line.category,
                unit_cost=str(unit_cost),
                source_price=str(line.unit_cost),
                cost_total=str(line_cost),
                unit_price=str(unit_price),
                total_price=str(line_total),
                evidence=proof,
                description=proof.get("specification") or "",
            )
        )
        if line.loss_reason and not line.loss_rate:
            raise ValueError(f"第{idx}行填写了损耗依据，请核对损耗率")
        if line.loss_rate:
            if line.category not in ("材料", "直接材料", "MATERIAL", "物料"):
                raise ValueError(f"第{idx}行只有材料净用量可单列正常损耗")
            basis = line.loss_reason or (
                line.reason if line.source == "estimate" else ""
            )
            if not basis:
                raise ValueError(f"第{idx}行请说明材料正常损耗的取值依据")
            amount = money(line.quantity * unit_cost * line.loss_rate)
            price = (amount * 100 / (100 - request.margin_pct)).quantize(
                CENT, rounding=ROUND_CEILING
            )
            if amount < CENT or price >= 10**10:
                raise ValueError(f"第{idx}行损耗金额超出精度，请按整批计价")
            losses.append(
                dict(
                    name=f"材料正常损耗 · {line.name}"[:200],
                    unit="项",
                    quantity="1",
                    category="材料损耗",
                    unit_cost=str(amount),
                    source_price=str(amount),
                    cost_total=str(amount),
                    unit_price=str(price),
                    total_price=str(price),
                    evidence=dict(
                        source="estimate",
                        estimated_by=user.id,
                        net_line=idx,
                        loss_rate=str(line.loss_rate),
                        reference=f"第{idx}行净用量 × {line.loss_rate * 100:.2f}% · {basis}"[
                            :500
                        ],
                    ),
                    description="",
                )
            )
            cost += amount
            subtotal += price
    # 追加在原始各行之后，以保留交接 BOM 和重新打开的核价表的行对应关系。
    rows.extend(losses)
    if len(rows) > 200:
        raise ValueError("包含正常损耗后的核价清单超过 200 项，请合并同类项目")
    model_result = {}
    if request.line_model:
        from .line_history import samples

        model = request.line_model
        history = (
            samples(db, user, model.profile, ticket.project_id)
            if model.use_history
            else []
        )
        details = line_estimate(
            model, cost, request.margin_pct, request.tax_pct, history
        )
        if (
            isinstance(request, SaveRequest)
            and model.use_history
            and not model.history_token
        ):
            raise ValueError("请先预览并确认本次历史样本版本")

        def increment(name, amount, category, proof):
            if not Decimal(amount):
                return
            rows.append(
                dict(
                    name=name,
                    unit="项",
                    quantity="1",
                    category=category,
                    unit_cost=amount,
                    source_price=amount,
                    cost_total=amount,
                    unit_price="0",
                    total_price="0",
                    description="",
                    evidence=dict(
                        source="estimate",
                        reference=proof,
                        estimated_by=user.id,
                        model=details["version"],
                    ),
                )
            )

        for p in details["phases"]:
            increment(
                p["stage"] + " · " + p["name"], p["total"], "交付阶段", p["evidence"]
            )
        increment(
            "工程实施补充投入",
            details["residual"],
            "工程校准",
            "基础偏差校准，已剔除事件损失",
        )
        buffer = money(
            Decimal(details["selected"])
            - Decimal(details["base"])
            - Decimal(details["residual"])
        )
        increment(
            "项目交付保障",
            str(buffer),
            "交付储备",
            "按线体成本模型的已选情景核定，详见内部核价依据",
        )
        if len(rows) > 200:
            raise ValueError("包含阶段及风险行后的核价清单超过 200 项，请合并同类项目")
        cost = Decimal(details["selected"])
        subtotal = Decimal(details["offer"]["net"])
        total = Decimal(0)
        for r in rows:
            unit = money(Decimal(r["unit_cost"]) * subtotal / cost)
            value = money(unit * Decimal(r["quantity"]))
            if min(value, unit) <= 0 or unit >= 10**10:
                raise ValueError("分项销售单价超出精度，请核对数量或改按整批计价")
            total += value
            r.update(unit_price=str(unit), total_price=str(value))
        if subtotal != total:
            singles = [r for r in rows if Decimal(r["quantity"]) == 1]
            anchor = max(singles, key=lambda r: Decimal(r["total_price"]), default=None)
            if not anchor or Decimal(anchor["total_price"]) + subtotal - total <= 0:
                raise ValueError(
                    "逐项销售价取整无法匹配选定总价，请将一项工程服务按整项计价后再核对"
                )
            corrected = money(Decimal(anchor["total_price"]) + subtotal - total)
            anchor.update(total_price=str(corrected), unit_price=str(corrected))
            details["distribution_adjustment"] = dict(
                item=anchor["name"], amount=str(subtotal - total)
            )
        if (
            sum(Decimal(r["cost_total"]) for r in rows) != cost
            or sum(Decimal(r["total_price"]) for r in rows) != subtotal
        ):
            raise ValueError("模型与报价行合计不一致")
        model_result["line_model"] = details
    tax = money(subtotal * request.tax_pct / 100)
    if subtotal + tax >= 10**10:
        raise ValueError("报价超出金额范围")
    return dict(
        ticket_id=ticket.id,
        ticket_no=ticket.ticket_no,
        customer_id=ticket.customer_id,
        opportunity_id=ticket.opportunity_id,
        items=rows,
        cost_total=str(cost),
        subtotal=str(subtotal),
        tax=str(tax),
        total=str(subtotal + tax),
        tax_pct=str(request.tax_pct),
        target_margin_pct=str(request.margin_pct),
        gross_margin=str(money((subtotal - cost) * 100 / subtotal)),
        profit=str(subtotal - cost),
        tier=request.tier.value,
        **model_result,
    )


def save_draft(db, user, request):
    """只写入当前事务。由外层业务入口统一决定是否提交。"""
    number = "COST-" + request.request_id.hex
    payload = request.model_dump(mode="json")
    omit_unused_loss(payload["items"])
    if not request.line_model:
        payload.pop("line_model", None)
    # 兼容旧版核价请求。未指定的新字段不改变幂等比较结果。
    for item in payload["items"]:
        if item.get("specification") is None:
            item.pop("specification", None)

    def replay():
        found = (
            db.query(PresaleAIQuotation)
            .filter(
                PresaleAIQuotation.quotation_number == number,
                tenant(PresaleAIQuotation, user),
                PresaleAIQuotation.created_by == user.id,
            )
            .first()
        )
        if not found:
            return None
        snapshot = get_snapshot(db, found)
        if snapshot["request"] != payload:
            raise HTTPException(409, "该提交编号已保存其他内容，请刷新")
        return dict(id=found.id, number=number, **snapshot["calculation"])

    require_ticket(db, user, request.ticket_id)
    existing = replay()
    if existing:
        return existing
    result = calculate(db, user, request)
    if request.line_model:
        from .lifecycle.planning import margin_policy

        net = Decimal(result["subtotal"])
        full = Decimal(result["cost_total"])
        if margin_policy((net - full) * 100 / net)["level"] == "below":
            raise ValueError("采用报价低于本公司毛利下限，请先重新核价")
    draft = PresaleAIQuotation(
        presale_ticket_id=request.ticket_id,
        customer_id=result["customer_id"],
        tenant_id=user.tenant_id,
        quotation_number=number,
        quotation_type=request.tier,
        items=result["items"],
        subtotal=Decimal(result["subtotal"]),
        tax=Decimal(result["tax"]),
        discount=0,
        total=Decimal(result["total"]),
        created_by=user.id,
        status=QuotationStatus.DRAFT,
        version=1,
        ai_model=MODEL,
        validity_days=30,
        notes="逐项核价 · 待销售审批",
    )
    connection = db.connection()
    if connection.dialect.name == "sqlite":
        # sqlite3 传统事务模式下，SELECT 不一定发出 BEGIN。孤立的 SAVEPOINT
        # 在 RELEASE 时会提前提交，必须先确认已经存在物理外层事务。
        driver = connection.connection.driver_connection
        if not driver.in_transaction:
            connection.exec_driver_sql("BEGIN")
    try:
        # 只回滚本次插入。rollback_only 内层 Session 的 rollback() 会撤销主流程已占用的版本。
        with db.begin_nested():
            db.add(draft)
            db.flush()
            db.add(
                QuotationVersion(
                    quotation_id=draft.id,
                    tenant_id=user.tenant_id,
                    version=1,
                    snapshot_data={
                        "request": payload,
                        "calculation": result,
                        "status": "draft",
                        "quotation_number": number,
                    },
                    changed_by=user.id,
                    change_summary="成本依据与报价快照",
                )
            )
            db.flush()
    except IntegrityError as exc:
        previous = replay()
        if previous:
            return previous
        raise HTTPException(
            409, "核价记录发生冲突，未保存本次草稿，请刷新后重试"
        ) from exc
    return dict(id=draft.id, number=number, **result)


def get_snapshot(db, draft):
    if draft.ai_model != MODEL:
        raise ValueError("尚未逐项核价，请在售前工作台核对成本后另存草稿")
    version = (
        db.query(QuotationVersion)
        .filter(
            QuotationVersion.quotation_id == draft.id,
            QuotationVersion.tenant_id == draft.tenant_id,
            QuotationVersion.version == draft.version,
        )
        .one_or_none()
    )
    if (
        not version
        or not isinstance(version.snapshot_data, dict)
        or not version.snapshot_data.get("calculation")
    ):
        raise ValueError("报价缺少成本快照，请重新核价")
    return version.snapshot_data


def verified_calculation(db, user, draft):
    snapshot = get_snapshot(db, draft)
    req = SaveRequest.model_validate(snapshot["request"])
    if (
        req.ticket_id != draft.presale_ticket_id
        or draft.created_by != user.id
        or draft.tenant_id != user.tenant_id
    ):
        raise ValueError("请由原核价人按原工单确认")
    result = calculate(db, user, req)
    if (
        snapshot["calculation"] != result
        or draft.items != result["items"]
        or draft.discount
        or any(
            getattr(draft, k) != Decimal(result[k])
            for k in ("subtotal", "tax", "total")
        )
    ):
        raise ValueError("成本来源或工单已变化，请重新核价")
    return result


def sales_context(db, user, draft, opportunity_id):
    ticket = require_ticket(db, user, draft.presale_ticket_id)
    if (
        opportunity_id
        and ticket.opportunity_id
        and opportunity_id != ticket.opportunity_id
    ):
        raise ValueError("商机与售前工单不一致")
    oid = ticket.opportunity_id or opportunity_id
    if not oid:
        raise ValueError("转销售报价前须关联商机")
    opportunity = (
        db.query(Opportunity)
        .filter(Opportunity.id == oid, tenant(Opportunity, user))
        .first()
    )
    if not opportunity or not can_manage_sales_opportunity(db, user, opportunity):
        raise ValueError("商机不存在或不可管理")
    if not opportunity.customer_id or any(
        c and c != opportunity.customer_id
        for c in (ticket.customer_id, draft.customer_id)
    ):
        raise ValueError("客户与关联商机不一致")
    return opportunity
