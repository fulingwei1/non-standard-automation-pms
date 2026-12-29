"""按可见项目做证据检索，推荐经终验验证的模块，生成工程草案。"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from decimal import Decimal

from sqlalchemy import or_

from app.core.config import settings
from app.models.acceptance import AcceptanceIssue, AcceptanceOrder
from app.models.material import BomHeader
from app.models.project import Project
from app.models.standard_cost import StandardCost
from app.models.timesheet import Timesheet
from app.modules.presale.models.core import PresaleSolution
from app.modules.presale.models.presale_knowledge_case import PresaleKnowledgeCase
from app.modules.presale.services import project_library as library
from .requirements import EQUIPMENT, normalize
from .concepts import draft_components, technical_outline

LABOR_GROUPS = [
    ("机械设计", "机械|结构|制图|工装设计|夹具设计"),
    ("电气设计", "电气|电控|接线|配盘"),
    ("软件开发", "软件|程序|算法|PLC|MES|上位机"),
    ("现场服务", "现场|出差|驻场|客户|售后"),
    ("装配调试", "调试|装配|联调|安装|组装"),
]


def tokens(text):
    text = normalize(str(text or ""))
    terms = re.findall(r"[a-z]+\d*|\d+(?:\.\d+)?|[\u4e00-\u9fff]+", text)
    result = set()
    for t in terms:
        if not t:
            continue
        if "\u4e00" <= t[0] <= "\u9fff":
            result.update(t[i : i + 2] for i in range(len(t) - 1))
        elif len(t) > 1:
            result.add(t)
    return result - {
        "设备",
        "测试",
        "项目",
        "方案",
        "产品",
        "系统",
        "标准",
        "功能",
        "检测",
        "工位",
        "接口",
        "要求",
        "工程",
        "自动",
        "售前",
        "确认",
        "适用",
    }


def _codes(text):
    return {x.upper() for x in re.findall(EQUIPMENT, text or "", re.I)}


def _overlap(a, b, weights):
    if not a or not b:
        return 0

    def norm(words):
        return math.sqrt(sum(weights[t] ** 2 for t in words))

    return sum(weights[t] ** 2 for t in a & b) / (norm(a) * norm(b))


def _line_key(item):
    return (item.material_code.strip(), (item.specification or "").strip(), item.unit)


def _confirmed_projects(db, user, ids):
    final = set()
    blocked = set()
    if not ids:
        return final, blocked
    # 与复盘一致，以最近一张未作废的终验单为准。重验中、终验不合格均不可复用。
    rows = (
        db.query(
            AcceptanceOrder.project_id,
            AcceptanceOrder.status,
            AcceptanceOrder.overall_result,
        )
        .filter(
            library.tenant(AcceptanceOrder, user),
            AcceptanceOrder.project_id.in_(ids),
            AcceptanceOrder.acceptance_type == "FINAL",
            or_(
                AcceptanceOrder.status.is_(None),
                AcceptanceOrder.status.notin_(("CANCELLED", "VOID")),
            ),
        )
        .order_by(AcceptanceOrder.id.desc())
    )
    seen = set()
    for pid, status, result in rows:
        if pid not in seen and status == "COMPLETED" and result == "PASSED":
            final.add(pid)
        seen.add(pid)
    problems = (
        db.query(AcceptanceOrder.project_id)
        .join(AcceptanceIssue, AcceptanceIssue.order_id == AcceptanceOrder.id)
        .filter(
            library.tenant(AcceptanceOrder, user),
            library.tenant(AcceptanceIssue, user),
            AcceptanceOrder.project_id.in_(ids),
            AcceptanceIssue.is_blocking.is_(True),
            or_(AcceptanceIssue.status.is_(None), AcceptanceIssue.status != "CLOSED"),
        )
    )
    blocked.update(pid for (pid,) in problems)
    return final, blocked


def matches(db, user, values, exclude_id=None, limit=8):
    """设备类型、产品、技术关键词共同打分。每个项目只计一次。"""
    from .access import demand

    demand(db, user, "knowledge:read", "project:read", "acceptance:read")
    library.require_modules(db, user, "bom-material")
    query = library.business_projects(library.visible_projects(db, user))
    if exclude_id:
        query = query.filter(Project.id != exclude_id)
    projects = query.with_entities(
        Project.id,
        Project.project_name,
        Project.project_code,
        Project.product_category,
        Project.requirements,
        Project.industry,
        Project.stage,
    ).all()
    if not projects:
        return []
    scoped = query.with_entities(Project.id)
    descriptions = defaultdict(list)
    for c in db.query(PresaleKnowledgeCase).filter(
        library.tenant(PresaleKnowledgeCase, user),
        PresaleKnowledgeCase.source_project_id.in_(scoped),
        library.visible_case_rule(db, user),
    ):
        descriptions[c.source_project_id].extend(
            [c.case_name, c.project_summary, c.technical_highlights, c.equipment_type]
        )
    for s in db.query(PresaleSolution).filter(
        library.tenant(PresaleSolution, user),
        PresaleSolution.project_id.in_(scoped),
        PresaleSolution.review_status == "APPROVED",
    ):
        descriptions[s.project_id].extend(
            [s.name, s.test_type, s.solution_overview, s.requirement_summary]
        )
    texts = {
        p.id: " ".join(
            str(t)[:1500]
            for t in [p.project_name, p.product_category, p.requirements, p.industry]
            + descriptions[p.id]
            if t
        )
        for p in projects
    }
    docs = {pid: tokens(text) for pid, text in texts.items()}
    terms = tokens(
        " ".join(
            values.get(k, "")
            for k in ("product", "process", "equipment", "interface", "accuracy")
        )
    )
    freq = Counter(t for words in docs.values() for t in words)
    weights = defaultdict(lambda: 1 + math.log(1 + len(docs)))
    for token, count in freq.items():
        weights[token] = 1 + math.log((1 + len(docs)) / (1 + count))
    target_codes = _codes(values["equipment"])
    product = tokens(values["product"])
    ranked = []
    for p in projects:
        d = docs[p.id]
        matched = sorted(terms & d, key=lambda t: (-weights[t], t))[:7]
        eq = _codes((p.product_category or "") + " " + p.project_name)
        if not eq:
            eq = _codes(texts[p.id])
        same = (
            bool(target_codes & eq)
            if target_codes
            else normalize(values["equipment"]) in normalize(texts[p.id])
        )
        if not same and not (product & d or len(matched) >= 2):
            continue
        score = round(
            45 * same
            + 35 * _overlap(terms, d, weights)
            + 20 * _overlap(product, d, weights),
            1,
        )
        if not score:
            continue
        ranked.append(
            dict(
                id=p.id,
                code=p.project_code,
                name=p.project_name,
                stage=p.stage,
                industry=p.industry,
                score=score,
                matching_type=same,
                matched=matched,
            )
        )
    ranked.sort(key=lambda r: (-r["score"], -r["id"]))
    ranked = ranked[:limit]
    ids = [p["id"] for p in ranked]
    accepted, blocked = _confirmed_projects(db, user, ids)
    headers = defaultdict(dict)
    used = defaultdict(set)
    lines = (
        library.active_bom(db, user)
        .filter(BomHeader.project_id.in_(ids))
        .order_by(BomHeader.id)
    )
    for item, bom in lines:
        module = headers[bom.project_id].setdefault(
            bom.id,
            dict(
                id=bom.id,
                number=bom.bom_no,
                version=bom.version,
                name=bom.bom_name,
                components=[],
            ),
        )
        module["components"].append(item)
        if bom.project_id in accepted - blocked:
            used[_line_key(item)].add(bom.project_id)
    for entry in ranked:
        pid = entry["id"]
        entry.update(accepted=pid in accepted, blocked=pid in blocked, modules=[])
        for module in headers[pid].values():
            components = module.pop("components")
            if not components:
                continue
            reusable = (
                entry["matching_type"] and entry["accepted"] and not entry["blocked"]
            )
            module.update(
                recommended=reusable,
                count=len(components),
                shared_count=sum(len(used[_line_key(x)]) >= 2 for x in components),
                examples=[str(x.material_name) for x in components[:5]],
            )
            entry["modules"].append(module)
    return ranked


def verify_modules(db, user, plan):
    """重验、阻塞和 BOM 变更后，已有草稿不能继续沿用原成熟度结论。"""
    ref = plan.get("reference")
    if not ref:
        return
    from .access import demand

    demand(db, user, "project:read", "knowledge:read", "acceptance:read")
    pid = ref["id"]
    library.require_project(db, user, pid)
    good, blocked = _confirmed_projects(db, user, [pid])
    if pid not in good or pid in blocked:
        raise ValueError("参考项目的终验或阻塞状态已变化，请重新选择模块")
    modules = {m["id"] for m in plan["modules"]}
    rows = library.active_bom(db, user).filter(
        BomHeader.project_id == pid, BomHeader.id.in_(modules)
    )
    current = {
        (
            line.id,
            bom.bom_no,
            bom.version,
            line.material_code,
            line.material_name,
            line.specification,
            line.unit,
            Decimal(line.quantity),
        )
        for line, bom in rows
    }
    original = {
        (
            line["bom_item_id"],
            line["number"],
            line["version"],
            line["code"],
            line["name"],
            line["specification"],
            line["unit"],
            Decimal(line["quantity"]),
        )
        for line in plan["materials"]
    }
    if not current or current != original:
        raise ValueError("参考项目已发布 BOM 发生变化，请退回重选模块")


def _historical_labor(db, user, pid):
    buckets = defaultdict(Decimal)
    if not pid or not library.allowed(db, user, "timesheet:read"):
        return {}
    rows = db.query(
        Timesheet.task_name, Timesheet.department_name, Timesheet.hours
    ).filter(
        library.tenant(Timesheet, user),
        Timesheet.project_id == pid,
        Timesheet.rd_project_id.is_(None),
        Timesheet.status == "APPROVED",
        Timesheet.hours > 0,
    )
    for task, dept, hours in rows:
        name = next(
            (
                label
                for label, rg in LABOR_GROUPS
                if re.search(rg, f"{task or ''} {dept or ''}", re.I)
            ),
            "其他工程工时",
        )
        buckets[name] += hours
    return dict(buckets)


def _labor(db, user, pid, scale, module_count):
    hours = _historical_labor(db, user, pid)
    if hours:
        basis = "参考项目已审批工时合计 × 复用系数，需核对适用范围"
    else:
        # 每项均须人工确认，不能作为已投入工时或固定公司定额。
        hours = {
            "机械设计": 8 * module_count,
            "电气设计": 6 * module_count,
            "软件开发": 8 * module_count,
            "装配调试": 10 * module_count,
            "现场服务": 8,
        }
        basis = f"无可用已审批工时。初步假设每模块机械 8、电气 6、软件 8、装调 10 小时，现场 8 小时/项目，共 {module_count} 个模块，再乘复用系数"
    rates = {}
    for std in (
        library.valid_standards(db, user)
        .filter(
            StandardCost.cost_category == "LABOR",
            StandardCost.unit.in_(["小时", "h", "H", "工时"]),
        )
        .order_by(StandardCost.effective_date.desc(), StandardCost.id.desc())
    ):
        rates.setdefault(std.cost_name, library.standard_info(std))
    rows = []
    for name, qty in hours.items():
        rate = rates.get(name) or rates.get(name + "工时")
        rows.append(
            dict(
                name=rate["name"] if rate else name,
                category="人工",
                quantity=str((Decimal(qty) * scale).quantize(Decimal("0.01"))),
                unit=rate["unit"] if rate else "小时",
                reference_hours=str(qty),
                standard=rate,
                source="standard" if rate else "estimate",
                source_id=rate["id"] if rate else None,
                unit_cost=rate["price"] if rate else None,
            )
        )
    return rows, basis


def _material(line):
    price = line.get("purchase") or line.get("standard")
    has_price = bool(price)
    return dict(
        name=line["name"],
        category="材料",
        quantity=str(Decimal(line["quantity"]).normalize()),
        unit=line["unit"] or "件",
        bom_item_id=line["id"],
        number=line["number"],
        version=line["version"],
        specification=line["specification"],
        code=line["code"],
        purchase=line["purchase"],
        standard=line["standard"],
        kind=line["kind"],
        group=line.get("group") or "",
        source="purchase"
        if line["purchase"]
        else ("standard" if line["standard"] else "estimate"),
        source_id=price["id"] if price else None,
        unit_cost=price["price"] if price else None,
        price_status=None if has_price else "待询价",
    )


def propose(db, user, values, reference_id, module_ids, scale, exclude_id=None):
    if len(set(module_ids)) != len(module_ids):
        raise ValueError("同一模块不可重复带入")
    modules = []
    materials = []
    risks = []
    reference = None
    if reference_id:
        reference = next(
            (
                x
                for x in matches(db, user, values, exclude_id)
                if x["id"] == reference_id
            ),
            None,
        )
        if not reference:
            raise ValueError("历史项目不在本次可见匹配结果内")
        modules = [
            m
            for m in reference.pop("modules")
            if m["id"] in module_ids and m["recommended"]
        ]
        if not modules or len(modules) != len(module_ids):
            raise ValueError("请选择同类、终验通过且无未闭环阻塞的已发布模块")
        dossier = library.dossier(db, user, reference_id)
        selected = {(m["number"], m["version"]) for m in modules}
        materials = [
            _material(line)
            for line in dossier["bom"]
            if (line["number"], line["version"]) in selected
        ]
        if len(materials) != sum(m["count"] for m in modules):
            raise ValueError("BOM 版本出现变化或存在重号，请重新选择")
        reviewed = dossier.get("reviewed_cost")
        if reviewed:
            if reviewed["changed"]:
                risks.append("参考项目的实际成本在复盘后已变化，需重新核对。")
            elif Decimal(reviewed["cost_deviation"]) > 0:
                risks.append(
                    "参考项目交付复盘显示实际成本超过原核价。请核对本次估算是否覆盖当时的超支原因。"
                )
        for i in (dossier["issues"] or [])[:6]:
            risks.append(
                f"历史验收 {i['number']} · {i['title']}。复核措施：{i.get('solution') or '需重新评估'}"
            )
        for c in dossier["cases"][:3]:
            if c.get("lessons"):
                risks.append(f"案例 #{c['id']} · {c['lessons'][:260]}")
    else:
        if module_ids:
            raise ValueError("请选择模块来源项目")
        modules, materials = draft_components(values)
        risks.append(
            "尚无成熟模块来源。初步 BOM 仅用于选型，需逐项确认规格、数量、适用边界及客户供货范围。"
        )
    if len(materials) > 180:
        raise ValueError("选中模块的明细超过 180 行，请缩小复用范围，避免截断")
    labor, basis = _labor(db, user, reference_id, scale, len(modules))
    if any(not line.get("unit_cost") for line in materials + labor):
        risks.append("部分物料或人工缺少可用的价格来源，须核实工程估算及依据。")
    if "无可用" in basis:
        risks.append("工时按概算规则生成，请逐项评估，不得作为实际投入。")
    risks.append(
        f"核对节拍与精度能否同时满足：{values['cycle']}、{values['accuracy']}。"
    )
    risks.append(f"核实现场与安全边界：{values['site']}；{values['safety']}。")
    if re.search("高压|绝缘|耐压|大电流|激光|机器人", str(values)):
        risks.append("存在专项安全评审项。须记录风险评估及负责工程师确认依据。")
    if reference and len(labor) < 3:
        risks.append(
            "参考项目的已审批工时覆盖工种较少。请核实机械、电气、软件、装调和现场服务是否漏估。"
        )
    if not values.get("power") or not values.get("stations"):
        risks.append("工位数量或供电、气源条件未明确，请记录待确认项及成本影响。")
    if re.search("MES|CAN|EtherCAT|扫码|追溯", values["interface"], re.I):
        risks.append("确认客户接口文档、联调环境和异常数据补传的责任范围。")
    if values.get("delivery"):
        risks.append(
            "核对承诺交期、外购物料周期与客户交付要求：" + values["delivery"][:180]
        )
    return dict(
        reference=reference,
        modules=modules,
        overview=technical_outline(values, modules, reference),
        materials=materials,
        labor=labor,
        hour_basis=basis,
        scale=str(scale),
        risks=risks,
    )


def margin_policy(margin):
    minimum = Decimal(str(settings.SALES_GROSS_MARGIN_THRESHOLD))
    warning = Decimal(str(settings.SALES_GROSS_MARGIN_WARNING))
    percent = Decimal(str(margin))
    return dict(
        minimum=str(minimum),
        warning=str(warning),
        level="below"
        if percent < minimum
        else "warning"
        if percent < warning
        else "normal",
    )
