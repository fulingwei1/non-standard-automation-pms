import { useState } from "react";
import { money, explain } from "./shared";
import { asArray } from "../../utils/safeArray";
import { projectLibrary } from "../../services/projectLibrary";
import "./lineModel.css";

export const causes = {
  CUSTOMER: "客户产品或规格变更",
  DESIGN: "内部设计返工",
  INTEGRATION: "整线联调与节拍",
  SUPPLY: "供应及替代件",
  SITE: "现场未就绪与待料",
  ACCEPTANCE: "爬坡和验收整改",
  OTHER: "其他未预见事项",
};
export const stages = {
  DESIGN: "一次性工程设计",
  UNIT: "单站装调",
  FAT: "厂内整线联调及预验收",
  SITE: "进场安装与接口联调",
  RAMP: "试产爬坡",
  SAT: "终验整改及培训",
  PM: "项目管理",
  SUPPORT: "驻场与质保支持",
};
const actions = {
  CUSTOMER: "冻结工件版本和验收样件，变更先确认增量费用与延期。",
  DESIGN: "首件加工前复核接口图纸、公差链和干涉，分清首制与复制投入。",
  INTEGRATION: "先做节拍瓶颈验证，提前联测 PLC、MES 及相邻设备。",
  SUPPLY: "核对长交期和停产料号，锁定备选方案与供方交期。",
  SITE: "明确供电、气源、网络、来料和产线窗口，约定逾期驻场与返场单价。",
  ACCEPTANCE: "明确试产批量、良率、连续运行时间、换型次数和整改轮次。",
  OTHER: "列出责任人、触发条件、损失和可落实的预防措施。",
};
export function initialProfile() {
  return {
    family: "",
    stations: 1,
    variants: 1,
    interfaces: 0,
    maturity: "ADAPT",
    location: "DOMESTIC",
    cycle_seconds: "",
  };
}
function effort() {
  return {
    people: 0,
    calendar_days: 0,
    nights: 0,
    trips: 0,
    work_days: "0",
    hourly: "0",
    hours_per_day: "8",
    overtime_hours: "0",
    overtime_rate: "0",
    per_diem: "0",
    hotel: "0",
    return_fare: "0",
    fixed: "0",
  };
}
export function initialModel(history) {
  return {
    profile: initialProfile(),
    phases: [],
    events: [],
    funding: [],
    fixed_expense: "0",
    sales_pct: "0",
    customer_price: null,
    price_includes_tax: false,
    quote_mode: "TARGET",
    use_history: !!history,
    scope_note: "",
    scope_checked: false,
    strategy: "EXPECTED",
  };
}
export function Field({
  label,
  value,
  onChange,
  options,
  number = false,
  integer = false,
  min = 0,
  max,
  limit = 120,
  placeholder = "",
  disabled = false,
  multiline = false,
}) {
  const pass = (e) =>
    onChange(
      integer && e.target.value !== ""
        ? Number(e.target.value)
        : e.target.value,
    );
  const common = {
    value: value ?? "",
    onChange: pass,
    disabled,
    "aria-label": label,
  };
  return (
    <label className="lm-field">
      <span>{label}</span>
      {options ? (
        <select {...common}>
          {Object.entries(options).map(([key, title]) => (
            <option value={key} key={key}>
              {title}
            </option>
          ))}
        </select>
      ) : multiline ? (
        <textarea
          {...common}
          maxLength={limit}
          rows={2}
          placeholder={placeholder}
        />
      ) : (
        <input
          {...common}
          placeholder={placeholder}
          maxLength={limit}
          type={number || integer ? "number" : "text"}
          min={min}
          max={max}
          step={integer ? "1" : "0.01"}
        />
      )}
    </label>
  );
}
export function Profile({ value, onChange, disabled }) {
  const f = (key, label, props = {}) => (
    <Field
      label={label}
      value={value[key]}
      disabled={disabled}
      onChange={(v) => onChange({ ...value, [key]: v })}
      {...props}
    />
  );
  return (
    <div className="lm-grid">
      {f("family", "工艺族", { placeholder: "如 动力电池 EOL 线", limit: 60 })}
      {f("maturity", "技术成熟度", {
        options: { NEW: "首次开发", ADAPT: "成熟平台改型", REPEAT: "复制线" },
      })}
      {f("location", "交付区域", {
        options: { LOCAL: "本地", DOMESTIC: "异地境内", OVERSEAS: "境外" },
      })}
      {f("stations", "工位数", { integer: true, min: 1 })}
      {f("variants", "产品型号数", { integer: true, min: 1 })}
      {f("interfaces", "外部接口数", { integer: true })}
      {f("cycle_seconds", "目标节拍（秒）", { number: true, min: 0.001 })}
    </div>
  );
}
function Effort({ value, onChange, event = false }) {
  const keys = [
    ["people", "投入人数", 1],
    ["work_days", "每人工作日"],
    ["hours_per_day", "正常小时 / 日"],
    ["hourly", "正常成本 / 小时"],
    ["overtime_hours", "每人加班总小时"],
    ["overtime_rate", "加班全额 / 小时"],
    ["calendar_days", "总日历天数", 1],
    ["nights", "每人住宿晚数", 1],
    ["hotel", "住宿 / 人晚"],
    ["per_diem", "补贴交通 / 人日"],
    ["trips", "每人往返次数", 1],
    ["return_fare", "往返 / 人次"],
    ["fixed", "其余一次性增量"],
  ];
  return (
    <div className="lm-grid">
      {keys
        .filter(([key]) => !event || key !== "fixed")
        .map(([k, label, integer]) => (
          <Field
            key={k}
            number
            integer={!!integer}
            label={label}
            value={value[k]}
            onChange={(v) => onChange({ [k]: v })}
          />
        ))}
    </div>
  );
}

function Reference({ ticket, profile }) {
  const [data, show] = useState(null),
    [loading, wait] = useState(false),
    [error, fail] = useState("");
  async function lookup(page = 1) {
    wait(true);
    fail("");
    try {
      show(
        await projectLibrary.lineExperience(
          { ticket_id: Number(ticket), profile },
          page,
        ),
      );
    } catch (e) {
      show(null);
      fail(explain(e));
    } finally {
      wait(false);
    }
  }
  return (
    <div className="lm-row">
      <div className="lm-head">
        <button
          type="button"
          disabled={
            loading ||
            !ticket ||
            !profile.family?.trim() ||
            !(Number(profile.cycle_seconds) > 0)
          }
          onClick={() => lookup()}
        >
          {loading ? "正在核对完工项目…" : "查同类经验"}
        </button>
        <small>
          {!ticket
            ? "请先选择售前工单。"
            : "请先填写工艺族与节拍，核对工位、产品型号和外部接口数量。"}
        </small>
      </div>
      {error && (
        <p className="pl-warn" role="alert">
          {error}
        </p>
      )}
      {data && (
        <>
          <b>
            {data.count} 条可比线体，历史权重 {data.weight}%
          </b>
          {data.count === 0 && (
            <p>
              当前可见范围内没有已复核的同类记录。请按技术方案逐项填入事件概率和一次性增量。
            </p>
          )}
          {data.count > 0 && (
            <>
              <p>
                扣除已归因事件后的成本偏差中位数 {data.bias}
                %。每个项目在同一原因下最多记为一次发生。天数为各事件记录合计，不能直接当作项目总延误。
              </p>
              {asArray(data.statistics).map((s) => (
                <p key={s.cause}>
                  {s.label} {data.count} 项中 {s.hits} 项发生，频率{" "}
                  {s.frequency}%，受影响项目平均损失占基础估算 {s.mean_loss_pct}
                  %。共 {s.events} 次事件，{s.hours} 额外工时，延期{" "}
                  {s.delay_days} 天，增加驻场 {s.travel_days} 人天，已确认补偿{" "}
                  {money(s.recovery)}。
                </p>
              ))}
              <details>
                <summary>查看复核来源及下次改进建议</summary>
                {asArray(data.records?.items).map((row) => (
                  <div className="pl-record" key={row.sample}>
                    <b>
                      {row.code} 样本 #{row.sample} ·{" "}
                      {row.completed || "验收日期待核"}
                    </b>
                    <p>
                      原基础估算 {money(row.base)}，实际 {money(row.actual)}
                      ，偏差 {row.variance_pct}%。
                    </p>
                    {asArray(row.events).length ? (
                      asArray(row.events).map((e, i) => (
                        <small key={i}>
                          {stages[e.stage]}，{causes[e.cause]}。增量{" "}
                          {money(e.gross)}。{e.lesson}
                        </small>
                      ))
                    ) : (
                      <small>复核确认无意外增量</small>
                    )}
                  </div>
                ))}
                {data.records?.pages > 1 && (
                  <div className="lm-actions">
                    <button
                      type="button"
                      disabled={loading || data.records.page === 1}
                      onClick={() => lookup(data.records.page - 1)}
                    >
                      上一页
                    </button>
                    <span>
                      {data.records.page} / {data.records.pages}
                    </span>
                    <button
                      type="button"
                      disabled={
                        loading || data.records.page === data.records.pages
                      }
                      onClick={() => lookup(data.records.page + 1)}
                    >
                      下一页
                    </button>
                  </div>
                )}
              </details>
            </>
          )}
        </>
      )}
    </div>
  );
}
export function LineModelEditor({ value, change, history, ticket }) {
  const [nextStage, stage] = useState("FAT"),
    [cause, select] = useState("CUSTOMER");
  const update = (patch) =>
    change({
      ...value,
      ...patch,
      scope_checked: patch.scope_checked ?? false,
      history_token: undefined,
    });
  function edit(group, i, fields) {
    const next = value[group].map((a, j) =>
      j === i ? { ...a, ...fields } : a,
    );
    update({ [group]: next });
  }
  const remove = (group, i) => (
    <button
      type="button"
      onClick={() =>
        update({ [group]: value[group].filter((_, j) => j !== i) })
      }
    >
      移除本行
    </button>
  );
  const input = (key, label, props = {}) => (
    <Field
      label={label}
      value={value[key]}
      onChange={(v) => update({ [key]: v })}
      {...props}
    />
  );
  return (
    <section className="lm-box">
      <div className="lm-head">
        <div>
          <b>线体成本模型</b>
          <small>阶段投入 · 设计变更 · 驻场延期 · 双向报价</small>
        </div>
        <button
          type="button"
          aria-expanded={!!value}
          onClick={() => change(value ? null : initialModel(history))}
        >
          {value ? "关闭模型并清除参数" : "启用线体模型"}
        </button>
      </div>
      {value && (
        <>
          <p>
            只填上方清单尚未计入的成本。原清单中的机械、电气、软件与安装工时仍会计价。所有金额按未税人民币元填写。
          </p>
          <h3>1 选同类项目</h3>
          <Profile
            value={value.profile}
            onChange={(v) => update({ profile: v })}
          />
          {history ? (
            <label className="lm-check">
              <input
                type="checkbox"
                checked={value.use_history}
                onChange={(e) => update({ use_history: e.target.checked })}
              />
              参考本公司已复核且有权查看的同类完工线体
            </label>
          ) : (
            <p>当前账号无法调用历史校准，仍可核算本次工程投入和风险。</p>
          )}
          <small>
            工艺族、成熟度与交付区域相同，工位、型号、接口、节拍分别在两倍以内。3
            项以下只展示参考，5 项起显示历史成本偏差的八十分位。
          </small>
          {history && value.use_history && (
            <Reference
              key={JSON.stringify([ticket, value.profile])}
              ticket={ticket}
              profile={value.profile}
            />
          )}
          <h3>2 补充调试与差旅</h3>
          <p>
            按阶段和工种填增量。驻场补贴按日历天数，工时按实际工作日，住宿按晚数。差旅包干金额与逐项费用只计一次。
          </p>
          {value.phases.map((r, i) => (
            <div className="lm-row" key={i}>
              <div className="lm-head">
                <b>
                  {stages[r.stage]} · {i + 1}
                </b>
                {remove("phases", i)}
              </div>
              <div className="lm-grid">
                <Field
                  label="工种或范围"
                  value={r.name}
                  onChange={(v) => edit("phases", i, { name: v })}
                  limit={80}
                />
                <Field
                  label="排期或费率依据"
                  value={r.evidence}
                  onChange={(v) => edit("phases", i, { evidence: v })}
                  limit={250}
                />
              </div>
              <Effort
                value={r}
                onChange={(fields) => edit("phases", i, fields)}
              />
            </div>
          ))}
          <div className="lm-actions">
            <Field
              label="交付阶段"
              options={stages}
              value={nextStage}
              onChange={stage}
            />
            <button
              type="button"
              disabled={value.phases.length >= 32}
              onClick={() =>
                update({
                  phases: [
                    ...value.phases,
                    { ...effort(), stage: nextStage, name: "", evidence: "" },
                  ],
                })
              }
            >
              增加阶段投入
            </button>
          </div>
          <h3>3 预估一次变更会多花多少</h3>
          <small>
            同一个客户变更引起的改图、返工、复测与二次进场合为一次事件。若留守与撤场二选一，请填写相同的互斥组，压力情景只选其中之一。口头补偿不冲减成本。
          </small>
          {value.events.map((r, i) => (
            <div className="lm-row" key={i}>
              <div className="lm-head">
                <b>
                  {causes[r.cause]} · {i + 1}
                </b>
                {remove("events", i)}
              </div>
              <div className="lm-grid">
                <Field
                  label="触发事件"
                  value={r.event}
                  limit={100}
                  onChange={(v) => edit("events", i, { event: v })}
                />
                <Field
                  label="发生概率 %"
                  number
                  max={100}
                  value={r.probability}
                  onChange={(v) => edit("events", i, { probability: v })}
                />
                <Field
                  label="互斥组（选填）"
                  value={r.exclusive_group}
                  limit={30}
                  onChange={(v) => edit("events", i, { exclusive_group: v })}
                />
                <Field
                  label="材料、外协等新增额"
                  number
                  value={r.fixed}
                  onChange={(v) => edit("events", i, { fixed: v })}
                />
              </div>
              <details>
                <summary>增加人工、驻场及往返</summary>
                <Effort
                  event
                  value={r}
                  onChange={(fields) => edit("events", i, fields)}
                />
              </details>
              <Field
                label="预防措施或商务边界"
                multiline
                limit={280}
                value={r.response}
                onChange={(v) => edit("events", i, { response: v })}
              />
              <label className="lm-check">
                <input
                  type="checkbox"
                  checked={r.stress}
                  onChange={(e) =>
                    edit("events", i, { stress: e.target.checked })
                  }
                />
                将这次损失全额纳入压力情景
              </label>
            </div>
          ))}
          <div className="lm-actions">
            <Field
              label="风险来源"
              value={cause}
              options={causes}
              onChange={select}
            />
            <button
              type="button"
              disabled={value.events.length >= 40}
              onClick={() =>
                update({
                  events: [
                    ...value.events,
                    {
                      ...effort(),
                      event: causes[cause],
                      cause,
                      probability: "",
                      response: actions[cause],
                      stress: true,
                      exclusive_group: "",
                    },
                  ],
                })
              }
            >
              增加风险事件
            </button>
          </div>
          <h3>4 核对长周期垫资及经营费用</h3>
          <p>
            按两个付款节点之间的平均净垫资额和天数估算资金占用。同一段资金不重复计算。仅用于项目贡献分析。
          </p>
          {value.funding.map((r, i) => (
            <div className="lm-grid" key={i}>
              {Object.entries({
                note: "回款区间",
                balance: "平均净垫资",
                days: "占款天数",
                annual_pct: "资金年成本 %",
              }).map(([k, label]) => (
                <Field
                  key={k}
                  label={label}
                  integer={k === "days"}
                  number={k !== "note"}
                  value={r[k]}
                  onChange={(v) => edit("funding", i, { [k]: v })}
                />
              ))}
              {remove("funding", i)}
            </div>
          ))}
          <div className="lm-actions">
            <button
              type="button"
              disabled={value.funding.length >= 24}
              onClick={() =>
                update({
                  funding: [
                    ...value.funding,
                    { note: "", balance: "", days: 0, annual_pct: "" },
                  ],
                })
              }
            >
              新增垫资区间
            </button>
            {input("fixed_expense", "其他经营费用（元）", { number: true })}
            {input("sales_pct", "销售费率 %", { number: true, max: 99.99 })}
          </div>
          <h3>5 选用报价</h3>
          <div className="lm-grid">
            {input("strategy", "采用成本", {
              options: { EXPECTED: "预计交付成本", STRESS: "压力情景成本" },
            })}
            <Field
              label="客户限价（元，选填）"
              value={value.customer_price}
              number
              onChange={(v) => update({ customer_price: v || null })}
            />
            <Field
              label="限价口径"
              options={{ net: "未税", taxed: "含税" }}
              value={value.price_includes_tax ? "taxed" : "net"}
              onChange={(v) => update({ price_includes_tax: v === "taxed" })}
            />
            {input("quote_mode", "本次采用报价", {
              options: { TARGET: "按目标毛利反推", CAP: "按客户限价反算" },
            })}
          </div>
          <Field
            label="范围及排除依据"
            value={value.scope_note}
            multiline
            limit={500}
            placeholder="约定免费驻场人天、返场次数、试产批量、验收轮次和变更程序"
            onChange={(v) => update({ scope_note: v })}
          />
          <label className="lm-check">
            <input
              type="checkbox"
              checked={value.scope_checked}
              onChange={(e) => update({ scope_checked: e.target.checked })}
            />
            已核对上方清单与新增阶段、变更、差旅的范围，没有重复计价
          </label>
          {!value.scope_checked && (
            <small>
              核对后勾选，再使用下方试算。修改模型参数后须重新核对。
            </small>
          )}
        </>
      )}
    </section>
  );
}

export function ModelResult({ model: m }) {
  if (!m) return null;
  return (
    <div className="lm-box">
      <div className="lm-head">
        <b>线体测算 · {m.version}</b>
        <span>
          {m.strategy === "STRESS" ? "压力情景" : "预计交付"} ·{" "}
          {m.quote_mode === "CAP" ? "采用客户限价" : "按目标毛利报价"}
        </span>
      </div>
      <div className="pl-metrics">
        {[
          ["基础成本", m.base],
          ["基础偏差校准", m.residual],
          ["期望风险", m.reserve],
          ["目标未税报价", m.target_price],
          ["经营保本价", m.breakeven],
          ["采用报价贡献", m.offer.contribution],
        ].map(([k, v]) => (
          <div key={k}>
            <small>{k}</small>
            <strong>{money(v)}</strong>
          </div>
        ))}
      </div>
      <p>
        按
        {m.customer_net
          ? "客户未税限价 " + money(m.customer_net)
          : "目标未税报价 " + money(m.target_price)}
        核对。余量为目标毛利下还可增加的成本，负数表示还需降本。项目贡献已扣除经营费用{" "}
        {money(m.expense)}（其中资金占用 {money(m.financing)}）及销售费率{" "}
        {m.sales_pct}%。
      </p>
      <div className="lm-scroll">
        <table>
          <thead>
            <tr>
              {[
                "情景",
                "交付成本",
                "毛利额",
                "毛利率",
                "项目贡献",
                "成本余量",
                "目标毛利报价",
              ].map((k) => (
                <th key={k}>{k}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {m.scenarios.map((s) => (
              <tr key={s.name}>
                <td>{s.name}</td>
                <td>{money(s.cost)}</td>
                <td>{money(s.gross)}</td>
                <td className={!s.meets ? "pl-warn" : "pl-accent"}>
                  {s.margin}%
                </td>
                <td>{money(s.contribution)}</td>
                <td>{money(s.allowance)}</td>
                <td>{money(s.target_price)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p>
        有效样本 {m.matched} 项，历史权重 {m.weight_pct}
        %。剔除异常事件后基础偏差中位数{" "}
        {m.clean_bias_pct == null ? "暂无" : m.clean_bias_pct + "%"}
        。历史八十分位成本 {money(m.historical_p80)}。
      </p>
      {m.hour_count > 0 && (
        <p>
          有完整工时对比的样本 {m.hour_count} 项，实际工时与预计工时偏差中位数{" "}
          {m.hours_pct}%。仅提示工时，不叠加计价。
        </p>
      )}
      {m.history.map((h) => (
        <small key={h.cause}>
          {h.label} {h.hits} 项发生 / {m.matched} 项，频率 {h.frequency}
          %，受影响项目平均增量占基础成本 {h.mean_loss_pct}%
        </small>
      ))}
      {!!m.single_events?.length && (
        <details open>
          <summary>单次意外对毛利的影响</summary>
          <div className="lm-scroll">
            <table>
              <thead>
                <tr>
                  {[
                    "单独发生",
                    "新增成本",
                    "毛利率",
                    "目标毛利报价",
                    "成本余量",
                  ].map((k) => (
                    <th key={k}>{k}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {m.single_events.map((e) => (
                  <tr key={e.event}>
                    <td>{e.event}</td>
                    <td>{money(e.increment)}</td>
                    <td>{e.margin}%</td>
                    <td>{money(e.target_price)}</td>
                    <td>{money(e.allowance)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {m.daily_impact?.map((d) => (
            <small key={d.event}>
              {d.event} 团队多工作一天含住宿 {money(d.working_day)}
              ，只计食宿交通每天 {money(d.stay_only)}，全员往返一次{" "}
              {money(d.trip)}。加班与一次性费用另列。
            </small>
          ))}
          <small>
            各行在校准后的基础成本上单独测算。各项不再与期望风险相加。
          </small>
        </details>
      )}
      <details>
        <summary>费用和风险计算依据</summary>
        <p>
          原始清单 {money(m.original)} ＋ 阶段增量 {money(m.phase_total)}。另加{" "}
          {Number(m.phase_hours)} 小时。
        </p>
        {m.phases.map((s, i) => (
          <p key={i}>
            {s.stage} · {s.name} {money(s.total)}，其中正常人工{" "}
            {money(s.regular)}，加班 {money(s.overtime)}，住宿 {money(s.hotel)}
            ，补贴交通 {money(s.daily)}，往返 {money(s.trips)}，其余{" "}
            {money(s.fixed)}。{s.evidence}
          </p>
        ))}
        {m.events.map((e) => (
          <p key={e.name}>
            {e.name} 一次 {money(e.total)} × {e.probability}% ＝{" "}
            {money(e.expected)}。{e.response}
          </p>
        ))}
        {m.risks.map((e) => (
          <p key={e.cause}>
            {e.cause} 工程估计 {money(e.engineering)}，历史参考{" "}
            {money(e.history)}，采用 {money(e.weighted)}。
          </p>
        ))}
        <p>
          压力情景取预计成本、校准后基础加选定整笔事件、历史八十分位三者中的最大值。预期和压力不会重复相加。样本权重为样本数除以样本数加五，最高
          60%。
        </p>
        {m.distribution_adjustment && (
          <p>
            逐行销售单价取整，差额 {money(m.distribution_adjustment.amount)}{" "}
            已调整到「{m.distribution_adjustment.item}」。
          </p>
        )}
      </details>
      {m.notes.map((v, i) => (
        <small key={i} className="pl-warn">
          {v}
        </small>
      ))}
    </div>
  );
}
