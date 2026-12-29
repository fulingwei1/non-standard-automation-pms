"""无已验收参照时按已确认的设备类型分解工作，不推断价格、品牌或可承诺指标。"""

import re

from .requirements import EQUIPMENT, FIELDS

# 仅是初步选型范围。没有原始型号或报价时单价留空，按设备包占位。
COMMON = ("控制与追溯", ("控制器与输入输出模块", "操作终端及工控机", "电控柜与线束"))
TEST = (
    "测试与信号调理",
    ("信号切换及调理模块", "测试仪器及采集通道", "测试供电及负载"),
)
FUNCTIONS = {
    "ICT": (
        ("针床与接触", ("定位针床及压合机构", "测试探针及转接板")),
        ("在线测试", ("在线测试仪", "模拟及数字切换模块")),
        COMMON,
    ),
    "FCT": (("定位与接触", ("定位夹具", "接触探针及连接线束")), TEST, COMMON),
    "EOL": (("上下料与对接", ("产品定位及对接机构", "上料与下料单元")), TEST, COMMON),
    "BMS": (
        ("电芯模拟与采集", ("电芯模拟单元", "电压及温度采集模块")),
        ("电气接口", ("总线通信适配器", "被测件转接及隔离模块")),
        COMMON,
    ),
    "AOI": (
        ("图像采集", ("工业相机", "镜头及光学支架")),
        ("光源与定位", ("光源及控制器", "定位和触发机构")),
        ("处理及判定", ("图像处理工控机", "判定与剔除接口")),
    ),
    "ATE": (("被测件接口", ("转接夹具", "接口线束及端子")), TEST, COMMON),
}
GENERIC = (
    ("定位与工装", ("产品承载和定位工装", "支架及安装底座")),
    ("工艺执行与检测", ("工艺执行机构", "检测及传感组件")),
    COMMON,
)


def _equipment(values):
    codes = set(re.findall(EQUIPMENT, values["equipment"], re.I))
    return next(iter(codes)).upper() if len(codes) == 1 else ""


def draft_components(values):
    functions = FUNCTIONS.get(_equipment(values), GENERIC)
    sections = list(functions)
    interfaces = values["interface"]
    options = []
    if re.search("扫码|条码|二维码", values["process"] + interfaces):
        options.append("读码器及安装件")
    if re.search(
        r"CAN|RS[- ]?(232|485)|EtherCAT|Modbus|TCP/IP", interfaces, re.I
    ) and not any("总线通信适配器" in parts for _, parts in sections):
        options.append("通信适配器")
    if options:
        sections.append(("识别与通信", tuple(options)))
    if re.search(r"联锁|互锁|光栅|急停|防护", values["safety"]):
        sections.append(("防护需求评估", ("防护与联锁组件",)))
    modules = []
    rows = []
    for name, parts in sections:
        modules.append(
            dict(name=name, recommended=False, count=len(parts), examples=list(parts))
        )
        for part in parts:
            rows.append(
                dict(
                    name=part,
                    category="材料",
                    quantity="1",
                    unit="套",
                    source="estimate",
                    unit_cost=None,
                    kind="CONCEPT",
                    group=name,
                    specification="",
                    price_status="待询价",
                    selection_note=(
                        "按 " + interfaces + " 核对协议和通道数"
                        if part == "通信适配器"
                        else "按 " + values["product"] + " 核实产品版本和工装数量"
                        if "夹具" in part or "针床" in part
                        else "待确认规格、数量及供货方"
                    )[:200],
                )
            )
    return modules, rows


def technical_outline(values, modules, reference):
    """按用户确认的事实生成可修改草案，明确区分目标、拟议实现和录入缺项。"""
    kind = _equipment(values)
    method = {
        "FCT": "按产品版本加载测试配方。定位接触后逐项执行功能测试，保存实测值和判定结果，失败件保留复测记录。",
        "ICT": "以客户确认的测试点和网络表建立针床映射，核对覆盖范围、接触可靠性和换型方式。",
        "EOL": "对接上下游工站，按序列号绑定测试记录和放行结果，确认异常分流、复测和防重测逻辑。",
        "AOI": "按缺陷分类准备合格与缺陷样本，验证成像覆盖和判定规则，分别记录误判与漏判。",
        "BMS": "按接口表配置模拟与采集通道，逐项对应报文、预期响应和判定条件，核对异常退出要求。",
        "ATE": "按测试项分配激励、采集及切换资源，逐项核对量程、通道数、校准要求和并发冲突。",
    }.get(
        kind,
        "按工序确认设备输入、工件定位、执行动作和输出判定，单独定义异常停机、恢复和复测流程。",
    )
    boundary = "、".join(
        FIELDS[k][0] for k in ("stations", "power", "delivery") if not values.get(k)
    )
    steps = [
        f"设备范围  {values['product']} · {values['equipment']}",
        "客户工艺  " + values["process"],
        "拟议实现  " + method,
        "功能模块  " + "、".join(m["name"] for m in modules),
        f"节拍验证  目标 {values['cycle']}。请按上下料、定位、测试、判定与数据回传分别实测，核对并行边界。"
        + ("工位配置为 " + values["stations"] + "。" if values.get("stations") else ""),
        f"精度验证  按 {values['accuracy']} 选择量程与测量方案，使用客户确认的样件复核重复性。",
        f"系统对接  {values['interface']}。双方需确认协议、字段、判定码、数据留存和离线补传规则。",
        f"现场条件  {values['site']}。{values['safety']}。详细设计前须完成工程复核。",
        "出厂与现场验收  "
        + values["acceptance"]
        + "。出厂前核对样件与记录，现场复验双方确认的边界条件。",
    ]
    for key in ("power", "delivery"):
        if values.get(key):
            steps.append(f"{FIELDS[key][0]}  {values[key]}")
    if boundary:
        steps.append(f"待澄清  {boundary}。相关内容不作为已确定的交付条件。")
    steps.append(
        "复用依据  "
        + reference["code"]
        + " · "
        + reference["name"]
        + "。需对照当前产品、工装及供货范围确认适配差异。"
        if reference
        else "选型说明  当前为概念初稿。各项数量按功能包暂列，需逐项核对工位数、型号、数量及客供范围。"
    )
    return "\n".join(steps)
