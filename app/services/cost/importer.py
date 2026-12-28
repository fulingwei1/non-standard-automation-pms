"""批量财务原单。整批预检、重复原单幂等和业务明细同事务。"""

from datetime import date, datetime
from decimal import InvalidOperation
from io import BytesIO
from uuid import uuid4
from zipfile import ZipFile, BadZipFile

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from app.models.project import FinancialProjectCost, ProjectCost
from app.models.payroll_cost import CostOrigin
from app.services.payroll_cost.locking import claim, ensure_open, has_table
from app.services.payroll_cost.rules import cents, digest, dec
from .controls import check_delivery, require_project
from .cost_basis import sync_project_actual_cost


def _rows(raw):
    from openpyxl import load_workbook

    if len(raw) > 10 * 1024 * 1024:
        raise ValueError("文件过大，限 10 MB")
    with ZipFile(BytesIO(raw)) as z:
        if (
            sum(i.file_size for i in z.infolist()) > 60 * 1024 * 1024
            or len(z.infolist()) > 2000
        ):
            raise ValueError("文件解压超限")
    wb = load_workbook(BytesIO(raw), read_only=True, data_only=False, keep_links=False)
    try:
        it = wb.active.iter_rows()
        headers = [str(c.value or "").strip() for c in next(it)]
        if (
            len(headers) > 60
            or len(set(headers)) != len(headers)
            or not {"project_id", "cost_type", "cost_category", "amount", "cost_date"}
            <= set(headers)
        ):
            raise ValueError("表头重复或缺少必填字段")
        for n, row in enumerate(it, 2):
            if n > 5001:
                raise ValueError("每次限 5000 行")
            if all(c.value is None for c in row):
                continue
            if any(c.data_type in ("f", "e") for c in row):
                raise ValueError(f"第 {n} 行存在公式或错误值，请先核定")
            yield n, dict(zip(headers, (c.value for c in row)))
    finally:
        wb.close()


def record(db, user, raw):
    if not user.tenant_id or not has_table(db, CostOrigin):
        raise HTTPException(503, "请安装人工核算增量表并使用本公司账号")
    batch = "FC-" + uuid4().hex
    created = duplicates = 0
    changed = set()
    try:
        for n, a in _rows(raw):
            try:
                pid = int(str(a["project_id"]))
                p = require_project(db, user, pid)
                if (
                    a.get("project_code")
                    and str(a["project_code"]).strip() != p.project_code
                ):
                    raise ValueError("项目编号与 ID 不一致")
                if (a.get("currency") or "CNY") != "CNY":
                    raise ValueError("请先核定本币金额")
                code = str(a.get("source_no") or "").strip()
                invoice = str(a.get("invoice_no") or "").strip()
                line = str(a.get("source_line") or "1").strip()
                if not code or not line or max(len(code), len(line), len(invoice)) > 80:
                    raise ValueError("须填写有效的报销单号及原单行号")
                kind = str(a["cost_type"] or "").strip().upper()
                cat = str(a["cost_category"] or "").strip()
                if (
                    kind not in {"TRAVEL", "ENTERTAINMENT", "OTHER", "EXPENSE"}
                    or not cat
                    or len(cat) > 50
                ):
                    raise ValueError("请核对费用分类；职工人工须按月结归集")
                amount = dec(cents(a["amount"]))
                tax = dec(cents(a.get("tax_amount") or 0))
                if amount <= 0 or tax < 0 or tax >= 10**10:
                    raise ValueError("金额需为正数且税额有效")
                dt = a["cost_date"]
                day = (
                    dt.date()
                    if isinstance(dt, datetime)
                    else dt
                    if isinstance(dt, date)
                    else date.fromisoformat(str(dt))
                )
                if a.get("cost_month") and a["cost_month"] != day.strftime("%Y-%m"):
                    raise ValueError("成本期间与日期不一致")
                key = "FIN:" + digest([code.casefold(), line.casefold()])
                fp = digest(
                    [
                        pid,
                        kind,
                        cat,
                        str(day),
                        amount,
                        tax,
                        invoice,
                        a.get("cost_item"),
                        a.get("description"),
                    ]
                )
                marker, new = claim(db, user.tenant_id, key, fp, user.id)
                if not new:
                    if (
                        not db.query(FinancialProjectCost.id)
                        .filter_by(
                            tenant_id=user.tenant_id,
                            id=marker.record_id,
                            source_type="POSTED_IMPORT",
                        )
                        .first()
                    ):
                        raise ValueError("原单已撤销或记录缺失，请与财务核对")
                    duplicates += 1
                    continue
                check_delivery(db, p)
                ensure_open(db, user.tenant_id, day)
                historic = (
                    db.query(FinancialProjectCost)
                    .filter(
                        FinancialProjectCost.tenant_id == user.tenant_id,
                        FinancialProjectCost.source_no == code,
                        FinancialProjectCost.source_type != "POSTED_IMPORT",
                    )
                    .first()
                )
                if historic:
                    raise ValueError("同单号历史记录须先核查")
                if invoice:
                    claim(
                        db,
                        user.tenant_id,
                        "INV:" + digest([invoice.casefold(), line.casefold()]),
                        digest([key, fp]),
                        user.id,
                    )
                row = FinancialProjectCost(
                    tenant_id=user.tenant_id,
                    project_id=pid,
                    project_code=p.project_code,
                    project_name=p.project_name,
                    cost_type=kind,
                    cost_category=cat,
                    cost_item=a.get("cost_item"),
                    amount=amount,
                    tax_amount=tax,
                    currency="CNY",
                    cost_date=day,
                    cost_month=day.strftime("%Y-%m"),
                    source_no=code,
                    invoice_no=invoice or None,
                    upload_batch_no=batch,
                    uploaded_by=user.id,
                    source_type="POSTED_IMPORT",
                    description=a.get("description"),
                    location=a.get("location"),
                    purpose=a.get("purpose"),
                    participants=a.get("participants"),
                )
                db.add(row)
                db.flush()
                marker.record_id = row.id
                db.add(
                    ProjectCost(
                        tenant_id=user.tenant_id,
                        project_id=pid,
                        cost_type=kind,
                        cost_category=cat,
                        amount=amount,
                        tax_amount=tax,
                        cost_date=day,
                        cost_basis="ACTUAL",
                        source_module="FINANCE",
                        source_type="FINANCIAL_IMPORT",
                        source_id=row.id,
                        source_no=code,
                        created_by=user.id,
                        description=a.get("description"),
                    )
                )
                changed.add(pid)
                created += 1
            except (ValueError, InvalidOperation, TypeError) as e:
                raise ValueError(
                    f"第 {n} 行，请核对金额、原单和分类。"
                    + (str(e) if isinstance(e, ValueError) else "")
                ) from e
        if not created + duplicates:
            raise ValueError("未找到明细行")
        for pid in sorted(changed):
            sync_project_actual_cost(db, pid)
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "有原单冲突，整批未导入，请重新核对") from exc
    except (
        ValueError,
        BadZipFile,
        KeyError,
        StopIteration,
        InvalidOperation,
        TypeError,
    ) as exc:
        db.rollback()
        raise HTTPException(
            422,
            "整批未导入。"
            + (str(exc) if isinstance(exc, ValueError) else "请核对工作簿及明细"),
        ) from exc
    return dict(
        created=created,
        success_count=created,
        duplicates=duplicates,
        errors=[],
        error_count=0,
        upload_batch_no=batch if created else None,
    )
