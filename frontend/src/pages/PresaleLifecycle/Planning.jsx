import { LineModelEditor } from "../PresaleProjectLibrary/LineModel";
import { useEffect, useState } from "react";
import { Plus } from "lucide-react";
import ModuleConfiguratorPanel from "../../components/presale/ModuleConfiguratorPanel";

export { ModuleConfiguratorPanel };
import { Summary, Line } from "../PresaleProjectLibrary/CostFields";
import { makeRow, lossOK, lossFields } from "../PresaleProjectLibrary/costRows";
import {
  Feedback,
  tierLabel,
  quantityOK,
} from "../PresaleProjectLibrary/shared";
import { lifecycle } from "../../services/presaleLifecycle";
import {
  Confirm,
  Files,
  Reopen,
  useFlowQuery,
  LinkOpportunity,
} from "./common";

export function Confirmed({ flow }) {
  const { confirmed, confirmation, analysis } = flow.data;
  if (!confirmed) return null;
  return (
    <details className="sl-fold">
      <summary>已确认技术条件与依据</summary>
      {analysis?.fields
        .filter((f) => confirmed[f.key])
        .map((f) => (
          <div key={f.key} className="sl-pair">
            <small>{f.label}</small>
            <span>{confirmed[f.key]}</span>
          </div>
        ))}
      <p>{confirmation?.note}</p>
      <Files flow={flow} />
    </details>
  );
}

export function Recommendations({ flow, run }) {
  const rights = flow.permissions;
  const canPlan = rights.owner && rights.plan && rights.price && rights.cost;
  const request = useFlowQuery(
    "matches",
    rights.matches ? flow.ticket.id : null,
  );
  const [pid, choose] = useState(null);
  const [ids, select] = useState([]);
  const [factor, setFactor] = useState("1");
  const rows = request.data || [];
  function toggle(p, m) {
    if (pid !== p.id) {
      choose(p.id);
      select([m.id]);
    } else if (ids.includes(m.id)) {
      const remaining = ids.filter((id) => id !== m.id);
      select(remaining);
      if (!remaining.length) choose(null);
    } else select([...ids, m.id]);
  }
  return (
    <>
      <h2>{rights.matches ? "相似项目与模块选用" : "技术需求已确认"}</h2>
      {!canPlan && (
        <p className="sl-note">
          本账号可以查看已确认需求。方案生成需要工单负责人具备项目、验收、知识、成本和报价权限。
        </p>
      )}
      <LinkOpportunity flow={flow} run={run} />
      <Confirmed flow={flow} />
      {rights.matches && (
        <p>
          按设备类型、产品和技术词匹配，分值仅用于本次排序。只推荐同类、终验通过且无未闭环阻塞的已发布
          BOM。可在同一项目中多选。
        </p>
      )}
      <Feedback request={request} />
      {rows.length > 0 && (
        <div className="sl-note">
          <b>
            {rows.length} 个相似项目 ·{" "}
            {rows.flatMap((p) => p.modules).filter((m) => m.recommended).length}{" "}
            个可复用模块
          </b>
          {canPlan &&
            !rows.some((p) => p.modules.some((m) => m.recommended)) && (
              <p>
                当前只有项目参考资料。可在下方生成待选型方案，保留未确认的用量和价格。
              </p>
            )}
        </div>
      )}
      {rows.map((p) => (
        <div className="sl-match" key={p.id}>
          <div className="pl-row pl-between">
            <b>{p.name}</b>
            <span className="sl-status">匹配 {p.score} 分</span>
          </div>
          <small>
            {p.code} · {p.stage} ·{" "}
            {p.accepted ? "终验通过" : "未取得最新终验通过记录"}
            {p.blocked ? " · 存在阻塞" : ""}
            {!p.matching_type ? " · 设备类型不同" : ""}
          </small>
          <p>
            {p.matched.length
              ? "相同特征 " + p.matched.join(" / ")
              : "按设备类型匹配"}
          </p>
          {p.modules.map((m) => (
            <label key={m.id} className="sl-option">
              <input
                type="checkbox"
                checked={pid === p.id && ids.includes(m.id)}
                disabled={
                  !m.recommended ||
                  !canPlan ||
                  (!ids.includes(m.id) && ids.length >= 30 && pid === p.id)
                }
                onChange={() => toggle(p, m)}
              />
              <span>
                <b>{m.name}</b> · {m.count} 行{" "}
                <small>
                  {m.number} / {m.version} ·{" "}
                  {m.recommended ? "可复用" : "仅供参考"} · {m.shared_count}{" "}
                  行见于多个已验收项目
                </small>
                <small>{m.examples.join("、")}</small>
              </span>
            </label>
          ))}
          {!p.modules.length && <small>没有可引用的已发布模块</small>}
          <a href={"/projects/" + p.id} target="_blank" rel="noreferrer">
            查看原项目 ↗
          </a>
        </div>
      ))}
      {rights.matches && !request.loading && !rows.length && !request.error && (
        <p className="pl-warn">
          {canPlan
            ? "未找到可见相似项目，可先生成待选型的概念方案。"
            : "未找到可见相似项目。"}
        </p>
      )}
      {canPlan && (
        <>
          <div className="sl-actions">
            <label>
              工时调整系数
              <input
                type="number"
                step="0.01"
                min="0.1"
                max="10"
                value={factor}
                onChange={(e) => setFactor(e.target.value)}
              />
            </label>
            <button
              className="pl-primary"
              disabled={
                !(Number(factor) >= 0.1 && Number(factor) <= 10) ||
                request.loading ||
                !!request.error
              }
              onClick={() =>
                run("plan", {
                  project_id: pid,
                  module_ids: ids,
                  effort_factor: factor,
                })
              }
            >
              {ids.length
                ? "复用 " + ids.length + " 个模块并生成方案"
                : "不复用，生成待选型方案"}
            </button>
          </div>
        </>
      )}
      {rights.owner && rights.intake && (
        <Reopen run={run} text="返回需求确认" />
      )}
      {flow.id && (rights.matches || (rights.owner && rights.plan)) && (
        <ModuleConfiguratorPanel
          flowId={flow.id}
          canEdit={canPlan}
        />
      )}
    </>
  );
}

function makePlanRows(plan, prior) {
  const initial = [...plan.materials, ...plan.labor];
  const defaults = initial.map((item, i) => ({
    ...item,
    origin: i,
    kind: i < plan.materials.length ? "material" : "labor",
  }));
  const rows = prior?.rows || defaults;
  return rows.map((item, i) => {
    const base = initial[item.origin];
    const saved = prior?.pricing.items[i];
    const ref =
      item.source === "estimate"
        ? null
        : base?.[item.source]?.id === item.source_id
          ? base[item.source]
          : {
              id: item.source_id,
              price: item.unit_cost,
              reference: saved?.evidence.reference,
              date: saved?.evidence.date,
            };
    return {
      ...makeRow(null),
      name: item.name,
      unit: item.unit,
      quantity: String(Number(item.quantity)),
      price: item.source === "estimate" ? item.unit_cost || "" : "",
      source: item.source || "estimate",
      reason: item.reason || "",
      lossPercent: Number(item.loss_rate)
        ? (Number(item.loss_rate) * 100).toFixed(2)
        : "",
      lossReason:
        item.loss_reason || (Number(item.loss_rate) ? item.reason : ""),
      specification: item.specification || "",
      group: base?.group,
      selectionNote: base?.selection_note,
      category: item.category,
      kind: item.kind,
      origin: item.origin,
      ref,
      bom: item.bom_item_id ? base : null,
      price_status: base?.price_status || item.price_status,
      station_group: item.station_group || base?.group || "",
      rfqId: item.source === "rfq" ? item.source_id : undefined,
    };
  });
}

function InquiryPanel({ flow, rows, setRows, reset }) {
  const rights = flow.permissions || {};
  const ticketId = flow.ticket?.id;
  const [pending, setPending] = useState([]);
  const [rfqs, setRfqs] = useState([]);
  const [selected, setSelected] = useState({});
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  function reload() {
    if (!ticketId || !rights.rfq_read) return;
    Promise.all([
      lifecycle.pendingInquiry(ticketId),
      lifecycle.listRfqs(ticketId),
    ])
      .then(([p, r]) => {
        setPending(p?.items || []);
        setRfqs(r?.items || []);
      })
      .catch((err) => {
        setMessage(
          err?.response?.data?.detail ||
            err?.response?.data?.message ||
            "加载询价信息失败",
        );
      });
  }

  useEffect(() => {
    reload();
  }, [ticketId, rights.rfq_read, flow.revision]);

  if (!rights.rfq_read && !rights.rfq_request) return null;

  async function createSelected() {
    const lines = pending.filter((line) => selected[line.cost_line_key]);
    if (!lines.length) {
      setMessage("请先勾选待询价物料");
      return;
    }
    setBusy(true);
    setMessage("");
    try {
      const res = await lifecycle.createRfqs(ticketId, {
        lines,
        solution_id: flow.data?.solution?.id,
        remark: "售前核价待询价",
      });
      setRfqs(res?.items || []);
      setMessage(`已发起/关联 ${res?.items?.length || 0} 张询比价单`);
      reload();
    } catch (err) {
      setMessage(
        err?.response?.data?.detail ||
          err?.response?.data?.message ||
          err?.message ||
          "发起询价失败",
      );
    } finally {
      setBusy(false);
    }
  }

  async function applyRfq(rfq) {
    setBusy(true);
    setMessage("");
    try {
      const res = await lifecycle.applyRfq(ticketId, rfq.id);
      const line = res?.cost_line;
      if (!line) throw new Error("回填结果为空");
      reset();
      setRows(
        rows.map((r) => {
          if (r.kind !== "material") return r;
          const keyMatch =
            rfq.cost_line_key &&
            (r.cost_line_key === rfq.cost_line_key ||
              pending.some(
                (p) =>
                  p.cost_line_key === rfq.cost_line_key &&
                  p.name === r.name &&
                  (p.specification || "") === (r.specification || ""),
              ));
          const nameMatch = r.name === line.name;
          if (!keyMatch && !nameMatch) return r;
          return {
            ...r,
            source: "rfq",
            ref: {
              id: line.source_id,
              price: line.unit_cost,
              reference: res?.evidence?.reference,
              date: res?.evidence?.quoted_at,
            },
            price: "",
            reason: "",
            rfqId: line.source_id,
            price_status: undefined,
            unit_cost: line.unit_cost,
            cost_line_key: rfq.cost_line_key || r.cost_line_key,
          };
        }),
      );
      setMessage(`已回填 ${line.name} · ¥${line.unit_cost}`);
      reload();
    } catch (err) {
      setMessage(
        err?.response?.data?.detail ||
          err?.response?.data?.message ||
          err?.message ||
          "回填失败",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="pl-section">
      <div className="pl-row pl-between">
        <h3>待询价物料 · 采购询比价</h3>
        {rights.rfq_request && (
          <button disabled={busy} onClick={createSelected}>
            发起询比价
          </button>
        )}
      </div>
      {message && (
        <p className="pl-warn" role="status">
          {message}
        </p>
      )}
      {pending.length === 0 ? (
        <small>当前方案无待询价物料（均有采购价或标准成本）。</small>
      ) : (
        <ul className="space-y-1">
          {pending.map((line) => (
            <li key={line.cost_line_key} className="pl-row">
              <label className="pl-row">
                <input
                  type="checkbox"
                  checked={!!selected[line.cost_line_key]}
                  onChange={(e) =>
                    setSelected({
                      ...selected,
                      [line.cost_line_key]: e.target.checked,
                    })
                  }
                  disabled={!rights.rfq_request}
                />
                <span>
                  {line.name}
                  {line.station_group ? ` · ${line.station_group}` : ""}
                  {line.specification ? ` · ${line.specification}` : ""}
                </span>
              </label>
              <small>待询价</small>
            </li>
          ))}
        </ul>
      )}
      {rfqs.length > 0 && (
        <div className="sl-note">
          <b>询价进度</b>
          {rfqs.map((rfq) => (
            <div key={rfq.id} className="pl-row pl-between">
              <small>
                {rfq.rfq_no} · {rfq.material_name} · {rfq.status}
                {rfq.award_unit_price != null
                  ? ` · 定标 ¥${rfq.award_unit_price}`
                  : ""}
                {rfq.awarded_supplier ? ` · ${rfq.awarded_supplier}` : ""}
                {rfq.quote_valid_until
                  ? ` · 有效至 ${rfq.quote_valid_until}`
                  : ""}
                {rfq.expired ? " · 已过期" : ""}
              </small>
              {rights.rfq_apply &&
                rfq.status === "AWARDED" &&
                !rfq.expired && (
                  <button disabled={busy} onClick={() => applyRfq(rfq)}>
                    回填核价
                  </button>
                )}
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

export function PlanCost({ flow, run, preview }) {
  const { plan, estimate, review } = flow.data;
  const [rows, setRows] = useState(() =>
    plan ? makePlanRows(plan, estimate) : [],
  );
  const [excluded, setExcluded] = useState(estimate?.excluded || {});
  const [overview, setOverview] = useState(
    estimate?.overview || plan?.overview || "",
  );
  const [tier, setTier] = useState(estimate?.request.tier || "standard");
  const [tierLabelText, setTierLabelText] = useState("");
  const [highlights, setHighlights] = useState("");
  const [configDiff, setConfigDiff] = useState("");
  const [margin, setMargin] = useState(estimate?.request.margin_pct || "");
  const [tax, setTax] = useState(estimate?.request.tax_pct || "");
  const [days, setDays] = useState(estimate?.lead_days || "");
  const [check, setCheck] = useState(false);
  const [result, setResult] = useState(null);
  const [model, setModel] = useState(() =>
    estimate?.request?.line_model
      ? {
          ...estimate.request.line_model,
          scope_checked: false,
          history_token: undefined,
        }
      : null,
  );
  function reset() {
    setCheck(false);
    setResult(null);
  }
  const [rowProblem, setRowProblem] = useState("");
  if (
    !plan ||
    !flow.permissions.price ||
    !flow.permissions.cost ||
    !flow.permissions.owner
  )
    return <p>等待销售负责人完成方案与核价。</p>;
  function patch(fields, index) {
    reset();
    setRows(rows.map((r, i) => (i === index ? { ...r, ...fields } : r)));
  }
  function canRemove(row) {
    return (
      row.kind === "service" ||
      rows.some((other) => other.kind === row.kind && other.key !== row.key)
    );
  }
  function remove(row) {
    if (!canRemove(row)) return;
    setRowProblem("");
    if (row.origin != null) {
      const reason = window.prompt(
        "请记录不采用「" + row.name + "」的依据，供工程师审核。",
      );
      if (reason == null) return;
      if (reason.trim().length < 2 || reason.trim().length > 300) {
        setRowProblem("未移除该行。请填写 2 到 300 个字符的排除依据。");
        return;
      }
      setExcluded({ ...excluded, [row.origin]: reason.trim() });
    }
    reset();
    setRows(rows.filter((r) => row.key !== r.key));
  }
  function add(kind) {
    reset();
    setRows([
      ...rows,
      {
        ...makeRow(null),
        kind,
        category: { material: "材料", labor: "人工", service: "服务" }[kind],
        unit: kind === "labor" ? "小时" : kind === "material" ? "件" : "项",
      },
    ]);
  }
  const missing = rows.filter(
    (r) =>
      !r.name.trim() ||
      !r.unit.trim() ||
      !quantityOK(r.quantity, r.kind === "material") ||
      !lossOK(r) ||
      (r.source === "estimate"
        ? !r.reason.trim() || !(Number(r.price) > 0)
        : !r.ref),
  ).length;
  const hours = rows
    .filter((r) => r.kind === "labor")
    .reduce((sum, r) => sum + Number(r.quantity || 0), 0);
  function payload(save = false) {
    return {
      ...(model
        ? {
            line_model: {
              ...model,
              history_token: save
                ? result?.pricing?.line_model?.history_token
                : undefined,
            },
          }
        : {}),
      overview,
      items: rows.map((r) => ({
        name: r.name,
        unit: r.unit,
        quantity: r.quantity,
        ...lossFields(r),
        source: r.source,
        source_id: r.ref?.id,
        bom_item_id: r.bom?.bom_item_id ?? r.bom?.id,
        unit_cost: r.source === "estimate" ? r.price : r.ref?.price,
        reason: r.reason,
        specification:
          !r.bom &&
          (r.source === "estimate" || r.source === "rfq") &&
          r.kind === "material"
            ? r.specification?.trim() || undefined
            : undefined,
        category: r.category,
        origin: r.origin,
        kind: r.kind,
        station_group: r.station_group || r.group || undefined,
      })),
      excluded,
      margin_pct: margin,
      tax_pct: tax,
      tier,
      tier_label: tierLabelText.trim() || undefined,
      highlights,
      config_diff: configDiff,
      lead_days: Number(days),
    };
  }
  const all = [...plan.materials, ...plan.labor];
  const canConfigurator =
    flow.permissions.owner &&
    flow.permissions.plan &&
    flow.permissions.price &&
    flow.permissions.cost;
  return (
    <>
      <h2>初步方案与成本核算</h2>
      {flow.id && (flow.permissions.matches || canConfigurator) && (
        <ModuleConfiguratorPanel flowId={flow.id} canEdit={canConfigurator} />
      )}
      {rowProblem && (
        <p role="alert" className="pl-warn">
          {rowProblem}
        </p>
      )}
      <Confirmed flow={flow} />
      {review?.decision === "reject" && (
        <p className="pl-warning">工程师已退回 · {review.comment}</p>
      )}
      <p>
        {plan.reference
          ? "历史依据：" + plan.reference.code + " · " + plan.reference.name
          : "概念初稿，不代表已验证选型。"}
      </p>
      <label>
        技术方案草稿
        <textarea
          rows={13}
          maxLength={16000}
          value={overview}
          onChange={(e) => {
            reset();
            setOverview(e.target.value);
          }}
        />
      </label>
      <div className="sl-note">
        <b>工时估算 · {Number(hours.toFixed(4))} 小时</b>
        <p>
          {plan.hour_basis}，系数 {plan.scale}。
        </p>
        <small>
          工时和物料用量均可修订。缺价时可选择有据单价、发起采购询比价或填写工程估算，未确认前不能生成销售报价。
        </small>
      </div>
      <InquiryPanel
        flow={flow}
        rows={rows}
        setRows={setRows}
        reset={reset}
      />
      {["material", "labor", "service"].map((kind) => (
        <section key={kind} className="pl-section">
          <div className="pl-row pl-between">
            <h3>
              {
                {
                  material: "初步 BOM",
                  labor: "预计工时",
                  service: "其他服务",
                }[kind]
              }{" "}
              · {rows.filter((r) => r.kind === kind).length}
            </h3>
            <button disabled={rows.length >= 200} onClick={() => add(kind)}>
              <Plus size={14} />
              {{ material: "加物料", labor: "加工时", service: "加服务" }[kind]}
            </button>
          </div>
          {rows.map((r, i) =>
            r.kind === kind ? (
              <Line
                key={r.key}
                row={r}
                canPurchase={flow.permissions.purchase}
                canRemove={canRemove(r)}
                edit={(fields) => patch(fields, i)}
                remove={() => remove(r)}
                index={i}
              />
            ) : null,
          )}
        </section>
      ))}
      {Object.entries(excluded).map(([n, reason]) => (
        <div className="pl-row" key={n}>
          <small>
            已排除 {all[n].name} · {reason}
          </small>
          <button
            disabled={rows.length >= 200}
            onClick={() => {
              reset();
              setRows([...rows, makePlanRows(plan, null)[n]]);
              const next = { ...excluded };
              delete next[n];
              setExcluded(next);
            }}
          >
            恢复
          </button>
        </div>
      ))}
      <LineModelEditor
        ticket={flow.ticket?.id}
        history={flow.permissions.line_history}
        value={model}
        change={(next) => {
          reset();
          setModel(next);
        }}
      />
      <div className="sl-pairs">
        <label>
          报价档位
          <select
            value={tier}
            onChange={(e) => {
              reset();
              setTier(e.target.value);
            }}
          >
            {Object.entries(tierLabel).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </label>
        <label>
          档位标签（可选）
          <input
            maxLength={50}
            placeholder={tierLabel[tier]}
            value={tierLabelText}
            onChange={(e) => {
              reset();
              setTierLabelText(e.target.value);
            }}
          />
        </label>
        <label>
          交期（天）
          <input
            type="number"
            value={days}
            min={1}
            max={3650}
            onChange={(e) => {
              reset();
              setDays(e.target.value);
            }}
          />
        </label>
        <label>
          目标毛利率 %
          <input
            value={margin}
            type="number"
            step="0.01"
            min={0}
            max="99.99"
            onChange={(e) => {
              reset();
              setMargin(e.target.value);
            }}
          />
        </label>
        <label>
          税率 %
          <input
            value={tax}
            type="number"
            step="0.01"
            min={0}
            max={100}
            onChange={(e) => {
              reset();
              setTax(e.target.value);
            }}
          />
        </label>
      </div>
      <label>
        核心亮点（客户版对比可见）
        <textarea
          rows={2}
          maxLength={2000}
          value={highlights}
          onChange={(e) => {
            reset();
            setHighlights(e.target.value);
          }}
        />
      </label>
      <label>
        相对主档配置差异
        <textarea
          rows={2}
          maxLength={2000}
          value={configDiff}
          onChange={(e) => {
            reset();
            setConfigDiff(e.target.value);
          }}
        />
      </label>
      {missing > 0 && (
        <p className="pl-warn">
          仍有 {missing} 项数量、价格或估算说明不完整。数量须大于 0 且最多 4
          位小数。
        </p>
      )}
      <button
        disabled={
          (model && !model.scope_checked) ||
          !!missing ||
          !margin ||
          !tax ||
          !days ||
          !rows.some((r) => r.kind === "material") ||
          !(hours > 0) ||
          overview.trim().length < 8
        }
        onClick={() => preview(payload(), setResult)}
      >
        按原单试算
      </button>
      {result && (
        <>
          <Estimate result={result} />
          <Confirm
            checked={check}
            onChange={setCheck}
            label="我已核对方案、用量、工时、税率和单价来源"
          />
          <button
            className="pl-primary"
            disabled={!check}
            onClick={() => run("cost", payload(true))}
          >
            保存方案与核价
          </button>
        </>
      )}
      <Reopen
        run={run}
        text="重新选择模块"
        note="返回项目匹配，原草稿保留在流程记录中。"
      />
    </>
  );
}

export function Estimate({ result }) {
  if (!result) return null;
  const policy = result.margin_policy;
  return (
    <>
      <Summary result={result.pricing} />
      <div className={policy.level === "normal" ? "sl-note" : "pl-warning"}>
        系统最低毛利率 {policy.minimum}% · 预警线 {policy.warning}% ·
        {
          {
            below: " 低于下限，需重新核价",
            warning: " 进入预警区，请重点复核",
            normal: " 达到预警线，仍需审批",
          }[policy.level]
        }
      </div>
    </>
  );
}

export function TechnicalReview({ flow, run }) {
  const [comment, setComment] = useState("");
  const [verified, check] = useState(false);
  const { technical, review, solution } = flow.data;
  const estimate = flow.data.estimate || technical;
  const plan = flow.data.plan || technical;
  const [dispositions, set] = useState(() => plan?.risks.map(() => "") || []);
  const editable =
    flow.status === "REVIEW" &&
    flow.permissions.review &&
    !flow.permissions.owner;
  if (!estimate || !plan) return <p>等待工程审核。当前账号未开放成本信息。</p>;
  const canPrice =
    flow.permissions.owner && flow.permissions.price && flow.permissions.cost;
  const canSubmit =
    flow.status === "COSTED" && canPrice && flow.permissions.submit_quote;
  return (
    <>
      <h2>
        {canSubmit
          ? "提交前核对"
          : flow.status === "REVIEW"
            ? "工程师独立评审"
            : "审定方案"}
      </h2>
      {solution && (
        <small>
          {solution.number} · {solution.version}
        </small>
      )}
      <Confirmed flow={flow} />
      <p>{estimate.overview}</p>
      {(estimate.line_scope || estimate.request?.line_model?.scope_note) && (
        <p className="sl-note">
          报价范围及排除依据
          {estimate.line_scope || estimate.request.line_model.scope_note}
        </p>
      )}
      <b>
        预计 {estimate.estimated_hours} 小时 · 交期 {estimate.lead_days} 天
      </b>
      <p>{plan.hour_basis}</p>
      {technical ? (
        <div>
          <h3>物料、工时与服务</h3>
          <small>
            当前为技术评审，价格和采购依据仅向有成本权限的人员展示。
          </small>
          {technical.parts.map((part, index) => (
            <div key={index} className="pl-record pl-row pl-between">
              <b>
                {part.name} {part.description}
              </b>
              <span>
                {Number(part.quantity)} {part.unit}
              </span>
            </div>
          ))}
          {technical.omitted.map((part, index) => (
            <p className="pl-warn" key={index}>
              未采用 {part.name} · {part.reason}
            </p>
          ))}
        </div>
      ) : (
        <Estimate result={estimate} />
      )}
      {Object.entries(estimate.excluded || {}).map(([n, text]) => (
        <p key={n} className="pl-warn">
          未采用 {[...plan.materials, ...plan.labor][n].name} · {text}
        </p>
      ))}
      <h3>逐项风险评估</h3>
      {plan.risks.map((risk, i) => (
        <div key={i} className="sl-risk">
          <p>
            {i + 1}. {risk}
          </p>
          {editable ? (
            <label>
              风险处置 {i + 1}
              <input
                value={dispositions[i]}
                maxLength={500}
                placeholder="说明验证方式、责任人或残余风险"
                onChange={(e) =>
                  set(
                    dispositions.map((v, n) => (n === i ? e.target.value : v)),
                  )
                }
              />
            </label>
          ) : (
            review?.dispositions?.[i] && <b>{review.dispositions[i]}</b>
          )}
        </div>
      ))}
      {flow.status === "COSTED" && canPrice && (
        <LinkOpportunity flow={flow} run={run} />
      )}
      {canSubmit && (
        <button
          className="pl-primary"
          disabled={
            !flow.ticket.opportunity_id ||
            estimate.margin_policy.level === "below"
          }
          onClick={() => run("review-submit")}
        >
          提交工程评审
        </button>
      )}
      {editable && (
        <>
          <label>
            评审意见
            <textarea
              value={comment}
              maxLength={1600}
              onChange={(e) => setComment(e.target.value)}
              rows={3}
            />
          </label>
          <Confirm
            checked={verified}
            onChange={check}
            label="已核对技术参数、选型、工时、验收条件与风险处置"
          />
          <div className="sl-actions">
            <button
              disabled={comment.trim().length < 2}
              onClick={() =>
                run("engineering", { decision: "reject", comment })
              }
            >
              退回修改
            </button>
            <button
              className="pl-primary"
              disabled={
                !verified ||
                comment.trim().length < 2 ||
                dispositions.some((v) => v.trim().length < 2)
              }
              onClick={() =>
                run("engineering", {
                  decision: "approve",
                  comment,
                  dispositions,
                  verified,
                })
              }
            >
              通过工程评审
            </button>
          </div>
        </>
      )}
      {flow.status === "REVIEW" && !editable && (
        <p className="pl-warn">等待其他有权限的工程师审核。编制人不能自审。</p>
      )}
      {flow.status === "ENGINEERED" && (
        <>
          <div className="sl-note">
            审核人 {review.name} · {review.comment}
          </div>
          {canPrice && flow.permissions.submit_quote && (
            <button className="pl-primary" onClick={() => run("quote")}>
              生成销售报价草稿
            </button>
          )}
        </>
      )}
      {canPrice && flow.status !== "REVIEW" && (
        <Reopen run={run} text="返回核价" note="调整后须重新提交工程评审。" />
      )}
    </>
  );
}
