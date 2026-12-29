"""
报价单PDF生成服务
Team 5: Quotation PDF Generator Service
"""

import os
from datetime import datetime
from typing import Optional

try:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    REPORTLAB_AVAILABLE = True
except ImportError:
    REPORTLAB_AVAILABLE = False

from app.modules.presale.models.presale_ai_quotation import PresaleAIQuotation


class QuotationPDFService:
    """报价单PDF生成服务"""

    def __init__(self):
        self.output_dir = "uploads/quotations/"
        os.makedirs(self.output_dir, exist_ok=True)

        # 注册中文字体（如果可用）
        if REPORTLAB_AVAILABLE:
            try:
                # 尝试注册常见的中文字体
                font_paths = [
                    "/System/Library/Fonts/PingFang.ttc",  # macOS
                    "/usr/share/fonts/truetype/arphic/ukai.ttc",  # Linux
                    "C:\\Windows\\Fonts\\simhei.ttf",  # Windows
                ]
                for font_path in font_paths:
                    if os.path.exists(font_path):
                        pdfmetrics.registerFont(TTFont("Chinese", font_path))
                        break
            except Exception:
                pass  # 如果字体注册失败，使用默认字体

    def generate_pdf(
        self, quotation: PresaleAIQuotation, company_info: Optional[dict] = None
    ) -> str:
        """
        生成PDF报价单
        Args:
            quotation: 报价单对象
            company_info: 公司信息（logo路径、名称、地址等）
        Returns:
            PDF文件路径
        """
        if not REPORTLAB_AVAILABLE:
            raise RuntimeError(
                "ReportLab is not installed. Please install it: pip install reportlab"
            )

        # 生成PDF文件名
        filename = f"quotation_{quotation.quotation_number}.pdf"
        filepath = os.path.join(self.output_dir, filename)

        # 创建PDF文档
        doc = SimpleDocTemplate(
            filepath,
            pagesize=A4,
            rightMargin=2 * cm,
            leftMargin=2 * cm,
            topMargin=2 * cm,
            bottomMargin=2 * cm,
        )

        # 构建PDF内容
        story = []

        # 添加公司Logo（如果提供）
        if company_info and company_info.get("logo_path"):
            logo_path = company_info["logo_path"]
            if os.path.exists(logo_path):
                logo = Image(logo_path, width=4 * cm, height=2 * cm)
                story.append(logo)
                story.append(Spacer(1, 0.5 * cm))

        # 标题
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "CustomTitle",
            parent=styles["Heading1"],
            fontSize=24,
            textColor=colors.HexColor("#1a1a1a"),
            alignment=1,  # 居中
        )
        story.append(Paragraph("报价单", title_style))
        story.append(Spacer(1, 0.5 * cm))

        # 报价单基本信息
        info_data = [
            [
                "报价单编号:",
                quotation.quotation_number,
                "日期:",
                quotation.created_at.strftime("%Y-%m-%d"),
            ],
            [
                "报价类型:",
                self._get_type_display(quotation.quotation_type),
                "有效期:",
                f"{quotation.validity_days}天",
            ],
            ["版本:", f"V{quotation.version}", "状态:", self._get_status_display(quotation.status)],
        ]

        info_table = Table(info_data, colWidths=[3 * cm, 6 * cm, 2 * cm, 5 * cm])
        info_table.setStyle(
            TableStyle(
                [
                    ("FONT", (0, 0), (-1, -1), "Helvetica", 10),
                    ("ALIGN", (0, 0), (0, -1), "RIGHT"),
                    ("ALIGN", (2, 0), (2, -1), "RIGHT"),
                    ("TEXTCOLOR", (0, 0), (0, -1), colors.grey),
                    ("TEXTCOLOR", (2, 0), (2, -1), colors.grey),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ]
            )
        )
        story.append(info_table)
        story.append(Spacer(1, 1 * cm))

        # 报价项清单标题
        story.append(Paragraph("报价项清单", styles["Heading2"]))
        story.append(Spacer(1, 0.3 * cm))

        # 报价项表格
        items_data = [["序号", "项目名称", "数量", "单位", "单价(¥)", "金额(¥)"]]

        for idx, item in enumerate(quotation.items, 1):
            items_data.append(
                [
                    str(idx),
                    item["name"],
                    str(item["quantity"]),
                    item["unit"],
                    f"{float(item['unit_price']):,.2f}",
                    f"{float(item['total_price']):,.2f}",
                ]
            )

        items_table = Table(
            items_data, colWidths=[1.5 * cm, 7 * cm, 2 * cm, 2 * cm, 3 * cm, 3 * cm]
        )
        items_table.setStyle(
            TableStyle(
                [
                    ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 11),
                    ("FONT", (0, 1), (-1, -1), "Helvetica", 10),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#4a90e2")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                    ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("GRID", (0, 0), (-1, -1), 1, colors.grey),
                    (
                        "ROWBACKGROUNDS",
                        (0, 1),
                        (-1, -1),
                        [colors.white, colors.HexColor("#f5f5f5")],
                    ),
                ]
            )
        )
        story.append(items_table)
        story.append(Spacer(1, 0.5 * cm))

        # 价格汇总
        summary_data = [
            ["小计:", f"¥{float(quotation.subtotal):,.2f}"],
            ["税费:", f"¥{float(quotation.tax):,.2f}"],
            ["折扣:", f"-¥{float(quotation.discount):,.2f}"],
            ["总计:", f"¥{float(quotation.total):,.2f}"],
        ]

        summary_table = Table(summary_data, colWidths=[14 * cm, 4 * cm])
        summary_table.setStyle(
            TableStyle(
                [
                    ("FONT", (0, 0), (-1, 2), "Helvetica", 11),
                    ("FONT", (0, 3), (-1, 3), "Helvetica-Bold", 13),
                    ("ALIGN", (0, 0), (-1, -1), "RIGHT"),
                    ("TEXTCOLOR", (0, 3), (-1, 3), colors.HexColor("#e74c3c")),
                    ("LINEABOVE", (0, 3), (-1, 3), 2, colors.black),
                ]
            )
        )
        story.append(summary_table)
        story.append(Spacer(1, 1 * cm))

        # 付款条款
        if quotation.payment_terms:
            story.append(Paragraph("付款条款", styles["Heading2"]))
            story.append(Spacer(1, 0.3 * cm))

            # 处理多行付款条款
            terms_lines = quotation.payment_terms.split("\n")
            for line in terms_lines:
                story.append(Paragraph(line, styles["Normal"]))

            story.append(Spacer(1, 0.5 * cm))

        # 备注
        if quotation.notes:
            story.append(Paragraph("备注", styles["Heading2"]))
            story.append(Spacer(1, 0.3 * cm))
            story.append(Paragraph(quotation.notes, styles["Normal"]))
            story.append(Spacer(1, 0.5 * cm))

        # 页脚信息
        footer_text = f"本报价单自{quotation.created_at.strftime('%Y年%m月%d日')}起{quotation.validity_days}天内有效"
        story.append(Spacer(1, 1 * cm))
        story.append(Paragraph(footer_text, styles["Italic"]))

        # 生成PDF
        doc.build(story)

        return filepath

    def generate_comparison_pdf(
        self,
        quotations: list | None = None,
        company_info: Optional[dict] = None,
        *,
        tiers: list[dict] | None = None,
        include_margin: bool = False,
        recommendation: str | None = None,
    ) -> str:
        """
        生成多档方案对比 PDF。

        兼容旧调用：传入 3 份 PresaleAIQuotation。
        新调用：传入 tiers 载荷（由 lifecycle.config_tiers.build_comparison_payload 生成）。

        客户版（include_margin=False）不输出成本底价与毛利。
        """
        del company_info  # 对比页暂不嵌入 Logo，保留参数兼容旧调用
        if not REPORTLAB_AVAILABLE:
            raise RuntimeError(
                "ReportLab is not installed. Please install it: pip install reportlab"
            )

        legacy_mode = bool(quotations) and not tiers
        columns = self._normalize_comparison_columns(
            quotations, tiers, legacy_labels=legacy_mode
        )
        if not columns:
            raise ValueError("至少需要 1 套配置方案才能导出对比")
        if len(columns) > 3:
            raise ValueError("对比 PDF 最多支持 3 套配置方案")

        filename = f"quotation_comparison_{datetime.now().strftime('%Y%m%d%H%M%S')}.pdf"
        filepath = os.path.join(self.output_dir, filename)

        doc = SimpleDocTemplate(
            filepath,
            pagesize=A4,
            rightMargin=2 * cm,
            leftMargin=2 * cm,
            topMargin=2 * cm,
            bottomMargin=2 * cm,
        )

        story = []
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "CustomTitle",
            parent=styles["Heading1"],
            fontSize=20,
            textColor=colors.HexColor("#1a1a1a"),
            alignment=1,
        )
        edition = "内部评审版" if include_margin else "客户版"
        story.append(Paragraph(f"报价方案对比（{edition}）", title_style))
        story.append(Spacer(1, 1 * cm))

        labels = [c["label"] for c in columns]
        comparison_data = [["项目", *labels]]
        comparison_data.append(
            ["总价", *[f"¥{float(c['total']):,.0f}" for c in columns]]
        )
        comparison_data.append(
            ["配置项数量", *[f"{c['item_count']}项" for c in columns]]
        )
        comparison_data.append(
            ["预计交期", *[f"{c['lead_days']}天" for c in columns]]
        )
        comparison_data.append(
            ["有效期", *[f"{c['validity_days']}天" for c in columns]]
        )
        comparison_data.append(
            ["优惠折扣", *[f"¥{float(c['discount']):,.0f}" for c in columns]]
        )
        if include_margin:
            comparison_data.append(
                [
                    "成本合计",
                    *[
                        f"¥{float(c.get('cost_total') or 0):,.0f}"
                        if c.get("cost_total") is not None
                        else "-"
                        for c in columns
                    ],
                ]
            )
            comparison_data.append(
                [
                    "毛利率",
                    *[
                        f"{float(c.get('gross_margin') or 0):.2f}%"
                        if c.get("gross_margin") is not None
                        else "-"
                        for c in columns
                    ],
                ]
            )

        col_width = 16 * cm / (1 + len(columns))
        comparison_table = Table(
            comparison_data, colWidths=[col_width] * (1 + len(columns))
        )
        comparison_table.setStyle(
            TableStyle(
                [
                    ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 12),
                    ("FONT", (0, 1), (-1, -1), "Helvetica", 11),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#4a90e2")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                    ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("GRID", (0, 0), (-1, -1), 1, colors.grey),
                    (
                        "ROWBACKGROUNDS",
                        (0, 1),
                        (-1, -1),
                        [colors.white, colors.HexColor("#f5f5f5")],
                    ),
                ]
            )
        )
        story.append(comparison_table)
        story.append(Spacer(1, 0.8 * cm))

        story.append(Paragraph("配置差异与核心亮点", styles["Heading2"]))
        story.append(Spacer(1, 0.3 * cm))
        for col in columns:
            story.append(Paragraph(f"<b>{col['label']}</b>", styles["Normal"]))
            story.append(
                Paragraph(f"配置差异：{col.get('config_diff') or '—'}", styles["Normal"])
            )
            story.append(
                Paragraph(
                    f"核心亮点：{col.get('highlights') or '—'}", styles["Normal"]
                )
            )
            story.append(Spacer(1, 0.3 * cm))

        story.append(Paragraph("推荐方案", styles["Heading2"]))
        story.append(Spacer(1, 0.3 * cm))
        if recommendation:
            text = recommendation
        elif legacy_mode and len(columns) == 3:
            text = (
                "我们推荐选择<b>标准版</b>方案，"
                "该方案在功能完整性和性价比之间达到了最佳平衡。"
            )
        else:
            selected = next((c for c in columns if c.get("is_selected")), None)
            pick = selected or next(
                (c for c in columns if c.get("tier_code") == "standard"),
                columns[min(1, len(columns) - 1)],
            )
            text = (
                f"我们推荐选择<b>{pick['label']}</b>方案，"
                "该方案在功能完整性和性价比之间达到了最佳平衡。"
            )
        story.append(Paragraph(text, styles["Normal"]))
        if not include_margin:
            story.append(Spacer(1, 0.5 * cm))
            story.append(
                Paragraph(
                    "本文件为客户版对比，不含内部成本底价与毛利率信息。",
                    styles["Italic"],
                )
            )

        doc.build(story)
        return filepath

    def _normalize_comparison_columns(
        self,
        quotations: list | None,
        tiers: list[dict] | None,
        *,
        legacy_labels: bool = False,
    ) -> list[dict]:
        if tiers:
            return [
                {
                    "tier_code": t.get("tier_code"),
                    "label": t.get("tier_label")
                    or self._get_type_display(
                        t.get("tier_code"), legacy=legacy_labels
                    ),
                    "total": t.get("total") or 0,
                    "item_count": t.get("item_count")
                    or len(t.get("items") or []),
                    "lead_days": t.get("lead_days") or 0,
                    "validity_days": t.get("validity_days") or 30,
                    "discount": t.get("discount") or 0,
                    "highlights": t.get("highlights") or "",
                    "config_diff": t.get("config_diff") or "",
                    "is_selected": bool(t.get("is_selected")),
                    "cost_total": t.get("cost_total"),
                    "gross_margin": t.get("gross_margin"),
                }
                for t in tiers
            ]
        if not quotations:
            return []
        order = {"basic": 0, "standard": 1, "premium": 2}
        ordered = sorted(
            quotations,
            key=lambda q: order.get(
                q.quotation_type.value
                if hasattr(q.quotation_type, "value")
                else str(q.quotation_type),
                99,
            ),
        )
        return [
            {
                "tier_code": q.quotation_type.value
                if hasattr(q.quotation_type, "value")
                else q.quotation_type,
                "label": self._get_type_display(q.quotation_type, legacy=True),
                "total": q.total or 0,
                "item_count": len(q.items or []),
                "lead_days": getattr(q, "lead_days", None) or 0,
                "validity_days": q.validity_days or 30,
                "discount": q.discount or 0,
                "highlights": getattr(q, "notes", None) or "",
                "config_diff": "",
                "is_selected": False,
                "cost_total": None,
                "gross_margin": None,
            }
            for q in ordered
        ]

    def _get_type_display(self, quotation_type, *, legacy: bool = True) -> str:
        """获取报价类型显示名称。

        默认沿用旧标签（基础版/标准版/高级版）以兼容存量 PDF 与单测；
        多档流程通过 tier_label 传入「降本版/标配版/高配版」。
        """
        key = (
            quotation_type.value
            if hasattr(quotation_type, "value")
            else quotation_type
        )
        legacy_map = {"basic": "基础版", "standard": "标准版", "premium": "高级版"}
        modern_map = {"basic": "降本版", "standard": "标配版", "premium": "高配版"}
        mapping = modern_map if not legacy else legacy_map
        return mapping.get(key, "未知")

    def _get_status_display(self, status) -> str:
        """获取状态显示名称"""
        status_map = {
            "draft": "草稿",
            "pending_approval": "待审批",
            "approved": "已审批",
            "sent": "已发送",
            "accepted": "已接受",
            "rejected": "已拒绝",
        }
        return status_map.get(status.value if hasattr(status, "value") else status, "未知")
