"""非标线体工程估算。按核定清单、阶段人天及风险事件复算，金额使用未税人民币。
历史校准仅使用完工且来源可复核的样本。未观察到的样本不能当成零变更。
"""

from __future__ import annotations
from collections import defaultdict
from decimal import Decimal, ROUND_CEILING
from statistics import median
from typing import Annotated, Literal
from pydantic import Field, StrictBool, model_validator
from app.services.payroll_cost.rules import Input, money, digest

Money = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]
Hours = Annotated[Decimal, Field(ge=0, le=100000, decimal_places=2)]
Ratio = Annotated[Decimal, Field(ge=0, le=100, decimal_places=2)]
Qty = Annotated[int, Field(ge=0, le=5000, strict=True)]
Rate = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=4)]
Cause = Literal[
    "CUSTOMER", "DESIGN", "INTEGRATION", "SUPPLY", "SITE", "ACCEPTANCE", "OTHER"
]
CAUSES = dict(
    CUSTOMER="客户产品或规格变更",
    DESIGN="内部设计返工",
    INTEGRATION="整线联调与节拍",
    SUPPLY="供应及替代件",
    SITE="现场未就绪与待料",
    ACCEPTANCE="爬坡和验收整改",
    OTHER="其他未预见事项",
)
STAGES = dict(
    UNIT="单站装调",
    FAT="厂内整线联调及预验收",
    SITE="进场安装与接口联调",
    RAMP="试产爬坡",
    SAT="终验整改及培训",
    PM="项目管理",
    SUPPORT="驻场与质保支持",
    DESIGN="一次性工程设计",
)
VERSION = "LINE-1.0"
ZERO = Decimal(0)
MAX_AMOUNT = Decimal("10000000000")


def bounded(value):
    if abs(value) >= MAX_AMOUNT:
        raise ValueError("线体测算金额超出报价存储范围，请检查输入单位")
    return money(value)


def text_money(value):
    return format(money(value), ".2f")


def percent(n, d):
    return text_money(Decimal(100) * n / d) if d else None


class Profile(Input):
    family: str = Field(min_length=2, max_length=60)
    stations: int = Field(ge=1, le=10000, strict=True)
    variants: int = Field(ge=1, le=10000, strict=True)
    interfaces: Qty
    maturity: Literal["NEW", "ADAPT", "REPEAT"]
    location: Literal["LOCAL", "DOMESTIC", "OVERSEAS"]
    cycle_seconds: Decimal = Field(gt=0, max_digits=11, decimal_places=3)
    # 填工程可比工艺族，例如动力电池 EOL 线。同名产品仍需按节拍和首次开发情况区分。


class Effort(Input):
    people: Qty = 0
    work_days: Hours = ZERO
    calendar_days: Qty = 0
    nights: Qty = 0
    trips: Qty = 0
    hours_per_day: Decimal = Field(default=Decimal(8), gt=0, le=24, decimal_places=2)
    hourly: Rate = ZERO
    overtime_hours: Hours = ZERO
    overtime_rate: Rate = ZERO
    per_diem: Money = ZERO
    hotel: Money = ZERO
    return_fare: Money = ZERO
    fixed: Money = ZERO

    @model_validator(mode="after")
    def check(self):
        if not self.people and any(
            (
                self.work_days,
                self.calendar_days,
                self.nights,
                self.trips,
                self.overtime_hours,
            )
        ):
            raise ValueError("请填写该阶段投入人数")
        if (self.nights and not self.hotel) or (self.trips and not self.return_fare):
            raise ValueError("已填住宿晚数或往返次数，请填写对应单价，包干费用只填一次")
        if (
            (self.hotel and not self.nights)
            or (self.return_fare and not self.trips)
            or (self.per_diem and not self.calendar_days)
            or (self.hourly and not self.work_days)
            or (self.overtime_rate and not self.overtime_hours)
        ):
            raise ValueError("存在单价没有对应工作量，请核对人天、加班、住宿与往返次数")
        if self.work_days > self.calendar_days or self.nights > self.calendar_days:
            raise ValueError("工作日和住宿晚数不能大于本阶段日历天数")
        if self.work_days and not self.hourly:
            raise ValueError("有工作日时须填写核定小时成本")
        if self.overtime_hours and (not self.overtime_rate or not self.work_days):
            raise ValueError("加班请填写工作日和全额小时成本")
        if (
            self.overtime_hours + self.hours_per_day * self.work_days
            > 24 * self.work_days
        ):
            raise ValueError("每天基础与加班工时之和超过 24 小时")
        return self

    def build(self):
        basic = self.people * self.work_days * self.hours_per_day
        extra = self.people * self.overtime_hours
        values = dict(
            regular=bounded(basic * self.hourly),
            overtime=bounded(extra * self.overtime_rate),
            hotel=bounded(self.people * self.nights * self.hotel),
            daily=bounded(self.people * self.calendar_days * self.per_diem),
            trips=bounded(self.people * self.trips * self.return_fare),
            fixed=self.fixed,
        )
        return dict(
            hours=format(basic + extra, "f"),
            person_days=str(self.people * self.work_days),
            stay_days=self.people * self.calendar_days,
            total=text_money(bounded(sum(values.values()))),
            **{k: text_money(v) for k, v in values.items()},
        )


class Phase(Effort):
    stage: Literal["UNIT", "FAT", "SITE", "RAMP", "SAT", "PM", "SUPPORT", "DESIGN"]
    name: str = Field(min_length=1, max_length=80)
    evidence: str = Field(min_length=2, max_length=250)


class Event(Effort):
    cause: Cause
    event: str = Field(min_length=2, max_length=100)
    probability: Ratio
    response: str = Field(min_length=2, max_length=280)
    stress: StrictBool = True
    # 同一编号表示互斥的结局，例如留守和撤场。不同编号可同时发生。
    exclusive_group: str = Field(default="", max_length=30)


class Funding(Input):
    balance: Money
    annual_pct: Ratio
    days: Qty
    note: str = Field(min_length=2, max_length=120)


class LineModel(Input):
    profile: Profile
    phases: list[Phase] = Field(default_factory=list, max_length=32)
    events: list[Event] = Field(default_factory=list, max_length=40)
    funding: list[Funding] = Field(default_factory=list, max_length=24)
    fixed_expense: Money = ZERO
    sales_pct: Ratio = ZERO
    customer_price: Money | None = None
    price_includes_tax: StrictBool = False
    use_history: StrictBool = True
    scope_note: str = Field(min_length=4, max_length=500)
    scope_checked: StrictBool
    strategy: Literal["EXPECTED", "STRESS"] = "EXPECTED"
    quote_mode: Literal["TARGET", "CAP"] = "TARGET"
    history_token: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def valid(self):
        if not self.scope_checked:
            raise ValueError("请确认新增成本与原清单不重复")
        if self.quote_mode == "CAP" and not self.customer_price:
            raise ValueError("采用客户价格时，请先填入限价")
        if self.customer_price is not None and not self.customer_price:
            raise ValueError("客户限价须大于 0")
        if self.sales_pct >= 100:
            raise ValueError("销售费用率应小于 100%")
        if not self.events and not self.use_history:
            raise ValueError("请至少评估一个风险事件或参考历史样本")
        if len({(r.stage, r.name) for r in self.phases}) != len(self.phases) or len(
            {r.event for r in self.events}
        ) != len(self.events):
            raise ValueError("同一阶段同一工种、同一风险事件只能登记一次")
        group_prob = defaultdict(Decimal)
        stressed = set()
        for row in self.events:
            group = row.exclusive_group
            if not group:
                continue
            group_prob[group] += row.probability
            if group_prob[group] > 100:
                raise ValueError("互斥情景合计概率不能超过百分之百")
            if row.stress:
                if group in stressed:
                    raise ValueError("压力测算中每个互斥组只能选择一个结局")
                stressed.add(group)
        return self


def comparable(a, b):
    """工艺族、技术成熟度与驻场区域须相同。工位、节拍、产品数与接口数限定相近区间。"""

    def key(text):
        return "".join(text.upper().split())

    if (
        key(a.family) != key(b.family)
        or a.maturity != b.maturity
        or a.location != b.location
    ):
        return False
    for attr in ("stations", "variants", "interfaces", "cycle_seconds"):
        left, right = getattr(a, attr), getattr(b, attr)
        if max(left, right) > min(left, right) * 2:
            return False
    return True


def calibrate(profile, samples):
    """每个项目只占一个样本。拆开正常范围估偏和事件损失，保留确实无事件的分母。"""
    records = []
    hour_errors = []
    by_cause = defaultdict(list)
    for record in samples:
        if not comparable(profile, Profile.model_validate(record["profile"])):
            continue
        base = Decimal(record["base"])
        actual = Decimal(record["actual"])
        if base <= 0 or actual <= 0:
            raise ValueError("样本基数或实际成本不完整")
        loss = defaultdict(Decimal)
        for event in record["incidents"]:
            loss[event["cause"]] += Decimal(event["gross"])
        total = sum(loss.values(), ZERO)
        if total > actual:
            raise ValueError("事件成本不能超过同口径项目实际成本")
        for cause, n in loss.items():
            by_cause[cause].append(n / base)
        if (
            Decimal(record.get("estimated_hours") or 0) > 0
            and Decimal(record.get("actual_hours") or 0) > 0
        ):
            hour_errors.append(
                Decimal(record["actual_hours"]) / Decimal(record["estimated_hours"]) - 1
            )
        records.append(
            dict(
                pid=record["project_id"],
                revision=record["version"],
                fingerprint=record["fingerprint"],
                residual=(actual - total) / base - 1,
                all_rate=actual / base - 1,
            )
        )
    records.sort(key=lambda r: r["pid"])
    n = len(records)
    if n != len({r["pid"] for r in records}):
        raise ValueError("同一项目不可重复进入参照组")
    # 冷启动时默认不用历史。3 项起逐步增加权重，5 个等效先验样本、最高六成是本版本的保守参数。
    weight = min(Decimal(".6"), Decimal(n) / (n + 5)) if n >= 3 else ZERO
    normal = median(t["residual"] for t in records) if n else ZERO
    ratios = sorted(t["all_rate"] for t in records)
    p80 = ratios[(4 * n + 4) // 5 - 1] if n >= 5 else None
    rates = {k: sum(v, ZERO) / n for k, v in by_cause.items()}
    return dict(
        count=n,
        weight=weight,
        normal=normal,
        p80=p80,
        rates=rates,
        hour_count=len(hour_errors),
        hours_pct=percent(median(hour_errors), 1) if hour_errors else None,
        token=digest([VERSION, profile.model_dump(mode="json"), records]),
        details=[
            dict(
                cause=c,
                label=CAUSES[c],
                hits=len(v),
                frequency=percent(len(v), n),
                mean_loss_pct=percent(sum(v, ZERO), len(v)),
                expected_pct=percent(rates[c], 1),
            )
            for c, v in sorted(by_cause.items())
        ],
    )


def ask(cost, target):
    return bounded(
        (cost * 100 / (100 - target)).quantize(Decimal(".01"), rounding=ROUND_CEILING)
    )


def outcome(net, cost, target, overhead, sales):
    profit = net - cost
    commercial = bounded(profit - overhead - money(net * sales / 100))
    return dict(
        net=text_money(net),
        gross=text_money(profit),
        margin=percent(profit, net),
        contribution=text_money(commercial),
        contribution_pct=percent(commercial, net),
        allowance=text_money(net * (100 - target) / 100 - cost),
        target_price=text_money(ask(cost, target)),
        meets=net * (100 - target) >= cost * 100,
    )


def estimate(model, base_cost, target, tax, samples=()):
    h = calibrate(model.profile, samples if model.use_history else ())
    if model.history_token and model.history_token != h["token"]:
        raise ValueError("可用历史记录已变化，请刷新后重新试算")
    phases = []
    extra = ZERO
    total_hours = ZERO
    for p in model.phases:
        step = p.build()
        charge = Decimal(step["total"])
        if not charge:
            raise ValueError("阶段增量为空，请删除空白行或填写成本")
        phases.append(
            dict(name=p.name, stage=STAGES[p.stage], evidence=p.evidence, **step)
        )
        extra += charge
        total_hours += Decimal(step["hours"])
    base = bounded(base_cost + extra)
    if base <= 0:
        raise ValueError("基础成本须大于 0")
    events = []
    exposure = defaultdict(Decimal)
    shock = ZERO
    for event in model.events:
        detail = event.build()
        impact = Decimal(detail["total"])
        if impact <= 0:
            raise ValueError("风险事件须评估一次发生的新增损失")
        expected = money(event.probability * impact / 100)
        exposure[event.cause] += expected
        if event.stress:
            shock += impact
        events.append(
            dict(
                name=event.event,
                cause=CAUSES[event.cause],
                probability=str(event.probability),
                response=event.response,
                stress=event.stress,
                group=event.exclusive_group,
                expected=text_money(expected),
                **detail,
            )
        )
    if not events and not h["weight"]:
        raise ValueError("历史样本不足三项，请先按事件作工程估算")
    # 原方案估偏只校正向上部分，事件费按原因分别融合。历史未覆盖的风险不因缺数据被压低。
    uplift = bounded(base * max(h["normal"], ZERO) * h["weight"])
    risks = []
    reserve = ZERO
    for cause, label in CAUSES.items():
        engineer = exposure.get(cause, ZERO)
        rate = h["rates"].get(cause)
        if rate is None and cause not in exposure:
            continue
        historical = money(base * rate) if rate is not None else None
        w = h["weight"] if cause in exposure and rate is not None else ZERO
        if cause not in exposure and h["weight"]:
            # 只在历史出现的类别仍留出按历史权重折算的风险额，不能静默遗漏。
            w = h["weight"]
        value = bounded(engineer * (1 - w) + (historical or ZERO) * w)
        reserve += value
        risks.append(
            dict(
                cause=label,
                engineering=text_money(engineer),
                history=text_money(historical) if historical is not None else None,
                weighted=text_money(value),
            )
        )
    normal = bounded(base + uplift)
    expected = bounded(normal + reserve)
    empirical = bounded(base * (1 + h["p80"])) if h["p80"] is not None else None
    stress = bounded(max(expected, normal + shock, empirical or ZERO))
    cost = expected if model.strategy == "EXPECTED" else stress
    finance = bounded(
        sum(
            (money(v.balance * v.days * v.annual_pct / 36500) for v in model.funding),
            ZERO,
        )
    )
    overhead = bounded(model.fixed_expense + finance)
    net = ask(cost, target)
    target_tax = bounded(net + money(net * tax / 100))
    customer = (
        (
            bounded(model.customer_price * 100 / (100 + tax))
            if model.price_includes_tax
            else model.customer_price
        )
        if model.customer_price is not None
        else None
    )
    if customer is not None and not customer:
        raise ValueError("客户限价折算未税后不足一分")
    sales = model.sales_pct
    scenarios = [
        dict(
            name=k,
            cost=text_money(c),
            **outcome(customer or net, c, target, overhead, sales),
        )
        for k, c in (("基础方案", base), ("预计交付", expected), ("压力情景", stress))
    ]
    notes = []
    if model.use_history and h["count"] < 3:
        notes.append("可比样本不足 3 项，历史权重为零，以工程师核定增量与风险为准。")
    if not model.use_history:
        notes.append("本次未使用历史校准。")
    if h["count"] and h["count"] < 5:
        notes.append("不足 5 项，不展示历史八十分位。")
    if not model.phases:
        notes.append("没有另加阶段费用，请确认原清单已覆盖调试、出差、爬坡及验收。")
    if model.profile.maturity == "NEW":
        notes.append("首制项目应先验证关键工序、节拍和接口，单列一次性工程投入。")
    if not model.funding:
        notes.append("未估算资金占用，请确认回款节点与垫资。")
    for condition, message in [
        (
            not any(e.cause in ("CUSTOMER", "DESIGN") for e in model.events),
            "请核对图纸冻结日期、变更签价和返工边界。",
        ),
        (
            not any(e.cause in ("INTEGRATION", "ACCEPTANCE") for e in model.events),
            "核对联调、试产批量、稼动率、节拍及签收条件。",
        ),
        (
            model.profile.location != "LOCAL"
            and not any(e.cause == "SITE" for e in model.events),
            "确认客户供料、网络、公用工程、免费驻场人天及返场次数。",
        ),
        (
            customer and not scenarios[1]["meets"],
            "客户限价下预计毛利不足，请调整范围或重新议价。",
        ),
        (
            customer and Decimal(scenarios[1]["contribution"]) < 0,
            "客户限价下预计项目贡献为负。",
        ),
    ]:
        if condition:
            notes.append(message)
    chosen = customer if model.quote_mode == "CAP" else net
    if (
        model.quote_mode == "CAP"
        and model.price_includes_tax
        and money(chosen + money(chosen * tax / 100)) != model.customer_price
    ):
        raise ValueError("该含税限价按当前税率拆分后有分币尾差，请改用核定未税金额")
    offer = outcome(chosen, cost, target, overhead, sales)
    if Decimal(offer["margin"]) <= -1000:
        raise ValueError("客户限价与成本量级相差过大，请核对单位")
    if Decimal(offer["contribution"]) < 0:
        notes.append("采用报价不足以覆盖交付和项目经营费用。")
    if any(r["engineering"] == "0.00" and r["history"] is not None for r in risks):
        notes.append("存在历史有损失而本项目未单独计价的风险，请核实是否适用。")
    if model.quote_mode == "TARGET" and customer and customer < net:
        notes.append("选用的目标报价高于客户限价，请先核对方案与商务条件。")
    daily_impact = []
    for r in model.events:
        if not r.people or not r.calendar_days:
            continue
        full_day = money(
            r.people
            * (
                r.hours_per_day * r.hourly
                + r.per_diem
                + (r.hotel if r.nights else ZERO)
            )
        )
        idle_day = money(r.people * (r.per_diem + (r.hotel if r.nights else ZERO)))
        daily_impact.append(
            dict(
                event=r.event,
                working_day=text_money(full_day),
                stay_only=text_money(idle_day),
                trip=text_money(r.people * r.return_fare),
            )
        )
    view = []
    for event in events:
        once = outcome(
            customer or net, normal + Decimal(event["total"]), target, overhead, sales
        )
        view.append(dict(event=event["name"], increment=event["total"], **once))
    return dict(
        version=VERSION,
        single_events=view,
        daily_impact=daily_impact,
        hours_pct=h["hours_pct"],
        hour_count=h["hour_count"],
        quote_mode=model.quote_mode,
        offer=offer,
        history_token=h["token"],
        matched=h["count"],
        weight_pct=percent(h["weight"], 1),
        clean_bias_pct=percent(h["normal"], 1) if h["count"] else None,
        historical_p80=text_money(empirical) if empirical is not None else None,
        history=h["details"],
        original=text_money(base_cost),
        phases=phases,
        phase_hours=str(total_hours),
        phase_total=text_money(extra),
        base=text_money(base),
        residual=text_money(uplift),
        events=events,
        risks=risks,
        reserve=text_money(reserve),
        shock=text_money(shock),
        expected=text_money(expected),
        stress=text_money(stress),
        selected=text_money(cost),
        target_price=text_money(net),
        target_taxed=text_money(target_tax),
        customer_net=text_money(customer) if customer is not None else None,
        expense=text_money(overhead),
        financing=text_money(finance),
        sales_pct=str(sales),
        breakeven=text_money(ask(cost + overhead, sales)),
        strategy=model.strategy,
        scenarios=scenarios,
        notes=notes,
    )
