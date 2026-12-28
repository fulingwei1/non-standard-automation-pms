import { useEffect, useState } from "react";
import { api } from "../../services/api/client";
import { money } from "../PresaleProjectLibrary/shared";

const titles = {
  BATCH: "工单完工与在制",
  SHARED: "登记共享费用",
  POOL_POST: "按受益项目分配",
  VARIANCE: "成本差异报告",
  RULE: "预算预警",
  MEASURE: "控制措施",
  EFFECT: "效果核对",
};
const routes = {
  BATCH: "batch-costs",
  SHARED: "shared-costs",
  VARIANCE: "variance-reports",
  RULE: "cost-alert-rules",
  MEASURE: "cost-control-measures",
  EFFECT: "measure-effectiveness",
};
function Input({
  label,
  field,
  type = "text",
  hint,
  optional = false,
  maxLength = 90,
}) {
  return (
    <label>
      {label}
      <input
        type={type}
        name={field}
        required={!optional}
        min={type === "number" ? 0 : undefined}
        maxLength={maxLength}
        step={type === "number" ? 0.01 : undefined}
        placeholder={hint}
      />
    </label>
  );
}
function explain(e) {
  return e.response?.data?.message || "单据处理未完成，请重新核对。";
}
function Doc({ kind, value }) {
  switch (kind) {
    case "BATCH":
      return (
        <div>
          <b>
            工单 {value.order_no} · 累计投入 {money(value.total)}
          </b>
          <p>
            完工 {value.finished_qty} 件，{money(value.finished)}。在制{" "}
            {value.in_progress_qty} 件，{money(value.in_progress)}。材料{" "}
            {money(value.material)}，转换成本 {money(value.conversion)}
            ，其中已结人工 {money(value.labor)}。
          </p>
          <small>{value.evidence}</small>
        </div>
      );
    case "SHARED":
      return (
        <p>
          {value.cost_date} · {value.source_no} · {value.cost_type} 
          {money(value.amount)} · {value.description} ·{" "}
          {value.allocation_method}
        </p>
      );
    case "POOL_POST":
      return (
        <p>
          费用池 #{value.source} · {value.evidence} ·{" "}
          {value.targets
            .map(
              (v) =>
                "项目 #" +
                v.project_id +
                (v.machine_id ? " 机台 #" + v.machine_id : "") +
                " " +
                money(v.amount),
            )
            .join("、")}
        </p>
      );
    case "VARIANCE":
      return (
        <p>
          {value.report_period.start_date} 至 {value.report_period.end_date}{" "}
          发生 {money(value.period_total)}，截至期末累计{" "}
          {money(value.actual_to_end)}。相对总预算偏差 {money(value.variance)}
          ，未明确日期 {value.undated} 笔。
        </p>
      );
    case "RULE":
      return (
        <p>
          {value.rule_name} · {value.enabled ? "已启用" : "已停用"} 
          {value.alert_conditions
            .map((c) => c.cost_category + " " + c.threshold_percentage + "%")
            .join("、")}
        </p>
      );
    case "MEASURE":
      return (
        <p>
          {value.measure_name} · {value.implement_date} · 预计节约{" "}
          {money(value.expected_savings)} · {value.measure_description}
        </p>
      );
    case "EFFECT":
      return (
        <p>
          措施 #{value.measure_id} 节约 {money(value.actual_savings)} · 达成率{" "}
          {(Number(value.effectiveness_rate) * 100).toFixed(2)}% ·{" "}
          {value.evaluation_comments}
        </p>
      );
  }
}
function Build({ kind, projects }) {
  const [slots, set] = useState(2);
  if (kind === "BATCH")
    return (
      <>
        <p className="lc-wide">
          读取本项目工单的合格完工数量和物料消耗，按约当产量分配。转换成本可选未被分配过的专属制造、外协明细，关联工时按已关账金额自动读取。测算不会再次入账或结转销售成本。
        </p>
        <Input label="生产工单 ID" field="work_order_id" type="number" />
        <Input label="累计实际投产数量" field="started_qty" type="number" />
        <Input label="在制材料投料进度 %" field="material_pct" type="number" />
        <Input label="在制加工进度 %" field="completion_pct" type="number" />
        <Input
          label="专属转换成本 ID（选填）"
          field="conversion_ids"
          hint="多笔以逗号分隔"
          optional
        />
        <Input label="产量与进度核对依据" field="evidence" maxLength={200} />
      </>
    );
  if (kind === "SHARED")
    return (
      <>
        <p className="lc-wide">
          仅登记尚未计入任何项目的共享费用。需分配后才会计入项目实际成本。
        </p>
        <Input label="原单号及行号" field="source_no" />
        <Input label="发生日期" field="cost_date" type="date" />
        <Input label="费用分类" field="cost_category" maxLength={50} />
        <Input label="费用项目" field="cost_type" maxLength={50} />
        <Input label="金额（元）" field="amount" type="number" />
        <Input label="分摊方式" field="allocation_method" maxLength={80} />
        <Input label="费用依据" field="description" maxLength={400} />
      </>
    );
  if (kind === "POOL_POST")
    return (
      <>
        <p className="lc-wide">
          按核定权重分配全部金额，尾差按剩余分数顺序分配。分配前请检查受益对象包含相应在制项目。每张单只允许分配一次。
        </p>
        <Input label="共享费用记录 ID" field="pool" type="number" />
        <Input label="分配依据" field="evidence" maxLength={200} />
        {Array.from({ length: slots }, (_, i) => (
          <div key={i} className="lc-tools lc-wide">
            <label>
              对象 {i + 1}
              <select name={"target" + i} required defaultValue="">
                <option value="">选择项目</option>
                {projects.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </label>
            <Input
              label="机台 ID（选填）"
              type="number"
              optional
              field={"machine" + i}
            />
            <Input label="受益量" type="number" field={"weight" + i} />
          </div>
        ))}
        <div className="lc-tools lc-wide">
          <button type="button" onClick={() => set(slots + 1)}>
            增加对象
          </button>
          {slots > 1 && (
            <button type="button" onClick={() => set(slots - 1)}>
              移除末行
            </button>
          )}
        </div>
      </>
    );
  if (kind === "VARIANCE")
    return (
      <>
        <Input label="实际发生起日" field="start_date" type="date" />
        <Input label="截至日期" field="end_date" type="date" />
        <Input label="累计超预算阈值 %" field="threshold" type="number" />
      </>
    );
  if (kind === "RULE")
    return (
      <>
        <p className="lc-wide">
          同一项目同名规则以最新一次保存为准。仅在此处检查，不自动发送通知。缺少分类预算时显示待核。
        </p>
        <Input label="规则名称" field="rule_name" />
        <Input
          label="成本类别"
          field="category"
          hint="总成本 或 人工成本"
          maxLength={50}
        />
        <Input label="执行率阈值 %" field="threshold" type="number" />
        <label>
          状态
          <select name="enabled">
            <option value="yes">启用</option>
            <option value="no">停用</option>
          </select>
        </label>
      </>
    );
  if (kind === "MEASURE")
    return (
      <>
        <Input label="措施类型" field="measure_type" maxLength={50} />
        <Input label="措施名称" field="measure_name" />
        <Input label="执行内容" field="measure_description" maxLength={500} />
        <Input label="责任员工 ID" field="responsible_person" type="number" />
        <Input label="开始日期" field="implement_date" type="date" />
        <Input label="预计节约金额" field="expected_savings" type="number" />
      </>
    );
  return (
    <>
      <Input label="措施记录 ID" field="measure_id" type="number" />
      <Input label="评估员工 ID" field="evaluated_by" type="number" />
      <Input label="评估日期" field="evaluation_date" type="date" />
      <Input label="实际节约金额" field="actual_savings" type="number" />
      <Input label="评估说明" field="evaluation_comments" maxLength={500} />
    </>
  );
}

function Form({ kind, projects, pid, done }) {
  const [status, tell] = useState(""),
    [warning, show] = useState(""),
    [busy, setBusy] = useState(false);
  const [records, set] = useState([]),
    [revision, reload] = useState(0),
    [alerts, check] = useState([]),
    [page, turn] = useState(1),
    [pages, count] = useState(1);
  const requiresProject = !["SHARED", "POOL_POST"].includes(kind);
  const available = !requiresProject || pid;
  useEffect(() => {
    if (!available) return;
    let active = true;
    const fetch = async () => {
      try {
        const r = await api.get("/finance/cost-documents", {
          params: {
            kind,
            project_id: requiresProject ? pid : undefined,
            page,
            page_size: 10,
          },
        });
        if (active) {
          set(r.data.items);
          count(r.data.pages);
        }
        if (kind === "RULE") {
          const res = await api.get(
            "/finance/cost-alert-rules/" + pid + "/check",
          );
          if (active) check(res.data);
        }
      } catch (e) {
        if (active) show(explain(e));
      }
    };
    fetch();
    return () => {
      active = false;
    };
  }, [pid, kind, page, revision, available, requiresProject]);
  async function submit(event) {
    event.preventDefault();
    if (busy) return;
    const form = event.currentTarget;
    setBusy(true);
    show("");
    tell("");
    try {
      const values = Object.fromEntries(new FormData(form));
      const project_id = Number(pid);
      let path = routes[kind],
        body = { ...values, ...(requiresProject ? { project_id } : {}) };
      if (kind === "POOL_POST") {
        path = "shared-costs/" + Number(values.pool) + "/allocate";
        const targets = [];
        for (let i = 0; values["target" + i]; i++)
          targets.push({
            project_id: Number(values["target" + i]),
            machine_id: Number(values["machine" + i]) || null,
            weight: values["weight" + i],
          });
        body = { targets, evidence: values.evidence };
      }
      if (kind === "BATCH")
        body.conversion_ids = values.conversion_ids.trim()
          ? values.conversion_ids
              .trim()
              .split(/[,，\s]+/)
              .map(Number)
          : [];
      if (kind === "RULE")
        body = {
          project_id,
          rule_name: values.rule_name,
          alert_conditions: [
            {
              cost_category: values.category,
              threshold_percentage: values.threshold,
              alert_level: "warning",
            },
          ],
          enabled: values.enabled === "yes",
        };
      if (kind === "VARIANCE")
        body = {
          project_id,
          report_period: {
            start_date: values.start_date,
            end_date: values.end_date,
          },
          variance_threshold: (Number(values.threshold) / 100).toFixed(4),
        };
      const r = await api.post("/finance/" + path, body);
      tell((r.data.replayed ? "沿用原记录" : "已保存") + " #" + r.data.id);
      turn(1);
      reload((v) => v + 1);
      if (kind === "POOL_POST") done();
    } catch (e) {
      show(explain(e));
    } finally {
      setBusy(false);
    }
  }
  if (!available) return <p>请先在上方项目范围里选择一个项目。</p>;
  return (
    <>
      <form className="lc-controls" onSubmit={submit}>
        <Build kind={kind} projects={projects} />
        <div className="lc-wide lc-tools">
          <button type="submit" className="lc-btn lc-primary" disabled={busy}>
            {kind === "POOL_POST"
              ? "分配并记入实际成本"
              : kind === "BATCH"
                ? "计算并留存"
                : "保存记录"}
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => {
              show("");
              reload((v) => v + 1);
            }}
          >
            刷新记录
          </button>
        </div>
      </form>
      {warning && <p role="alert">{warning}</p>}
      {status && <p role="status">{status}</p>}
      {alerts.map((v, i) => (
        <p key={i} role={v.triggered ? "alert" : undefined}>
          {v.rule} · {v.category} 
          {v.triggered == null
            ? "预算待核"
            : v.percentage +
              "% / " +
              v.threshold +
              "% " +
              (v.triggered ? "超过预警值" : "未触发")}
        </p>
      ))}
      {records.map((r) => (
        <div className="lc-event" key={r.id}>
          <small>
            记录 #{r.id} · {r.created_at.slice(0, 10)}
          </small>
          <Doc kind={kind} value={r.data} />
        </div>
      ))}
      {pages > 1 && (
        <div className="lc-tools">
          <button
            type="button"
            disabled={page === 1}
            onClick={() => turn(page - 1)}
          >
            上页
          </button>
          <span>
            {page} / {pages}
          </span>
          <button
            type="button"
            disabled={page >= pages}
            onClick={() => turn(page + 1)}
          >
            下页
          </button>
        </div>
      )}
    </>
  );
}
export default function CostTools({ projects, pid, done }) {
  const [open, show] = useState(false),
    [kind, choose] = useState("BATCH");
  return (
    <details className="lc-panel" onToggle={(e) => show(e.currentTarget.open)}>
      <summary>完工与在制、共享费用和预算跟踪</summary>
      {open && (
        <>
          <div className="lc-tools">
            {Object.entries(titles).map(([k, v]) => (
              <button
                type="button"
                aria-pressed={kind === k}
                key={k}
                disabled={kind === k}
                onClick={() => choose(k)}
              >
                {v}
              </button>
            ))}
          </div>
          <Form
            key={kind + "-" + pid}
            kind={kind}
            projects={projects}
            pid={pid}
            done={done}
          />
        </>
      )}
    </details>
  );
}
