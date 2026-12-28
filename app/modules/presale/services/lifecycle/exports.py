"""读取工单内已保存的版本。文件只在内存中生成，复用系统的 Excel 导出服务。"""

from copy import copy
from decimal import Decimal
from io import BytesIO
import re

from .engineering import expect
from .requirements import FIELDS

PHASES = {
    "COSTED": "核价完成，待送审",
    "REVIEW": "工程师审核中",
    "ENGINEERED": "工程师已审核",
    "QUOTED": "销售报价草稿",
    "QUOTE_REVIEW": "报价审批阶段",
    "CONTRACT": "合同草稿",
    "CONTRACT_REVIEW": "合同审批阶段",
    "SIGNED": "已签待交接",
    "HANDED_OVER": "项目已交接",
    "CLOSED": "项目已复盘",
}
SOURCES = {"purchase": "历史采购", "standard": "标准成本", "estimate": "工程估算"}
KINDS = {"material": "物料", "labor": "人工", "service": "服务"}


def _text(value):
    return re.sub(r"[\x00-\x08\x0b-\x0c\x0e-\x1f\ufffe\uffff]", "", str(value or ""))


def _saved(flow, ticket):
    expect(flow, *PHASES)
    data = flow.data
    if not data.get("estimate") or flow.ticket_id != ticket.id:
        raise ValueError("缺少已保存的核价版本")
    if (ticket.opportunity_id, ticket.customer_id) != (
        data.get("opportunity_id"),
        data.get("customer_id"),
    ):
        raise ValueError("工单关联已变化，请重新核对")
    return data, data["estimate"]


def proposal(flow, ticket):
    """技术用稿不带入结构化的成本、采购价格、销售金额、毛利或签署凭据。"""
    from docx import Document
    from docx.shared import Pt, Inches, RGBColor
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT

    data, estimate = _saved(flow, ticket)
    plan = data["plan"]
    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Inches(8.5), Inches(11)
    section.left_margin = section.right_margin = section.top_margin = (
        section.bottom_margin
    ) = Inches(1)
    for name, size in (("Normal", 12), ("Title", 18), ("Heading 1", 15), ("Footer", 9)):
        style = doc.styles[name]
        style.font.name = "Times New Roman"
        style.font.size = Pt(size)
        style.font.color.rgb = RGBColor.from_string("000000")
        font = style.element.get_or_add_rPr().rFonts
        for attr in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme"):
            font.attrib.pop(qn("w:" + attr), None)
        font.set(qn("w:eastAsia"), "Microsoft YaHei")
        style.paragraph_format.space_after = Pt(6)
        style.paragraph_format.line_spacing = 1.1
        style.paragraph_format.space_before = Pt(10 if name == "Heading 1" else 0)
    for border in doc.styles["Title"].element.xpath("./w:pPr/w:pBdr/w:bottom"):
        border.set(qn("w:val"), "nil")
    footer = section.footer.paragraphs[0]
    footer.alignment = 1
    footer.add_run(_text(f"内部技术评审稿    {ticket.ticket_no}    第 "))
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), "PAGE")
    footer._p.append(field)
    footer.add_run(" 页")
    doc.core_properties.author = "售前工程"
    doc.core_properties.title = _text(ticket.title) + " 技术方案"

    def table(headers, rows, widths):
        t = doc.add_table(rows=0, cols=len(headers))
        t.autofit = False
        for col, width in zip(t.columns, widths):
            col.width = Inches(width)
        borders = OxmlElement("w:tblBorders")
        for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
            edge = OxmlElement("w:" + side)
            for key, value in (("val", "single"), ("sz", "4"), ("color", "D9D9D9")):
                edge.set(qn("w:" + key), value)
            borders.append(edge)
        t._tbl.tblPr.append(borders)
        for i, row in enumerate([headers] + rows):
            tr = t.add_row()
            props = tr._tr.get_or_add_trPr()
            if i == 0:
                props.append(OxmlElement("w:tblHeader"))
            if max(map(lambda x: len(str(x)), row)) < 400:
                props.append(OxmlElement("w:cantSplit"))
            for cell, value, width in zip(tr.cells, row, widths):
                cell.width = Inches(width)
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                if i == 0 or i % 2 == 0:
                    shade = OxmlElement("w:shd")
                    shade.set(qn("w:fill"), "23465B" if i == 0 else "F1F5F7")
                    cell._tc.get_or_add_tcPr().append(shade)
                paragraph = cell.paragraphs[0]
                paragraph.paragraph_format.keep_with_next = i == 0
                paragraph.paragraph_format.space_before = Pt(3)
                paragraph.paragraph_format.space_after = Pt(3)
                run = paragraph.add_run(_text(value).replace(" · ", "，"))
                run.font.size = Pt(10.5)
                if i == 0:
                    run.bold = True
                    run.font.color.rgb = RGBColor.from_string("FFFFFF")

    doc.add_heading(_text(ticket.title) + " 技术方案", 0)
    version = (
        data.get("solution", {}).get("version") if flow.status != "COSTED" else None
    )
    doc.add_paragraph(
        _text(
            f"{ticket.customer_name or '客户待关联'}    工单 {ticket.ticket_no}    记录 {flow.revision}    {version or '草稿'}    {PHASES[flow.status]}"
        )
    )
    doc.add_heading("范围与实现建议", 1)
    for line in estimate["overview"].splitlines():
        line = _text(line).strip().replace(" · ", "，")
        if not line:
            continue
        label, space, rest = line.partition("  ")
        para = doc.add_paragraph()
        if space and len(label) < 12:
            para.add_run(label + "  ").bold = True
            para.add_run(rest)
        else:
            para.add_run(line)
    doc.add_heading("确认依据", 1)
    doc.add_paragraph(_text(data["confirmation"]["note"]))
    doc.add_paragraph(
        "资料清单    " + "、".join(_text(row["name"]) for row in data["sources"])
    )
    doc.add_heading("技术条件与验收边界", 1).paragraph_format.page_break_before = True
    table(
        ["核对项", "本次确认内容"],
        [(FIELDS[k][0], v) for k, v in data["confirmed"].items()],
        [1.5, 5.0],
    )
    doc.add_heading("初步物料、工时与服务", 1)
    doc.add_paragraph(
        f"预计投入 {Decimal(estimate['estimated_hours']):g} 小时，计划交期 {estimate['lead_days']} 天。此清单供工程核对，须完成正式选型及发布后方可采购。"
    )
    rows = [
        (
            KINDS[k],
            line["name"],
            line["description"] or ("待核实" if k == "material" else "不适用"),
            f"{Decimal(line['quantity']):g} {line['unit']}",
        )
        for k, line in zip(estimate["kinds"], estimate["pricing"]["items"])
    ]
    table(["类别", "名称", "规格", "数量"], rows, [0.75, 2.3, 2.4, 1.05])
    risk_title = doc.add_heading("工程风险与处置", 1)
    if len(rows) + len(data["confirmed"]) >= 14 and len(plan["risks"]) >= 5:
        risk_title.paragraph_format.page_break_before = True
    review = data.get("review") if flow.status not in ("COSTED", "REVIEW") else None
    decisions = review["dispositions"] if review else []
    table(
        ["核查事项", "工程师处置"],
        [
            (r, decisions[n] if n < len(decisions) else "待评审")
            for n, r in enumerate(plan["risks"])
        ],
        [3.5, 3.0],
    )
    if review:
        doc.add_paragraph(
            _text(f"{review['name']}    {review['at'][:10]}    {review['comment']}")
        )
    out = BytesIO()
    doc.save(out)
    return out.getvalue()


def cost_sheet(flow, ticket, *, feedback=None):
    """按核定的服务端金额导出原始记录，不重算历史单价或写入可执行单元格。"""
    from app.services.import_export_engine import ExcelExportEngine

    data, estimate = _saved(flow, ticket)
    pricing = estimate["pricing"]
    overview = [
        {"核对项目": label, "原单记录": value, "说明": note}
        for label, value, note in [
            ("工单编号", ticket.ticket_no, ticket.title),
            ("保存版本", flow.revision, PHASES[flow.status]),
            (
                "预计工时",
                Decimal(estimate["estimated_hours"]),
                "小时。" + data["plan"]["hour_basis"],
            ),
            (
                "未税成本",
                Decimal(pricing["cost_total"]),
                "人民币。物料、工时和服务按行汇总",
            ),
            (
                "未税销售额",
                Decimal(pricing["subtotal"]),
                "销售单价取两位小数后，按行计算并汇总",
            ),
            ("税率", Decimal(pricing["tax_pct"]) / 100, "按核价版本保留"),
            ("税额", Decimal(pricing["tax"]), "人民币"),
            ("含税销售额", Decimal(pricing["total"]), "人民币"),
            ("毛利", Decimal(pricing["profit"]), "未税销售额减未税成本"),
            ("毛利率", Decimal(pricing["gross_margin"]) / 100, "按未税销售额计算"),
        ]
    ]
    if feedback:
        for label, value, note in (
            (
                "回填时实际成本",
                Decimal(feedback["actual_total_cost"]),
                "复盘日期 " + feedback["at"][:10] + "，仅计入实际成本明细",
            ),
            (
                "实际成本偏差",
                Decimal(feedback["cost_deviation"]),
                "实际成本减报价成本，正数表示超支",
            ),
            (
                "回填时毛利率",
                Decimal(feedback["actual_margin"]) / 100,
                "按未税合同额和回填时实际成本估算",
            ),
            (
                "已审批工时",
                Decimal(feedback["approved_hours"])
                if feedback["approved_hours"] is not None
                else "未填报",
                "小时，取回填时已审批工时总数",
            ),
        ):
            overview.append({"核对项目": label, "原单记录": value, "说明": note})
    rows, evidence_rows = [], []
    for n, (kind, line) in enumerate(zip(estimate["kinds"], pricing["items"]), 1):
        evidence = line["evidence"]
        rows.append(
            {
                "序号": n,
                "类型": KINDS[kind],
                "成本项": line["name"],
                "规格": line["description"],
                "数量": Decimal(line["quantity"]),
                "单位": line["unit"],
                "单位成本": Decimal(line["unit_cost"]),
                "成本合计": Decimal(line["cost_total"]),
                "未税单价": Decimal(line["unit_price"]),
                "未税金额": Decimal(line["total_price"]),
                "来源": SOURCES[evidence["source"]],
            }
        )
        evidence_rows.append(
            {
                "序号": n,
                "成本项": line["name"],
                "来源": SOURCES[evidence["source"]],
                "取价依据": evidence["reference"],
                "物料编码": evidence.get("material_code")
                or evidence.get("source_code"),
                "原价": Decimal(line["source_price"]),
                "来源日期": evidence.get("date"),
                "BOM 单号": evidence.get("bom_no"),
                "版本": evidence.get("bom_version"),
                "行编号": evidence.get("bom_item_id"),
            }
        )
    specs = [
        ("核价记录", "内部核价记录，人民币元", overview, [22, 25, 65]),
        (
            "物料与工时",
            "物料、工时和服务明细，人民币元",
            rows,
            [8, 11, 24, 23, 12, 10, 16, 16, 16, 16, 16],
        ),
        (
            "取价依据",
            "原始价格及选用版本，人民币元",
            evidence_rows,
            [8, 21, 15, 38, 18, 16, 17, 20, 10, 11],
        ),
    ]

    model = pricing.get("line_model")
    if model:
        source = estimate["request"]["line_model"]
        for label, value, note in [
            ("线体估算版本", model["version"], source["scope_note"]),
            (
                "可比样本数",
                model["matched"],
                "按工艺族、成熟度、地区、工位、变型、接口和节拍筛选",
            ),
            ("历史权重", Decimal(model["weight_pct"]) / 100, "样本变化后须重新核算"),
            ("原清单金额", Decimal(model["original"]), "原始材料、人工与既有服务"),
            ("阶段新增", Decimal(model["phase_total"]), "只含清单未计部分"),
            ("基础成本", Decimal(model["base"]), "不含校准或风险准备"),
            ("基础校准", Decimal(model["residual"]), "剔除事件后的历史中位差额"),
            (
                "预期风险",
                Decimal(model["reserve"]),
                "分原因计算，历史与人工估计不重复加总",
            ),
            ("压力成本", Decimal(model["stress"]), "与预期情景择一报价"),
            ("目标毛利未税报价", Decimal(model["target_price"]), "整单向上取整至分"),
            (
                "客户未税限价",
                Decimal(model["customer_net"]) if model["customer_net"] else "未提供",
                "只在选用限价时作为正式报价",
            ),
            (
                "项目经营费用",
                Decimal(model["expense"]),
                "含资金成本，不重复并入制造费用",
            ),
            (
                "项目贡献",
                Decimal(model["offer"]["contribution"]),
                "采用报价毛利减资金、经营固定费用和销售费",
            ),
            (
                "样本摘要",
                model["history_token"],
                "已冻结的参照版本，原单变化后重新试算",
            ),
        ]:
            overview.append({"核对项目": label, "原单记录": value, "说明": note})
        comparisons = [
            {
                "情景": s["name"],
                "未税参考价": Decimal(s["net"]),
                "成本": Decimal(s["cost"]),
                "毛利": Decimal(s["gross"]),
                "毛利率": Decimal(s["margin"]) / 100,
                "贡献": Decimal(s["contribution"]),
                "目标价": Decimal(s["target_price"]),
                "成本余量": Decimal(s["allowance"]),
            }
            for s in model["scenarios"]
        ]
        specs.append(
            (
                "线体情景",
                "按客户限价或目标报价对比，人民币元",
                comparisons,
                [18, 18, 18, 18, 14, 18, 18, 18],
            )
        )
        risk_rows = [
            {
                "类别": r["cause"],
                "工程期望": Decimal(r["engineering"]),
                "历史参考": Decimal(r["history"])
                if r["history"] is not None
                else "无样本",
                "采用准备": Decimal(r["weighted"]),
            }
            for r in model["risks"]
        ]
        if risk_rows:
            specs.append(
                (
                    "风险校准",
                    "分项对照，已剔除历史基础偏差中的事件金额",
                    risk_rows,
                    [32, 20, 20, 20],
                )
            )
        events = [
            {
                "事件": e["name"],
                "类别": e["cause"],
                "概率": Decimal(e["probability"]) / 100,
                "发生一次": Decimal(e["total"]),
                "概率加权": Decimal(e["expected"]),
                "压力纳入": "是" if e["stress"] else "否",
                "互斥组": e["group"],
                "预防或责任边界": e["response"],
            }
            for e in model["events"]
        ]
        if events:
            specs.append(
                (
                    "风险事件",
                    "同一原因的连锁费用归为一次事件",
                    events,
                    [26, 22, 12, 17, 17, 11, 14, 48],
                )
            )
        singles = [
            {
                "事件": v["event"],
                "单次增量": Decimal(v["increment"]),
                "单次毛利": Decimal(v["gross"]),
                "毛利率": Decimal(v["margin"]) / 100,
                "目标报价": Decimal(v["target_price"]),
                "成本余量": Decimal(v["allowance"]),
            }
            for v in model.get("single_events", [])
        ]
        if singles:
            specs.append(
                (
                    "单项影响",
                    "在校准后基础成本上分别测算，不与预期风险叠加",
                    singles,
                    [40, 21, 21, 18, 20, 20],
                )
            )
        phases = [
            {
                "阶段": r["stage"],
                "工种": r["name"],
                "人时": Decimal(r["hours"]),
                "驻场人天": r["stay_days"],
                "人工含加班": Decimal(r["regular"]) + Decimal(r["overtime"]),
                "差旅": sum(Decimal(r[k]) for k in ("daily", "hotel", "trips")),
                "固定增量": Decimal(r["fixed"]),
                "合计": Decimal(r["total"]),
                "估算依据": r["evidence"],
            }
            for r in model["phases"]
        ]
        if phases:
            specs.append(
                (
                    "调试与出差",
                    "阶段明细，人民币元",
                    phases,
                    [26, 18, 12, 12, 17, 17, 17, 17, 38],
                )
            )

    def shape(ws, config):
        # 外部名称、备注、依据必须是普通文本，不能被表格软件作为公式或错误执行。
        ws.freeze_panes = "B3"
        ws.sheet_view.showGridLines = False
        ws.row_dimensions[1].height = 27
        ws.row_dimensions[2].height = 22
        ws.print_title_rows = "1:2"
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.page_setup.orientation = "landscape"
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.page_setup.paperSize = (
            ws.PAPERSIZE_A4 if ws.title == "核价记录" else ws.PAPERSIZE_A3
        )
        for row in ws.iter_rows(min_row=3):
            lines = 1
            for c in row:
                a = copy(c.alignment)
                a.wrap_text = True
                a.horizontal = "right" if isinstance(c.value, (int, float)) else "left"
                a.indent = 1
                c.alignment = a
                if isinstance(c.value, str):
                    c.data_type = "s"
                    width = ws.column_dimensions[c.column_letter].width - 6
                    length = sum(2 if ord(ch) > 127 else 1 for ch in c.value)
                    lines = max(
                        lines, int(length / max(width, 1)) + 1 + c.value.count("\n")
                    )
                elif c.value is not None:
                    col = ws.cell(2, c.column).value
                    if col in ("概率", "毛利率"):
                        c.number_format = "0.00%"
                    elif col in ("原价", "单位成本"):
                        c.number_format = "#,##0.0000"
                    elif col in ("成本合计", "单位成本", "未税单价", "未税金额"):
                        c.number_format = "#,##0.00"
                    elif col == "原单记录":
                        key = ws.cell(c.row, 1).value
                        if key in ("税率", "毛利率", "回填时毛利率", "历史权重"):
                            c.number_format = "0.00%"
                        elif key != "保存版本":
                            c.number_format = "#,##0.00"
            ws.row_dimensions[row[0].row].height = min(400, lines * 18 + 5)

    sheets = [
        dict(
            name=name,
            title=title,
            data=[
                {k: _text(v) if isinstance(v, str) else v for k, v in row.items()}
                for row in entries
            ],
            columns=ExcelExportEngine.build_columns(entries[0], widths=widths),
        )
        for name, title, entries, widths in specs
    ]
    return ExcelExportEngine.export_multi_sheet(
        sheets, sheet_post_process=shape
    ).getvalue()
