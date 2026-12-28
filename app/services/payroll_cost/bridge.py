"""读薪资库已发布、已确认快照。没有服务器端主体绑定时不开启，不接受客户端路径。"""

from __future__ import annotations
from collections import defaultdict
from contextlib import closing
import csv
from decimal import InvalidOperation
from io import StringIO
import json
import os
import re
from pathlib import Path
import sqlite3

from .rules import Pay, Attendance, DirectPay, ImportData, cents, digest

PAY_COLS = {
    "工号": "employee_no",
    "生效日": "start",
    "截止日": "end",
    "正常应计": "normal",
    "单位承担": "employer",
    "工作日加班费": "overtime",
    "休息日加班费": "weekend",
    "节假日加班费": "holiday",
    "应分配总额": "total",
    "加班口径": "mode",
    "核定依据": "evidence",
    "备注": "note",
}
DAY_COLS = {
    "工号": "employee_no",
    "日期": "day",
    "类型": "kind",
    "小时": "hours",
    "考勤或审批单号": "evidence",
}


DIRECT_COLS = {
    "工号": "employee_no",
    "日期": "day",
    "工时单ID": "timesheet_id",
    "类型": "kind",
    "小时": "hours",
    "加班核定额": "amount",
    "加班凭证号": "evidence",
}
FILES = {
    "payroll": (PAY_COLS, Pay, "薪资"),
    "attendance": (DAY_COLS, Attendance, "考勤"),
    "direct": (DIRECT_COLS, DirectPay, "加班直归"),
}


def read_csv(raw: bytes, payroll: bool | str):
    kind = (
        ("payroll" if payroll else "attendance")
        if isinstance(payroll, bool)
        else payroll
    )
    cols, model, description = FILES[kind]
    try:
        reader = csv.reader(StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
        headers = next(reader)
        if len(set(headers)) != len(headers) or set(headers) != set(cols):
            raise ValueError("列名不完整或重复，请使用对应模板")
        result = []
        for n, row in enumerate(reader, 2):
            if not row:
                continue
            if len(row) != len(headers):
                raise ValueError(f"第 {n} 行字段数量错误")
            data = {cols[k]: v.strip() for k, v in zip(headers, row)}
            if kind == "payroll":
                data["mode"] = {"全额": "FULL", "增量": "PREMIUM"}.get(
                    data["mode"], data["mode"]
                )
            else:
                from .rules import LABELS

                data["kind"] = {v: k for k, v in LABELS.items()}.get(
                    data["kind"], data["kind"]
                )
            try:
                result.append(model.model_validate(data))
            except ValueError as exc:
                raise ValueError(
                    f"{description}第 {n} 行校验失败，请核对日期、必填项、精度和分项合计"
                ) from exc
        return result
    except (UnicodeError, StopIteration, csv.Error) as exc:
        raise ValueError("请上传 UTF-8 CSV 文件") from exc


def configured(tid, company):
    try:
        item = json.loads(os.getenv("SALARY_READONLY_SOURCES", "{}")).get(str(tid))
    except (AttributeError, ValueError) as exc:
        raise ValueError("薪资数据源配置错误") from exc
    if item is None:
        return None
    if (
        not isinstance(item, dict)
        or item.get("company") != company
        or not isinstance(item.get("database"), str)
        or not item["database"]
    ):
        raise ValueError("只读薪资库主体或配置无效，请核实绑定")
    return item


def frozen_pay(db, company, period):
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    db.execute("BEGIN")
    row = db.execute(
        """SELECT r.id,r.version,r.source_sha256,r.snapshot_json FROM employee_payslip_periods p
        JOIN employee_payslip_releases r ON p.active_release_id=r.id AND p.company=r.company AND p.period=r.period
        WHERE p.company=? AND p.period=?""",
        (company, period),
    ).fetchone()
    if not row:
        raise ValueError("本月没有已发布的有效工资版本")
    people = json.loads(row["snapshot_json"], object_pairs_hook=unique_object)
    if (
        not people
        or not isinstance(people, dict)
        or not re.fullmatch(r"[0-9a-fA-F]{64}", row["source_sha256"] or "")
    ):
        raise ValueError("薪资来源不完整")
    count = db.execute(
        "SELECT count(*) FROM employee_payslip_responses WHERE release_id=?",
        (row["id"],),
    ).fetchone()[0]
    if count != len(people):
        raise ValueError("工资确认名册与发布快照不一致")
    staff = {}
    identities = set()
    for hr, person in people.items():
        r = db.execute(
            """SELECT h.employee_id,c.status FROM hr_records h JOIN employee_payslip_responses c
            ON c.hr_record_id=h.id WHERE h.company_code=? AND h.id=? AND c.release_id=?""",
            (company, int(hr), row["id"]),
        ).fetchone()
        if (
            not r
            or not r["employee_id"]
            or r["status"] != "confirmed"
            or str(person.get("hr_record_id")) != hr
        ):
            raise ValueError("工资单缺工号、尚未确认、存在异议或人员对应错误")
        code = str(r["employee_id"]).strip()
        if (
            not code
            or code in staff
            or not person.get("identity_digest")
            or person["identity_digest"] in identities
        ):
            raise ValueError("工资单员工身份不完整或存在重复工号")
        identities.add(person["identity_digest"])
        items = person["items"]
        if (
            not items
            or len({i["key"] for i in items}) != len(items)
            or not all(
                i.get("source") and i.get("formula") and i.get("key") for i in items
            )
        ):
            raise ValueError("工资组成依据缺失或重复")
        if sum(cents(i["amount"]) for i in items) != cents(person["net_pay"]):
            raise ValueError("工资条原始加减项不平")
        # 使用已确认的应计工资构成，不读取姓名、个人证件或个人实发作为分配基数。
        regular = 0
        overtime = 0
        seen = False
        normal_seen = False
        for item in items:
            label = item["label"]
            if label in {"加班", "加班费", "加班工资"}:
                overtime += cents(item["amount"])
                seen = True
            elif label in {
                "基本工资",
                "岗位工资",
                "保密工资",
                "技能工资",
                "年功工资",
                "绩效工资",
                "考勤扣款",
                "补发合计",
                "提成和奖金",
            }:
                regular += cents(item["amount"])
                normal_seen = True
            elif label not in {
                "养老保险",
                "医疗保险",
                "失业保险",
                "公积金",
                "个税",
            } and cents(item["amount"]):
                raise ValueError("工资含未归类项目，请核实薪酬组成后改用财务核定文件")
        if not seen or not normal_seen or regular < 0 or overtime < 0:
            raise ValueError("工资缺少有效的加班或应计工资组成")
        staff[code] = (regular, overtime)
    return staff, dict(
        release_id=row["id"],
        version=row["version"],
        sha=row["source_sha256"],
        digest=digest(people),
    )


def unique_object(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise ValueError("来源包含重复字段")
        obj[k] = v
    return obj


def release(tid, company, period):
    cfg = configured(tid, company)
    if not cfg:
        raise ValueError("该主体未配置只读薪资库，请使用核定文件")
    try:
        path = Path(cfg["database"])
        if not path.is_absolute() or not path.is_file():
            raise ValueError("薪资库不可用")
        with closing(
            sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=4)
        ) as db:
            return frozen_pay(db, company, period)
    except (
        sqlite3.Error,
        KeyError,
        TypeError,
        AttributeError,
        OSError,
        InvalidOperation,
        json.JSONDecodeError,
    ) as exc:
        raise ValueError("只读薪资来源不完整，请核查当前发布版本") from exc


def verify_release(tid, batch: ImportData):
    source, signature = release(tid, batch.company, batch.period)
    actual = defaultdict(lambda: [0, 0])
    for p in batch.payroll:
        if p.mode != "FULL":
            raise ValueError("工资条对接要求按已核定加班全额核对")
        actual[p.employee_no][0] += cents(p.normal)
        actual[p.employee_no][1] += cents(p.overtime + p.weekend + p.holiday)
    if {k: tuple(v) for k, v in actual.items()} != source:
        raise ValueError("人员名册、应计正常薪酬或加班合计与已确认版本不同")
    return signature
