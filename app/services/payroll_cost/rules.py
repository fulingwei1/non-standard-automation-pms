"""逐人、逐期间、逐类分摊。金额及工时用整数分和百分之一小时，不从实发倒推。"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    field_validator,
    model_validator,
)
from app.common.date_range import get_month_range_by_ym

TYPES = ("NORMAL", "OVERTIME", "WEEKEND", "HOLIDAY", "COMP_TIME", "LEAVE")
LABELS = dict(
    zip(TYPES, ("正常", "工作日加班", "休息日加班", "节假日加班", "转调休", "带薪假期"))
)
OTHER = {
    "INDIRECT": "车间间接",
    "ADMIN": "管理",
    "SALES": "销售",
    "SERVICE": "售后",
    "LEAVE": "带薪假期",
}
RATE = {
    "NORMAL": Decimal(1),
    "OVERTIME": Decimal("1.5"),
    "WEEKEND": Decimal(2),
    "HOLIDAY": Decimal(3),
    "COMP_TIME": Decimal(0),
    "LEAVE": Decimal(0),
}
MAX = 99_999_999_999_999


def dec(cents):
    return (Decimal(cents) / 100).quantize(Decimal(".01"))


def cents(amount):
    n = Decimal(str(amount))
    if (
        not n.is_finite()
        or abs(n) > Decimal("999999999999.99")
        or n != n.quantize(Decimal(".01"))
    ):
        raise ValueError("金额或时间精度不符")
    return int(n * 100)


def money(amount):
    return Decimal(str(amount)).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)


def digest(value):
    return hashlib.sha256(
        json.dumps(
            value,
            sort_keys=True,
            ensure_ascii=False,
            default=str,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()


def bounds(period):
    try:
        year, month = map(int, period.split("-"))
        if not 2000 <= year <= 2100 or period != f"{year:04d}-{month:02d}":
            raise ValueError
        return get_month_range_by_ym(year, month)
    except (TypeError, ValueError, AttributeError) as exc:
        raise ValueError("请选择有效的核算年月") from exc


def distribute(amount, weights):
    """最大余数法，同余数以稳定的输入顺序分配尾分；不因行序重复取整。"""
    if amount < 0 or any(x < 0 for x in weights):
        raise ValueError("分摊金额与权重不能为负")
    base = sum(weights)
    if not base:
        if amount:
            raise ValueError("有金额但无可分摊工时")
        return [0] * len(weights)
    rows = [divmod(amount * w, base) for w in weights]
    result = [x for x, _ in rows]
    for i in sorted(range(len(rows)), key=lambda k: -rows[k][1])[
        : amount - sum(result)
    ]:
        result[i] += 1
    return result


class Input(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, allow_inf_nan=False
    )


class Pay(Input):
    employee_no: str = Field(min_length=1, max_length=50)
    start: date
    end: date
    normal: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    employer: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    overtime: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    weekend: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    holiday: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    total: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    mode: Literal["FULL", "PREMIUM"]
    evidence: str = Field(min_length=2, max_length=180)
    note: str = Field(default="", max_length=250)

    @model_validator(mode="after")
    def amounts(self):
        if (
            self.end < self.start
            or self.total
            != self.normal + self.employer + self.overtime + self.weekend + self.holiday
        ):
            raise ValueError(
                "生效区间无效，或正常薪酬、单位承担额与三类加班费之和不等于应分配总额"
            )
        if self.total == 0 and len(self.note) < 2:
            raise ValueError("零薪酬员工需要说明")
        return self


class Attendance(Input):
    employee_no: str = Field(min_length=1, max_length=50)
    day: date
    kind: Literal["NORMAL", "OVERTIME", "WEEKEND", "HOLIDAY", "COMP_TIME", "LEAVE"]
    hours: Decimal = Field(gt=0, le=24, decimal_places=2)
    evidence: str = Field(min_length=1, max_length=120)


class DirectPay(Input):
    employee_no: str = Field(min_length=1, max_length=50)
    day: date
    timesheet_id: int = Field(gt=0)
    kind: Literal["OVERTIME", "WEEKEND", "HOLIDAY"]
    hours: Decimal = Field(gt=0, le=24, decimal_places=2)
    amount: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    evidence: str = Field(min_length=2, max_length=150)


class ImportData(Input):
    company: str = Field(min_length=1, max_length=50)
    period: str = Field(pattern=r"^20\d\d-(0[1-9]|1[012])$")
    source_ref: str = Field(min_length=2, max_length=150)
    staff_count: int = Field(gt=0, le=10000, strict=True)
    control_total: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    payroll: list[Pay] = Field(min_length=1, max_length=20000)
    attendance: list[Attendance] = Field(max_length=200000)
    direct: list[DirectPay] = Field(default_factory=list, max_length=200000)
    verified: StrictBool

    @model_validator(mode="after")
    def validate_file(self):
        if not self.verified:
            raise ValueError("请核对本月全员名册、工资与考勤来源")
        start, end = bounds(self.period)
        seen = {}
        for row in sorted(self.payroll, key=lambda a: (a.employee_no, a.start)):
            if (
                not start <= row.start <= row.end <= end
                or row.employee_no in seen
                and row.start <= seen[row.employee_no]
            ):
                raise ValueError("工资员工区间重复、重叠或跨月")
            seen[row.employee_no] = row.end
        if (
            self.staff_count != len(seen)
            or sum(x.total for x in self.payroll) != self.control_total
        ):
            raise ValueError("名册人数或工资控制总额不一致")
        keys = set()
        for row in self.attendance:
            k = (row.employee_no, row.day, row.kind)
            if k in keys or not start <= row.day <= end:
                raise ValueError("日考勤重复或跨月，请按工号、日期、类型汇总")
            keys.add(k)
        ids = set()
        for row in self.direct:
            if row.timesheet_id in ids or not start <= row.day <= end:
                raise ValueError("加班直归原单重复或跨月")
            ids.add(row.timesheet_id)
        return self


class Command(Input):
    request_id: UUID
    revision: int = Field(ge=0, strict=True)
    action: Literal[
        "stage",
        "submit",
        "approve",
        "reject",
        "withdraw",
        "request_reversal",
        "reverse",
        "reject_reversal",
    ]
    note: str = Field(default="", max_length=500)
    reviewer_id: int | None = Field(default=None, gt=0)
    batch: ImportData | None = None

    @field_validator("note")
    @classmethod
    def no_blank(cls, value):
        return value.strip()


def destination(ts):
    # 旧研发日志同时保留了客户项目关联；研发编号决定唯一归属。
    if ts.rd_project_id:
        return "R:" + str(ts.rd_project_id)
    if ts.project_id:
        return "P:" + str(ts.project_id)
    return ts.task_name if ts.task_name in OTHER else None


def allocate(payroll, time_rows, direct=()):
    """输入为已排序的核实后工时。无法分摊的款项保留为未分配，交给财务处理。"""
    segments = defaultdict(list)
    issues = []
    for i, row in enumerate(payroll):
        segments[row.employee_no].append((i, row))
    groups = defaultdict(list)
    for line in time_rows:
        line.update(base=0, extra=0, employer=0, amount=0)
        found = [
            (i, p)
            for i, p in segments[line["employee_no"]]
            if str(p.start) <= line["date"] <= str(p.end)
        ]
        if len(found) != 1:
            issues.append(f"工时 {line['id']} 未匹配唯一的薪资生效区间")
            continue
        groups[found[0][0]].append(line)
    fixed = {t.timesheet_id: t for t in direct}
    claimed = set()
    summary = []
    for i, p in enumerate(payroll):
        group = groups[i]
        regular = [
            t
            for t in group
            if t["kind"] in ("NORMAL", "LEAVE")
            or (p.mode == "PREMIUM" and t["kind"] in TYPES[1:4])
        ]
        tag = f"{p.employee_no} {p.start} 至 {p.end}"

        def share(lines, amount, field, label):
            if amount and not lines:
                issues.append(f"{tag} 的{label}有金额无对应工时")
                return
            for line, n in zip(
                lines, distribute(cents(amount), [t["hours"] for t in lines])
            ):
                line[field] += n

        share(regular, p.normal, "base", "正常薪酬")
        share(regular, p.employer, "employer", "单位承担额")
        if regular and not p.normal and not p.note:
            issues.append(f"{tag} 正常工时无薪酬，请注明依据")
        for kind in TYPES[1:4]:
            ot = [t for t in group if t["kind"] == kind]
            pool = getattr(p, kind.lower())
            if ot and not pool and not p.note:
                issues.append(f"{tag} {LABELS[kind]}为零，需核对调休或零金额依据")
            assigned = [t for t in ot if t["id"] in fixed]
            if assigned:
                amount = 0
                for line in assigned:
                    d = fixed[line["id"]]
                    if (d.employee_no, str(d.day), d.kind, cents(d.hours)) != (
                        line["employee_no"],
                        line["date"],
                        kind,
                        line["hours"],
                    ):
                        issues.append(
                            f"加班直归单 {line['id']} 的员工、日期、类型或时长与工时不一致"
                        )
                        continue
                    claimed.add(d.timesheet_id)
                    line["extra"] = cents(d.amount)
                    line["direct_ref"] = d.evidence
                    amount += line["extra"]
                if len(assigned) != len(ot) or amount != cents(pool):
                    issues.append(
                        f"{tag} 的{LABELS[kind]}直归原单未覆盖全部对应工时，或金额不等于核定数"
                    )
            else:
                share(ot, pool, "extra", LABELS[kind])
        for t in group:
            t["amount"] = t["base"] + t["extra"] + t["employer"]
        pay = cents(p.total)
        subtotal = sum(t["amount"] for t in group if t["destination"])
        if pay != subtotal:
            issues.append(f"{tag} 分摊与工资控制数不一致")
        summary.append(
            dict(
                employee_no=p.employee_no,
                start=str(p.start),
                end=str(p.end),
                mode=p.mode,
                evidence=p.evidence,
                note=p.note,
                normal=cents(p.normal),
                employer=cents(p.employer),
                overtime=cents(p.overtime),
                weekend=cents(p.weekend),
                holiday=cents(p.holiday),
                hours=sum(t["hours"] for t in group),
                pay=pay,
                allocated=subtotal,
                difference=pay - subtotal,
            )
        )
    if set(fixed) != claimed:
        issues.append("存在未能对应到已批加班工时的直归明细")
    return summary, issues
