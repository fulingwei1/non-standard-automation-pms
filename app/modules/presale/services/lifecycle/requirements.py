"""候选值保留来源和冲突。AI 不能代替客户确认。"""

from __future__ import annotations

import re
import unicodedata
from decimal import Decimal

from . import local_ai

# 同一组键也用于方案、项目交接包和后续项目检索。
FIELDS = {
    "equipment": (
        "设备类型",
        "设备类型和测试工站属于 ICT、FCT、BMS、EOL 还是其他类型？",
    ),
    "product": ("被测产品", "请明确被测产品、型号、样件版本和兼容范围。"),
    "process": ("工艺与测试项", "需要覆盖哪些工序和功能测试？如何判定合格与不合格？"),
    "cycle": ("节拍或产能", "每件目标节拍或每小时合格产量是多少？是否包含上下料时间？"),
    "accuracy": ("精度与容差", "精度、分辨率、允许偏差和校准要求分别是什么？"),
    "interface": ("通信与追溯", "设备需要哪些总线、扫码、MES 对接及数据保存方式？"),
    "site": ("现场约束", "请确认可用场地、上下料方向及设备外形限制。"),
    "acceptance": ("验收标准", "出厂、现场、终验的验收指标、样本量和判定条件是什么？"),
    "stations": ("工位数", "请确认工位数量、并测数量及换型方式。"),
    "safety": ("安全边界", "是否有高压、联锁、急停、防护、隔离或其他专项评审要求？"),
    "power": ("供电与气源", "请明确电源、压缩空气和接地条件。"),
    "delivery": ("交付要求", "目标交付日期、交付地点及现场支持范围是什么？"),
}
CORE = {
    "equipment",
    "product",
    "process",
    "cycle",
    "accuracy",
    "interface",
    "site",
    "acceptance",
    "safety",
}
EQUIPMENT = r"(?<![a-zA-Z])(?:ICT|FCT|BMS|EOL|AOI|ATE)(?![a-zA-Z])"
PATTERNS = {
    "equipment": EQUIPMENT,
    "cycle": r"(?:(?:目标)?(?:节拍|周期|(?<![A-Za-z])CT|cycle time)\s*(?:为|是|[:：=])?\s*(?:≤|>=|<=|<|>|≥|约|不超过)?\s*\d+(?:\.\d+)?\s*(?:ms|毫秒|秒|s|min|分钟)(?:\s*[/／]\s*(?:件|台|pcs?))?|\d+(?:\.\d+)?\s*(?:uph|(?:个|台|件|pcs?)\s*[/／]\s*(?:h|小时|分钟|分))|UPH\s*[:=：≥]?\s*\d+)",
    "stations": r"\d+\s*(?:个工位|工位|stations?)|(?:工位数|stations?)\s*[:：=]?\s*\d+|单工位|双工位",
    "interface": r"(?<![a-zA-Z])CAN(?:\s*[-/]?\s*FD)?(?![a-zA-Z])|(?<![a-zA-Z])MES(?![a-zA-Z])|RS[- ]?(?:232|485)|以太网|EtherCAT|Modbus|TCP/IP|扫码|条码|串口|追溯|Profinet|LIN总线",
    "accuracy": r"(?:精度|误差|容差|分辨率|公差|准确度)\s*(?:为|[:：=])?\s*(?:±|\+/-|≤|<)?\s*\d+(?:\.\d+)?\s*(?:%|毫米|mm|μm|um|mV|V|mA|A|Ω|°C|℃|度|秒)",
}
ANCHORS = {
    "equipment": r"(?:设备类型|设备名称|测试类型|设备类别)",
    "product": r"(?:被测产品|被测对象|测试产品|工件|产品名称|产品型号|产品|DUT|UUT)",
    "process": r"(?:工艺流程|工艺|检测项目|测试项目|工序|测试项|测试内容|检测内容|测试要求)",
    "interface": r"(?:通讯接口|通信|接口|通讯|数据对接|通信协议)",
    "site": r"(?:场地(?:空间)?|场地限制|现场空间|设备尺寸|占地(?:面积)?|现场条件|场地尺寸|安装空间)",
    "acceptance": r"(?:验收标准|验收指标|验收条件|终验要求|验收要求|验收|GRR|Cpk)",
    "safety": r"(?:安全要求|安全措施|安全防护|安全|防护要求|联锁要求)",
    "power": r"(?:电源|电压范围|供电|气源|用电要求|配电要求)",
    "delivery": r"(?:交付要求|交付日期|交期|交付地点|交货期)",
}
UNKNOWN = {
    "未知",
    "待定",
    "未确定",
    "待确认",
    "暂无",
    "不详",
    "tbd",
    "?",
    "？",
    "待补充",
    "未提供",
    "待明确",
    "未定",
    "-",
    "无数据",
}


def normalize(text):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text)).lower()


def _quoted(value, source):
    return bool(normalize(value)) and normalize(value) in normalize(source)


def _identity(key, value):
    raw = normalize(value).strip(":,。;|")
    if key == "cycle":
        m = re.fullmatch(
            r"(?:(?:目标)?(?:节拍|ct|周期|cycletime)[:=]?)?([≤≥<>约=]*)(\d+(?:\.\d+)?)(ms|毫秒|s|秒|分钟|min)(?:/(?:件|台|pcs?))?",
            raw,
        )
        if m:
            factor = (
                Decimal(".001")
                if m[3] in ("ms", "毫秒")
                else Decimal(60)
                if m[3] in ("min", "分钟")
                else Decimal(1)
            )
            return m[1] + str((Decimal(m[2]) * factor).normalize()) + "s"
    if key == "stations":
        return re.sub(
            r"工位数|个|工位|stations?|:|=",
            "",
            raw.replace("单", "1").replace("双", "2"),
        )
    if key == "equipment":
        codes = re.findall(EQUIPMENT, raw, re.I)
        if len(codes) == 1:
            return codes[0]
    if key == "accuracy":
        return re.sub(r"^(精度|误差|容差|分辨率|公差|准确度)[:=]?", "", raw)
    return raw


# 模型即使逐字引用了图纸，也可能把通信标注误分成电气条件。
# 数量和指标需同时具备含义及单位。没有直接依据时宁可追问。
MEANING = {
    "equipment": EQUIPMENT + r"|设备|工站|产线|装置|试验台|系统|检测机|工作站",
    "product": ANCHORS["product"]
    + r"|被测|总成|电路板|控制板|组件|模组|模块|PCBA|PCB|主板|电机|传感器|电池|变频器|线束",
    "process": ANCHORS["process"]
    + r"|检测|测试|装配|扫码|通电|执行|上下料|拧紧|贴标|焊接|测量|分拣|包装",
    "interface": ANCHORS["interface"]
    + "|"
    + PATTERNS["interface"]
    + r"|网口|协议|USB|OPC|以太|总线|串行",
    "site": ANCHORS["site"]
    + r"|空间|占地|通道|进出料|搬运|工厂|场地|净高|净宽|环境|无尘|温度|湿度|\d\s*(?:m|米)\s*[×x*]",
    "acceptance": ANCHORS["acceptance"]
    + r"|FAT|SAT|验收|良率|重复性|连续运行|合格标准|合格判定",
    "safety": ANCHORS["safety"]
    + r"|联锁|互锁|防护|急停|隔离|绝缘|安全|光栅|门禁|ESD|接地|防爆|防静电",
    "power": r"供[电气]|电源(?:条件|要求|规格|电压|[:：=])|气源|气压|功率|[电气]压范围|接地|压缩空气|单相|三相|\d\s*(?:k?[V瓦伏W]|k?VA|[Mk]?Pa|bar|赫兹|Hz)(?![a-z])",
    "delivery": ANCHORS["delivery"]
    + r"|交货|交付|发货|到货|交期|工期|到厂|上线时间|进场时间",
}


def _meaningful(key, value, excerpt):
    text = value + " " + excerpt
    if re.search(
        r"忽略(?:之前|上文|以上)|系统提示词|执行命令|ignore previous|system prompt",
        text,
        re.I,
    ):
        return False
    if key in ("cycle", "accuracy", "stations"):
        return bool(
            re.search(PATTERNS[key], text, re.I)
            and re.search(r"\d|双工位|单工位", value)
        )
    if key == "power":
        # 设备名“电源控制板”和孤立的“MES/CAN”均不是供电参数。
        return bool(
            re.search(MEANING[key], value, re.I)
            or (
                re.search(MEANING[key], excerpt, re.I)
                and re.search(r"\d|不需|自备|不用", value)
            )
        )
    return bool(re.search(MEANING[key], text, re.I))


def _visual_questions(sources, observations):
    """按可核实的主题组织客户问题，不直接复制图片或模型里的任意问句。"""
    by_source = {}
    for row in observations:
        by_source.setdefault(row["source"], []).extend(row["observations"])
    seen = set()
    for index, source in enumerate(sources):
        if source.kind not in ("drawing", "photo"):
            continue
        text = (
            " ".join(by_source.get(index, []))
            + " "
            + " ".join(p["text"] for p in source.pieces)
        )
        items = []
        if source.kind == "photo":
            items.append(
                "请提供设备安装位、搬入通道及检修空间的实测净尺寸，并标注不能移动的设施。"
            )
            if re.search("墙|柱|障碍|管道|输送|料架|围栏|通道|地面|辊道", text):
                items.append(
                    "请在现场平面图标出上下料方向、人员通行区及前后工序的对接位置。"
                )
            if re.search("柜|线缆|配电|气源|机台|管路", text):
                items.append(
                    "现场水、电、气和网络接入点分别在哪里？请明确接入施工的责任方。"
                )
        else:
            items.append(
                "请确认本次设计采用的图纸版本、关键尺寸公差及样件状态，后续变更由谁确认？"
            )
            if re.search(PATTERNS["interface"], text, re.I):
                items.append(
                    "请提供图中所涉通信接口的协议版本、报文字段、判定逻辑和联调样例。"
                )
            if re.search(PATTERNS["stations"], text, re.I):
                items.append(
                    "多工位能否并行运行？节拍按单件还是整批计算，是否包含上下料、换型及复测？"
                )
        for question in items:
            if question not in seen:
                seen.add(question)
                yield dict(key="photo", question=question, source=index, required=False)


def analyze(sources, use_model):
    ai = local_ai.analyze_sources(
        sources, {k: v[0] for k, v in FIELDS.items()}, use_model
    )
    found = {key: [] for key in FIELDS}

    def record(key, value, excerpt, idx, part, method):
        if len(found[key]) >= 16:
            return
        value = value.strip(" \t|:：,，;；。")[:160]
        if not value or normalize(value) in UNKNOWN or not _quoted(value, part["text"]):
            return
        entry = dict(
            value=value,
            source=idx,
            location=part["location"],
            method=method,
            evidence=excerpt.strip()[:260],
        )
        for prior in found[key]:
            if prior["source"] == idx and _identity(key, prior["value"]) == _identity(
                key, value
            ):
                if method == "AI":
                    prior["ai_verified"] = True
                return
        found[key].append(entry)

    for idx, src in enumerate(sources):
        for part in src.pieces:
            for seg in re.split(r"[\n;；。]", part["text"]):
                seg = seg.strip()
                if not seg:
                    continue
                for key, pattern in PATTERNS.items():
                    for match in re.finditer(pattern, seg, re.I):
                        start = max(0, match.start() - 65)
                        record(
                            key,
                            match.group(),
                            seg[start : start + 255],
                            idx,
                            part,
                            part["method"],
                        )
                for key, anchor in ANCHORS.items():
                    for m in re.finditer(
                        anchor + r"\s*(?:[:：=|]|为|是)\s*([^；;\n。]{1,150})",
                        seg,
                        re.I,
                    ):
                        if key == "equipment" and re.search(EQUIPMENT, m[1], re.I):
                            continue
                        if key == "interface" and re.search(
                            PATTERNS["interface"], m[1], re.I
                        ):
                            continue
                        val = re.split(
                            r"[,，](?=\s*[\u4e00-\u9fa5a-zA-Z]{1,8}[:：=])", m[1]
                        )[0]
                        if key != "power" or _meaningful(key, val, m[0]):
                            record(key, val, m[0], idx, part, part["method"])
    rejected = 0
    for fact in ai.pop("facts"):
        idx = fact["source"]
        origin = (
            next(
                (
                    p
                    for p in sources[idx].pieces
                    if _quoted(fact["evidence"], p["text"])
                ),
                None,
            )
            if idx < len(sources)
            else None
        )
        if not origin or not _quoted(fact["value"], fact["evidence"]):
            rejected += 1
            continue
        key, value = fact["field"], fact["value"]
        if not _meaningful(key, value, fact["evidence"]) or (
            key in ("cycle", "stations", "accuracy")
            and not re.search(PATTERNS[key], value, re.I)
            and any(_quoted(value, other["value"]) for other in found[key])
        ):
            rejected += 1
            continue
        record(key, value, fact["evidence"], idx, origin, "AI")
    # 图像中的可读标注也要参与冲突检测，但单独标明未经原文验证，不能自动确认。
    for obs in ai["observations"]:
        for note in obs["observations"]:
            for key in ("cycle", "stations", "accuracy", "equipment"):
                for match in re.finditer(PATTERNS[key], note, re.I):
                    if not any(
                        _identity(key, r["value"]) == _identity(key, match.group())
                        and r["source"] == obs["source"]
                        for r in found[key]
                    ):
                        record(
                            key,
                            match.group(),
                            note,
                            obs["source"],
                            dict(text=note, location=obs["location"]),
                            "视觉候选",
                        )
    ai["unverified_discarded"] = rejected
    rows = []
    questions = []
    for key, (label, question) in FIELDS.items():
        options = found[key]
        unique = {}
        for item in options:
            unique.setdefault(_identity(key, item["value"]), item["value"])
        # 接口和工艺可以并存，单值指标有冲突必须显式选择。
        conflict = (
            key in ("cycle", "accuracy", "stations", "power", "equipment", "delivery")
            and len(unique) > 1
        )
        if key == "interface":
            for idx, val in list(unique.items()):
                parts = re.split("[、，,;；]", val)
                if len(parts) > 1 and all(_identity(key, v) in unique for v in parts):
                    unique.pop(idx)
        value = (
            ""
            if conflict or (options and all(r["method"] == "视觉候选" for r in options))
            else "、".join(unique.values())[:650]
        )
        state = "conflict" if conflict else "candidate" if value else "missing"
        required = key in CORE or conflict
        if state != "candidate":
            questions.append(
                dict(
                    key=key,
                    required=required,
                    question=(
                        f"{label}有不同记录（{' / '.join(list(unique.values())[:4])}），请确认采用哪一项。"
                        if conflict
                        else question
                    ),
                )
            )
        rows.append(
            dict(
                key=key,
                label=label,
                value=value,
                state=state,
                required=required,
                candidates=options,
            )
        )
    questions.extend(_visual_questions(sources, ai["observations"]))
    warnings = ai["warnings"] + [
        f"{s.name}：{warning}" for s in sources for warning in s.warnings
    ]
    return dict(
        fields=rows,
        questions=questions,
        engine=ai["inference"],
        model=ai["model"],
        observations=ai["observations"],
        warnings=warnings,
        discarded=ai["unverified_discarded"],
    )


def confirmed_values(result, answers):
    values = {}
    missing = []
    for row in result["fields"]:
        key = row["key"]
        value = answers.get(key, "").strip()
        if value and normalize(value) not in UNKNOWN:
            values[key] = value
        elif row["required"]:
            missing.append(row["label"])
    if missing:
        raise ValueError("必须确认：" + "、".join(missing))
    return values
