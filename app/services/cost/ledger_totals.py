"""已入账项目成本汇总。重复来源排除后再合计，不返回个人薪酬明细。"""

from collections import defaultdict
from decimal import Decimal
from io import BytesIO, StringIO
import csv
from datetime import date
from sqlalchemy import func
from app.models.project import ProjectCost, FinancialProjectCost
from app.services.cost.cost_basis import (
    actual_project_cost_filter,
    additional_financial_filter,
)
from app.services.payroll_cost.rules import money
from app.common.date_range import get_month_range, get_last_month_range

TYPES = {
    "人工": "LABOR",
    "人工费": "LABOR",
    "人工成本": "LABOR",
    "工资": "LABOR",
    "材料": "MATERIAL",
    "材料成本": "MATERIAL",
    "外包成本": "OUTSOURCING",
    "外协费用": "OUTSOURCING",
}


def normalized(value):
    key = (value or "OTHER").upper()
    return TYPES.get(key, key)


def categories(db, pid):
    parts = defaultdict(Decimal)
    for model, filt in (
        (ProjectCost, actual_project_cost_filter()),
        (FinancialProjectCost, additional_financial_filter()),
    ):
        rows = (
            db.query(model.cost_type, func.sum(model.amount))
            .filter(model.project_id == pid, filt)
            .group_by(model.cost_type)
            .all()
        )
        for row in rows:
            parts[normalized(row[0])] += Decimal(str(row[1] or 0))
    return {key: money(value) for key, value in sorted(parts.items())}


def summary(db, pid):
    amounts = categories(db, pid)
    return dict(
        project_id=pid,
        total=money(sum(amounts.values(), Decimal(0))),
        categories=amounts,
    )


def history(db, pid, months):
    if not 1 <= months <= 120:
        raise ValueError("请选择一至一百二十个月")
    from .cost_data_queries import get_monthly_cost_data

    first, last = get_month_range(date.today())
    span = [first.strftime("%Y-%m")]
    for _ in range(months - 1):
        first, _ = get_last_month_range(first)
        span.append(first.strftime("%Y-%m"))
    amounts = {
        row["month"]: row["monthly_cost"]
        for row in get_monthly_cost_data(db, pid, span[-1], span[0])
    }
    total = Decimal(0)
    series = []
    for key in reversed(span):
        value = money(amounts.get(key, 0))
        total += value
        series.append(dict(month=key, amount=value, cumulative_cost=total))
    return series


def csv_report(result):
    buf = StringIO()
    writer = csv.writer(buf)
    writer.writerow(["项目ID", "成本类别", "金额"])
    for code, amount in result["categories"].items():
        writer.writerow(
            [
                result["project_id"],
                "'" + code if code.lstrip().startswith(("=", "+", "-", "@")) else code,
                amount,
            ]
        )
    writer.writerow([result["project_id"], "合计", result["total"]])
    return buf.getvalue().encode("utf-8-sig")


def pdf_report(result, months):
    from reportlab.pdfgen import canvas
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont
    from reportlab.pdfbase import pdfmetrics

    buf = BytesIO()
    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    page = canvas.Canvas(buf, pagesize=(595, 842))
    page.setTitle("项目成本汇总")

    def header():
        page.setFillColorRGB(0.055, 0.16, 0.25)
        page.rect(0, 756, 595, 86, stroke=0, fill=1)
        page.setFillColorRGB(1, 1, 1)
        page.setFont("STSong-Light", 20)
        page.drawString(42, 795, "项目成本汇总   #" + str(result["project_id"]))
        page.setFont("STSong-Light", 10)
        page.drawString(
            42, 773, "人民币元   /   实际成本口径   /   " + str(date.today())
        )
        page.setFillColorRGB(0.08, 0.17, 0.24)
        return 725

    y = header()
    names = {
        "LABOR": "人工",
        "MATERIAL": "材料",
        "EXPENSE": "其他费用",
        "OUTSOURCING": "外协",
        "TRAVEL": "差旅",
    }
    rows = [
        ("成本分类", None),
        *((names.get(k, k), n) for k, n in result["categories"].items()),
        ("成本合计", result["total"]),
        ("近十二个月发生额", None),
        *((r["month"], r["amount"]) for r in months),
    ]
    for label, n in rows:
        if y < 68:
            page.showPage()
            y = header()
        page.setFont("STSong-Light", 14 if n is None else 11)
        page.drawString(42, y, label[:34])
        if n is not None:
            page.setFont("Helvetica", 11)
            page.drawRightString(550, y, format(n, ",.2f"))
        page.setStrokeColorRGB(0.86, 0.89, 0.93)
        page.line(42, y - 7, 550, y - 7)
        y -= 26
    page.save()
    return buf.getvalue()
