"""把校验失败定位到字段和明细行，不返回原始输入或校验器堆栈。"""

LABELS = {
    "keyword": "检索词",
    "equipment": "设备类型",
    "request_id": "核价请求编号",
    "key": "请求编号",
    "revision": "工单版本",
    "quantity": "数量",
    "unit_cost": "未税单位成本",
    "name": "名称",
    "specification": "型号与规格",
    "reason": "工程估算依据",
    "unit": "单位",
    "title": "工单标题",
    "items": "核价清单",
    "margin_pct": "目标毛利率",
    "tax_pct": "税率",
    "ticket_id": "工单编号",
    "lead_days": "交期",
    "inquiry": "客户询盘",
    "kinds": "资料类别",
    "keep_source_ids": "沿用的附件",
    "comment": "审核意见",
    "dispositions": "风险处置",
    "overview": "技术方案",
    "confirmation": "确认依据",
    "customer_name": "客户标识",
    "files": "上传文件",
    "source": "取价来源",
    "source_id": "价格编号",
    "effort_factor": "工时调整系数",
    "excluded": "排除原因",
    "instructions": "交接说明",
    "findings": "工程经验",
    "payment_terms": "付款条款",
    "delivery_terms": "交付条款",
    "acceptance": "验收标准",
    "opportunity_id": "商机编号",
    "customer_id": "客户编号",
    "module_ids": "所选模块",
    "delivery_date": "交付日期",
    "signed_on": "实际签署日期",
    "customer_reference": "客户合同编号",
    "file_reference": "原件归档位置",
    "page": "页码",
    "page_size": "每页数量",
    "manager_id": "项目经理",
    "action": "业务操作",
    "line_model": "线体模型",
    "family": "工艺族",
    "profile": "工艺特征",
    "maturity": "技术成熟度",
    "variants": "产品型号数",
    "interfaces": "接口数",
    "cycle_seconds": "目标节拍",
    "calendar_days": "日历天数",
    "people": "投入人数",
    "work_days": "工作日",
    "hourly": "小时成本",
    "hours_per_day": "正常小时",
    "per_diem": "补贴与交通",
    "hotel": "住宿单价",
    "nights": "住宿晚数",
    "trips": "往返次数",
    "return_fare": "每次往返费用",
    "source_ref": "原始凭据",
    "baseline": "报价基础成本",
    "cause": "变更归因",
    "issue": "根因",
    "lesson": "处理建议",
    "events": "意外事件",
    "event": "风险事件",
    "probability": "发生概率",
    "fixed": "其余一次性增量",
    "response": "预防或处置",
    "phases": "交付阶段",
    "scope_note": "范围及排除依据",
    "customer_price": "客户限价",
    "history_token": "历史样本版本",
    "balance": "平均垫资额",
    "annual_pct": "年化成本",
    "overtime_hours": "加班时长",
    "overtime_rate": "加班小时成本",
    "sales_pct": "销售费率",
    "funding": "垫资区间",
    "incidents": "事件记录",
    "costs": "成本归因",
    "amount": "金额",
    "recovery": "已确认补偿",
    "travel_days": "额外驻场人天",
    "delay_days": "延期天数",
    "evidence": "成本依据",
}


def message(error):
    loc = error.get("loc") or ()
    names = [x for x in loc if x in LABELS]
    label = LABELS[names[-1]] if names else "输入内容"
    if "items" in loc:
        index = loc.index("items") + 1
        if index < len(loc) and isinstance(loc[index], int):
            label = f"第 {loc[index] + 1} 行的{label}"
    for group in ("events", "phases", "funding", "incidents", "costs"):
        if group in loc:
            pos = loc.index(group) + 1
            if pos < len(loc) and isinstance(loc[pos], int):
                label = f"{LABELS[group]}第{loc[pos] + 1}行的{label}"
    kind = error.get("type", "")
    if kind == "value_error" and any(
        k in loc
        for k in ("line_model", "events", "phases", "incidents", "funding", "basis")
    ):
        msg = str((error.get("ctx") or {}).get("error") or "")
        if msg:
            return label + "，" + msg[:130]
    context = error.get("ctx") or {}
    for code, key, template in (
        ("string_too_long", "max_length", "不能超过 {} 个字符"),
        ("string_too_short", "min_length", "至少需要 {} 个字符"),
        ("decimal_max_places", "decimal_places", "最多保留 {} 位小数"),
        ("decimal_max_digits", "max_digits", "总位数不能超过 {} 位"),
        ("decimal_whole_digits", "whole_digits", "整数部分不能超过 {} 位"),
        ("too_long", "max_length", "最多允许 {} 项"),
        ("too_short", "min_length", "至少需要 {} 项"),
        ("greater_than", "gt", "必须大于 {}"),
        ("greater_than_equal", "ge", "不能小于 {}"),
        ("less_than", "lt", "必须小于 {}"),
        ("less_than_equal", "le", "不能大于 {}"),
    ):
        if kind == code and key in context:
            return label + template.format(context[key])
    if kind.startswith("uuid"):
        return label + "不是有效的 UUID，请刷新后重试"
    if kind == "missing":
        return "请填写" + label
    if kind.startswith(("int_", "decimal_", "float_", "finite_")):
        return label + "应为有效数字"
    if kind in ("literal_error", "enum", "union_tag_invalid"):
        return label + "不在允许的选项中"
    return label + "格式不正确，请核对后重试"
