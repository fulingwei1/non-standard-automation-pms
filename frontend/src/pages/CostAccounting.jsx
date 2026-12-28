import CostTools from "./CostAccounting/CostTools";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Calculator, Download, Plus, Search } from "lucide-react";
import { PageHeader } from "../components/layout";
import {
  Button,
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
  DialogDescription,
} from "../components/ui";
import { costApi } from "../services/api/projects.js";
import { useCostAccounting } from "./CostAccounting/hooks";
import "./PayrollCost/payroll.css";

const labels = {
  MATERIAL: "材料成本",
  LABOR: "人工成本",
  OUTSOURCING: "外协费用",
  EXPENSE: "其他费用",
  TRAVEL: "差旅",
  ENTERTAINMENT: "招待费",
  CHANGE: "变更",
  OTHER: "其他",
};
const money = (v) =>
  v == null || !Number.isFinite(Number(v))
    ? "待核"
    : "¥" +
      Number(v).toLocaleString("zh-CN", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      });
const defaults = {
  page: 1,
  project_id: "",
  range: "month",
  basis: "actual",
  keyword: "",
  cost_type: "",
};
function AddCost({ project, projects, done, close }) {
  const [pid, choose] = useState(project || ""),
    [kind, type] = useState(""),
    [amount, set] = useState(""),
    [day, date] = useState(""),
    [note, desc] = useState("");
  const [busy, wait] = useState(false),
    [msg, err] = useState("");
  async function save() {
    if (busy) return;
    if (
      !pid ||
      !kind ||
      !day ||
      !/^\d+(\.\d{1,2})?$/.test(amount) ||
      Number(amount) <= 0 ||
      !note.trim()
    )
      return err("请完整核对项目、类型、日期、金额和说明。");
    wait(true);
    err("");
    try {
      await costApi.create(Number(pid), {
        project_id: Number(pid),
        cost_type: kind,
        cost_category: "OTHER",
        amount: Number(amount),
        tax_amount: 0,
        description: note.trim(),
        cost_date: day,
      });
      await done(pid);
    } catch (e) {
      err(e.response?.data?.message || "未保存，请先核对项目状态和日期。");
    } finally {
      wait(false);
    }
  }
  return (
    <Dialog
      open
      onOpenChange={(v) => {
        if (!v && !busy) close();
      }}
    >
      <DialogContent className="lc-dialog">
        <DialogHeader>
          <DialogTitle>录入成本</DialogTitle>
          <DialogDescription>
            仅用于原单尚未归集的实际费用。人工从已批工时及工资核算。
          </DialogDescription>
        </DialogHeader>
        <label>
          项目
          <select value={pid} onChange={(e) => choose(e.target.value)}>
            <option value="">请选择</option>
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          成本类型
          <select value={kind} onChange={(e) => type(e.target.value)}>
            <option value="">请选择</option>
            {["MATERIAL", "OUTSOURCING", "EXPENSE", "TRAVEL", "OTHER"].map(
              (k) => (
                <option key={k} value={k}>
                  {labels[k]}
                </option>
              ),
            )}
          </select>
        </label>
        <label>
          发生日期
          <input
            type="date"
            value={day}
            onChange={(e) => date(e.target.value)}
          />
        </label>
        <label>
          金额（元）
          <input
            placeholder="请输入金额"
            inputMode="decimal"
            value={amount}
            onChange={(e) => set(e.target.value)}
          />
        </label>
        <label>
          成本说明
          <textarea
            placeholder="请输入成本描述..."
            value={note}
            onChange={(e) => desc(e.target.value)}
            maxLength={800}
          />
        </label>
        {msg && <p role="alert">{msg}</p>}
        <DialogFooter>
          <Button disabled={busy} variant="outline" onClick={close}>
            取消
          </Button>
          <Button disabled={busy} onClick={save}>
            保存
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
function Split({ cost, projects, close, done }) {
  const [mode, choose] = useState("amount"),
    [rows, change] = useState([
      { id: String(cost.project_id), val: "" },
      { id: "", val: "" },
    ]);
  const [err, warn] = useState(""),
    [busy, set] = useState(false);
  const edit = (i, key, val) =>
    change(rows.map((v, j) => (j === i ? { ...v, [key]: val } : v)));
  const valid =
    rows.every(
      (r) => r.id && /^\d+(?:\.\d{1,2})?$/.test(r.val) && Number(r.val) > 0,
    ) &&
    new Set(rows.map((r) => r.id + "-" + (r.machine || ""))).size ===
      rows.length;
  const total = rows.reduce((s, r) => s + Math.round(100 * Number(r.val)), 0);
  async function split() {
    set(true);
    try {
      await costApi.split(cost.project_id, cost.id, {
        cost_id: cost.id,
        allocation_targets: rows.map((r) => ({
          project_id: Number(r.id),
          machine_id: Number(r.machine) || null,
          [mode]: r.val,
        })),
      });
      await done();
    } catch (e) {
      warn(
        e.response?.data?.message || "未完成分摊，请核对原始明细和项目权限。",
      );
    } finally {
      set(false);
    }
  }
  return (
    <Dialog
      open
      onOpenChange={(v) => {
        if (!v && !busy) close();
      }}
    >
      <DialogContent className="lc-dialog">
        <DialogHeader>
          <DialogTitle>按项目分摊费用</DialogTitle>
          <DialogDescription>
            原单 #{cost.id} · {money(cost.amount)}
            。原项目同步转出等额成本，分配前请核对各项目的受益依据。
          </DialogDescription>
        </DialogHeader>
        <label>
          分摊方式
          <select value={mode} onChange={(e) => choose(e.target.value)}>
            <option value="amount">按核定金额（元）</option>
            <option value="weight">按核定工时或机时权重</option>
          </select>
        </label>
        {rows.map((r, i) => (
          <div key={i} className="lc-line">
            <label>
              受益项目 {i + 1}
              <select
                value={r.id}
                onChange={(e) => edit(i, "id", e.target.value)}
              >
                <option value="">请选择</option>
                {projects.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              机台 ID（选填）
              <input
                type="number"
                min="1"
                step="1"
                value={r.machine || ""}
                onChange={(e) => edit(i, "machine", e.target.value)}
              />
            </label>
            <label>
              {mode === "amount" ? "金额" : "权重"} {i + 1}
              <input
                type="number"
                step="0.01"
                min="0.01"
                value={r.val}
                onChange={(e) => edit(i, "val", e.target.value)}
              />
            </label>
            {rows.length > 2 && (
              <button onClick={() => change(rows.filter((_, j) => j !== i))}>
                移除
              </button>
            )}
          </div>
        ))}
        <button onClick={() => change([...rows, { id: "", val: "" }])}>
          增加项目
        </button>
        <p>合计 {Number.isFinite(total) ? total / 100 : "待核"}</p>
        {err && <p role="alert">{err}</p>}
        <DialogFooter>
          <Button disabled={busy} variant="outline" onClick={close}>
            取消
          </Button>
          <Button
            disabled={
              busy ||
              !valid ||
              (mode === "amount" &&
                total !== Math.round(Number(cost.amount) * 100))
            }
            onClick={split}
          >
            确认分摊
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
export default function CostAccounting() {
  const {
    filters = defaults,
    setFilters,
    result,
    loading,
    problem,
    loadCosts,
    costs = [],
  } = useCostAccounting();
  const [params] = useSearchParams(),
    urlProject = params.get("project_id") || "",
    urlKind = params.get("cost_type") || "";
  const [q, setQ] = useState(""),
    [lookup, find] = useState(""),
    [projects, choices] = useState([]),
    [add, open] = useState(false),
    [split, select] = useState(null);
  const [msg, issue] = useState(""),
    [info, inform] = useState("");
  const set = (k, v) =>
    setFilters((old) => ({
      ...old,
      [k]: v,
      ...(k === "page" ? {} : { page: 1 }),
    }));
  useEffect(() => {
    setFilters((old) => ({
      ...old,
      project_id: urlProject,
      cost_type: urlKind,
      page: 1,
    }));
  }, [setFilters, urlProject, urlKind]);
  useEffect(() => {
    let active = true;
    if (!costApi.ledgerProjects) return;
    const timer = setTimeout(
      () =>
        costApi
          .ledgerProjects({ keyword: lookup, page_size: 100 })
          .then((r) => {
            if (active) choices(r.data?.items || []);
          })
          .catch(() => {
            if (active) issue("项目列表加载失败");
          }),
      200,
    );
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [lookup]);
  const pid = filters.project_id || (!result ? urlProject : "");
  const available =
    pid && !projects.some((p) => String(p.id) === pid)
      ? [{ id: pid, name: "项目 #" + pid }, ...projects]
      : projects;
  const sum = result?.summary;
  async function download(pdf = false) {
    try {
      const res = pdf
        ? await costApi.report(filters.project_id)
        : await costApi.exportLedger(
            Object.fromEntries(
              Object.entries(filters).filter(
                ([k, v]) => k !== "page" && v !== "",
              ),
            ),
          );
      const url = URL.createObjectURL(res.data);
      const a = document.createElement("a");
      a.href = url;
      a.download = pdf ? "项目累计成本汇总.pdf" : "项目成本明细.csv";
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 15000);
    } catch {
      issue("导出未完成，请核对权限，或缩小查询范围。");
    }
  }
  async function done(p) {
    open(false);
    select(null);
    inform(
      p ? "已保存，已切换至该项目的全部期间。" : "分摊完成，已刷新原始项目。",
    );
    if (p) {
      setQ("");
      setFilters({ ...defaults, project_id: String(p), range: "all" });
    }
    await loadCosts();
  }
  return (
    <div className="lc">
      <PageHeader
        title="成本核算"
        description="项目明细、分摊和成本结构"
        icon={Calculator}
        actions={
          <div className="lc-tools">
            <Button
              variant="outline"
              onClick={() => download()}
              disabled={!result}
            >
              <Download size={16} />
              导出报表
            </Button>
            {filters.project_id && (
              <Button
                variant="outline"
                disabled={!result}
                onClick={() => download(true)}
              >
                项目累计汇总 PDF
              </Button>
            )}
            {(result?.rights?.create || (!result && !loading && !problem)) && (
              <Button onClick={() => open(true)}>
                <Plus size={16} />
                录入成本
              </Button>
            )}
          </div>
        }
      />
      <section className="lc-panel">
        <div className="lc-tools">
          <label>
            检索项目
            <input
              value={lookup}
              onChange={(e) => find(e.target.value)}
              maxLength={50}
              placeholder="项目名称或编号"
            />
          </label>
          <label>
            项目范围
            <select
              value={filters.project_id}
              onChange={(e) => set("project_id", e.target.value)}
            >
              <option value="">全部项目</option>
              {available.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            成本类型
            <select
              value={filters.cost_type}
              onChange={(e) => set("cost_type", e.target.value)}
            >
              <option value="">全部类型</option>
              {Object.entries(labels).map(([k, t]) => (
                <option key={k} value={k}>
                  {t}
                </option>
              ))}
            </select>
          </label>
          <label>
            发生期间
            <select
              value={filters.range}
              onChange={(e) => set("range", e.target.value)}
            >
              <option value="month">本月</option>
              <option value="quarter">本季度</option>
              <option value="year">本年</option>
              <option value="all">全部</option>
            </select>
          </label>
          <label>
            成本口径
            <select
              value={filters.basis}
              onChange={(e) => set("basis", e.target.value)}
            >
              <option value="actual">实际</option>
              <option value="plan">计划及待核</option>
            </select>
          </label>
          <label>
            筛选明细
            <input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") set("keyword", q);
              }}
              placeholder="单号、项目或说明"
              maxLength={80}
            />
          </label>
          <button onClick={() => set("keyword", q)}>
            <Search size={15} />
            查询
          </button>
        </div>
        {info && <p role="status">{info}</p>}
        {(msg || problem) && (
          <p role="alert">
            {msg || problem}{" "}
            <button
              onClick={() => {
                issue("");
                loadCosts();
              }}
            >
              重新加载
            </button>
          </p>
        )}
        <div className="lc-cards">
          {[
            ["总成本", sum?.total],
            ["材料成本", sum?.by_type?.MATERIAL ?? 0],
            ["人工成本", sum?.by_type?.LABOR ?? 0],
            ["平均成本", sum?.count ? Number(sum.total) / sum.count : null],
          ].map(([name, v]) => (
            <div key={name}>
              <span>{name}</span>
              <b>{!sum || !sum.count ? "—" : money(v)}</b>
            </div>
          ))}
        </div>
        <p>
          按当前筛选的全部 {result?.total ?? "—"} 条汇总。
          {filters.basis === "actual"
            ? "已核工资替代同月工时试算，财务上传只计一次。"
            : "计划和缺费率待核项不并入实际。"}
        </p>
      </section>
      {result?.rights?.allocate && (
        <CostTools
          projects={available}
          pid={filters.project_id}
          done={loadCosts}
        />
      )}
      <section className="lc-panel">
        <h2>成本记录</h2>
        {loading && <p>加载中…</p>}
        {result && !costs.length && <p>当前筛选范围暂无记录。</p>}
        {!!costs.length && (
          <div className="lc-scroll">
            <table>
              <thead>
                <tr>
                  {["日期", "项目", "类型与来源", "说明", "金额", "操作"].map(
                    (t) => (
                      <th key={t}>{t}</th>
                    ),
                  )}
                </tr>
              </thead>
              <tbody>
                {costs.map((c) => (
                  <tr key={c.id}>
                    <td>{c.cost_date || "日期待核"}</td>
                    <td>{c.project_name}</td>
                    <td>
                      {labels[c.cost_type] || c.cost_type}
                      <small>
                        {c.source_no || "手工"} · #{c.id}
                      </small>
                    </td>
                    <td>{c.description || c.cost_category}</td>
                    <td>{money(c.amount)}</td>
                    <td>
                      {result.rights.allocate &&
                      (!c.source_type || c.source_type === "MANUAL") &&
                      !["LABOR", "人工", "人工费", "人工成本", "工资"].includes(
                        c.cost_type,
                      ) &&
                      filters.basis === "actual" ? (
                        <button onClick={() => select(c)}>分摊</button>
                      ) : (
                        "—"
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {result?.pages > 1 && (
          <div className="lc-tools">
            <button
              disabled={filters.page <= 1}
              onClick={() => set("page", filters.page - 1)}
            >
              上一页
            </button>
            <span>
              {filters.page} / {result.pages}
            </span>
            <button
              disabled={filters.page >= result.pages}
              onClick={() => set("page", filters.page + 1)}
            >
              下一页
            </button>
          </div>
        )}
      </section>
      {sum?.count > 0 && (
        <div className="lc-grid">
          <section className="lc-panel">
            <h2>成本类型分布</h2>
            {Object.entries(sum.by_type).map(([k, v]) => (
              <div className="lc-pair" key={k}>
                <span>{labels[k] || k}</span>
                <span>
                  {money(v)}{" "}
                  {Number(sum.total) > 0
                    ? ((Number(v) * 100) / Number(sum.total)).toFixed(1) + "%"
                    : "—"}
                </span>
              </div>
            ))}
          </section>
          <section className="lc-panel">
            <h2>项目成本排行</h2>
            {sum.ranking.map((r) => (
              <div className="lc-pair" key={r.id}>
                <span>{r.name}</span>
                <b>{money(r.total)}</b>
              </div>
            ))}
          </section>
        </div>
      )}
      {add && (
        <AddCost
          project={pid}
          projects={available}
          done={done}
          close={() => open(false)}
        />
      )}
      {split && (
        <Split
          projects={available}
          cost={split}
          close={() => select(null)}
          done={done}
        />
      )}
    </div>
  );
}
