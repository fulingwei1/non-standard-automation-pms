import Experience from "./Experience";
import { useState } from "react";
import { Search, ChevronRight, ExternalLink, Plus } from "lucide-react";
import { projectLibrary as api } from "../../services/projectLibrary";
import { Feedback, money, Pager, useRecords, explain } from "./shared";
import { asArray } from "../../utils/safeArray";

function Section({ title, rows, children }) {
  return (
    <div className="pl-section">
      <h3>
        {title} <small>{rows?.length ?? "无权限"}</small>
      </h3>
      {rows?.length ? (
        children
      ) : (
        <p>{rows == null ? "当前账号不可查看" : "暂无关联记录"}</p>
      )}
    </div>
  );
}

function CaseLink({ project, onLinked }) {
  const [query, setQuery] = useState({ page: 1 });
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const request = useRecords("unlinked", { ...query, page_size: 5 });
  async function link(row) {
    if (
      !window.confirm(
        "确认案例「" +
          row.name +
          "」的原始项目为 " +
          project.code +
          " " +
          project.name +
          "？已有来源不可覆盖。",
      )
    )
      return;
    setBusy(true);
    try {
      await api.link(project.id, row.id);
      onLinked();
    } catch (e) {
      setError(explain(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="pl-picker">
      <form
        className="pl-row"
        onSubmit={(e) => {
          e.preventDefault();
          setQuery({ page: 1, keyword: text.trim() });
        }}
      >
        <input
          className="pl-grow"
          aria-label="查找未关联案例"
          maxLength={120}
          placeholder="按案例、行业或设备检索"
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <button>查找案例</button>
      </form>
      <Feedback request={request} />
      {error && (
        <p role="alert" className="pl-warn">
          {error}
        </p>
      )}
      {(request.data?.items ?? []).map((row) => (
        <div key={row.id} className="pl-record">
          <div className="pl-row pl-between">
            <b>
              #{row.id} {row.name}
            </b>
            <button disabled={busy} onClick={() => link(row)}>
              关联到此项目
            </button>
          </div>
          <small>
            {row.industry} {row.equipment}
          </small>
          <p>{row.summary}</p>
        </div>
      ))}
      <Pager
        data={request.data}
        onChange={(page) => setQuery({ ...query, page })}
      />
    </div>
  );
}

function Dossier({ id, onAdd, selected, canPrice, canReadCost, checking }) {
  const [revision, setRevision] = useState(0);
  const [linking, setLinking] = useState(false);
  const request = useRecords("details", id || null, revision);
  const data = request.data;
  if (!id) return <div className="pl-card">选择项目查看工程资料</div>;
  if (!data)
    return (
      <div className="pl-card">
        <Feedback request={request} />
      </div>
    );
  const { project, bom, solutions, cases, purchases, documents, issues } = data;
  const bomRows = asArray(bom);
  const rest = bomRows.filter((row) => !selected.has(row.id));
  return (
    <div className="pl-card">
      <div className="pl-row pl-between">
        <div>
          <small>
            {project.code} · {project.industry || "未分类"} ·{project.stage}
          </small>
          <h2>{project.name}</h2>
        </div>
        <a href={"/projects/" + project.id} target="_blank" rel="noreferrer">
          原项目 <ExternalLink size={14} />
        </a>
      </div>
      {project.legacy && (
        <p className="pl-warn">历史档案未填启用状态，请核对原单。</p>
      )}
      {project.seeded && (
        <p className="pl-warn">
          演示项目仅供查看。系统排除其 BOM、采购价格和报价样本。
        </p>
      )}
      <p>{data.requirements || data.description || "暂无需求摘要"}</p>
      <div className="pl-metrics">
        <div>
          <small>实际成本明细合计</small>
          <strong>{money(data.actual_cost)}</strong>
        </div>
        <div>
          <small>已审批工时</small>
          <strong>
            {data.hours == null ? "暂无" : Number(data.hours) + " h"}
          </strong>
        </div>
        <div>
          <small>验收问题</small>
          <strong>{issues?.length ?? "无权限"}</strong>
        </div>
      </div>
      {data.can_sample && (
        <Experience key={id} id={id} openInitially={checking} />
      )}
      {data.reviewed_cost && (
        <div className="pl-record">
          <b>
            交付复盘 · 案例 #{data.reviewed_cost.case_id} ·{" "}
            {data.reviewed_cost.at?.slice(0, 10)}
          </b>
          <p>
            核价成本 {money(data.reviewed_cost.quote_cost)} · 回填时实际成本{" "}
            {money(data.reviewed_cost.actual_total_cost)} · 偏差{" "}
            {money(data.reviewed_cost.cost_deviation)} · 按未税报价测算毛利率{" "}
            {data.reviewed_cost.actual_margin}%
          </p>
          {data.reviewed_cost.estimated_hours != null && (
            <small>
              预计 {Number(data.reviewed_cost.estimated_hours)} 小时 · 已审批{" "}
              {data.reviewed_cost.approved_hours == null
                ? "暂无记录"
                : Number(data.reviewed_cost.approved_hours) + " 小时"}
            </small>
          )}
          {data.reviewed_cost.changed && (
            <p className="pl-warn">
              实际成本已变化，请回到原工单复核后再采用。
            </p>
          )}
        </div>
      )}
      <Section title="已发布 BOM" rows={bom}>
        <div className="pl-row pl-between">
          <p>
            按物料、规格和单位匹配。优先取最近收货采购价，其次取有效标准成本。
          </p>
          {canPrice && (
            <button
              className="pl-primary"
              disabled={!rest.length || rest.length > 200}
              onClick={() => onAdd(rest)}
            >
              <Plus size={15} />{" "}
              {rest.length ? "带入核价清单 · " + rest.length : "已全部带入"}
            </button>
          )}
        </div>
        {bomRows.map((row) => (
          <div key={row.id} className="pl-record pl-row pl-between">
            <div>
              <b>
                {row.name} {Number(row.quantity)} {row.unit}
              </b>
              <small>
                {row.code} {row.specification} · {row.number} / {row.version}
              </small>
              <p>
                {!canReadCost ? (
                  "未开放成本查看"
                ) : row.purchase ? (
                  "采购 " +
                  money(row.purchase.price) +
                  " · " +
                  row.purchase.reference
                ) : row.standard ? (
                  "标准 " +
                  money(row.standard.price) +
                  " · " +
                  row.standard.reference
                ) : (
                  <span className="pl-warn">缺少可核对成本，需要补价</span>
                )}
              </p>
            </div>
            {canPrice && (
              <button
                disabled={selected.has(row.id)}
                onClick={() => onAdd([row])}
              >
                {selected.has(row.id) ? "已带入" : "带入"}
              </button>
            )}
          </div>
        ))}
      </Section>
      <Section title="工程案例" rows={cases}>
        {asArray(cases).map((c) => (
          <div key={c.id} className="pl-record">
            <b>{c.name}</b>
            <p>{c.summary}</p>
            <p>{c.highlights}</p>
            {c.lessons && <p className="pl-warn">经验提醒 {c.lessons}</p>}
          </div>
        ))}
      </Section>
      {data.can_link && (
        <button onClick={() => setLinking((v) => !v)}>
          {linking ? "收起待关联案例" : "关联已有案例"}
        </button>
      )}
      {linking && (
        <CaseLink
          project={project}
          onLinked={() => {
            setLinking(false);
            setRevision((v) => v + 1);
          }}
        />
      )}
      <Section title="已审核方案" rows={solutions}>
        {asArray(solutions).map((s) => (
          <div className="pl-record" key={s.id}>
            <b>{s.name}</b> {s.number} · {s.version}
            <p>{s.overview}</p>
            <p>{s.spec}</p>
          </div>
        ))}
      </Section>
      <Section title="图纸与技术文件" rows={documents}>
        {documents?.map((d) => (
          <p key={d.id}>
            {d.number} {d.name} {d.version} {d.status}
          </p>
        ))}
      </Section>
      <Section title="已收货采购记录" rows={purchases}>
        {purchases?.map((p) => (
          <div className="pl-record" key={p.id}>
            <b>
              {p.name} {money(p.price)} / {p.unit}
            </b>
            <small>
              {p.specification} {p.reference} · {p.date}
            </small>
          </div>
        ))}
      </Section>
      <Section title="验收问题与处理" rows={issues}>
        {issues?.map((i) => (
          <div key={i.id} className="pl-record">
            <b>{i.title}</b>
            <small>
              {i.order} · {i.kind} · {i.number} · {i.status}
            </small>
            <p>{i.solution || "未记录处理方案"}</p>
          </div>
        ))}
      </Section>
    </div>
  );
}

export default function Archive({
  onAdd,
  selected,
  canPrice,
  canReadCost,
  canCheckSamples,
}) {
  const [text, setText] = useState("");
  const [filter, setFilter] = useState({
    page: 1,
    page_size: 10,
    completed: false,
  });
  const [choice, choose] = useState(null);
  const [checkVersion, refresh] = useState(0);
  const checking = !!canCheckSamples && !!filter.check_samples;
  const request = useRecords(
    "projects",
    { ...filter, check_samples: checking || undefined },
    checkVersion,
  );
  const { data } = request;
  const id =
    data?.items?.find((p) => p.id === choice)?.id || data?.items?.[0]?.id;
  function change(params) {
    setFilter({ ...filter, page: 1, ...params });
    choose(null);
  }
  return (
    <div className="pl-archive">
      <aside className="pl-card pl-list">
        <div className="pl-row pl-between">
          <h2>项目检索</h2>
          <small>{data ? data.total + " 个项目" : ""}</small>
        </div>
        <form
          className="pl-row"
          onSubmit={(e) => {
            e.preventDefault();
            change({ keyword: text.trim() });
          }}
        >
          <input
            className="pl-grow"
            aria-label="检索项目"
            maxLength={120}
            placeholder="项目、行业、方案或经验"
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
          <button aria-label="搜索项目">
            <Search size={16} />
          </button>
        </form>
        <div className="pl-row">
          {["", "ICT", "FCT", "BMS", "EOL", "AOI", "ATE"].map((type) => (
            <button
              key={type}
              aria-pressed={(filter.equipment || "") === type}
              onClick={() => change({ equipment: type })}
            >
              {type || "全部"}
            </button>
          ))}
        </div>
        {!checking && (
          <label className="pl-row">
            <input
              type="checkbox"
              checked={filter.completed}
              onChange={(e) => change({ completed: e.target.checked })}
            />
            仅看质保结项或已归档
          </label>
        )}
        {canCheckSamples && (
          <label className="pl-row">
            <input
              type="checkbox"
              checked={checking}
              onChange={(e) =>
                change({ check_samples: e.target.checked, completed: false })
              }
            />
            检查完工项目样本
          </label>
        )}
        {checking && (
          <>
            <small>
              检查可见的已完工、质保结项或已归档项目。点击项目核对缺项。保存或复核后刷新列表。
            </small>
            <button
              disabled={request.loading}
              onClick={() => refresh(checkVersion + 1)}
            >
              刷新样本状态
            </button>
          </>
        )}
        <Feedback request={request} />
        <div className="pl-projects">
          {(data?.items ?? []).map((p) => (
            <button
              className="pl-choice"
              key={p.id}
              onClick={() => choose(p.id)}
              aria-pressed={id === p.id}
            >
              <span>
                <small>
                  {p.code} · {p.stage}
                </small>
                {p.name}
                {checking && p.readiness && (
                  <small
                    className={
                      p.readiness.status === "可参与匹配"
                        ? "pl-accent"
                        : "pl-warn"
                    }
                  >
                    {p.readiness.status}
                    {p.readiness.problems.length > 0 &&
                      " · " +
                        p.readiness.problems[0] +
                        (p.readiness.problems.length > 1
                          ? " 等 " + p.readiness.problems.length + " 项"
                          : "")}
                  </small>
                )}
              </span>
              <ChevronRight size={15} />
            </button>
          ))}
        </div>
        <Pager data={data} onChange={(page) => change({ page })} />
      </aside>
      <Dossier
        key={id}
        id={id}
        checking={checking}
        onAdd={onAdd}
        selected={selected}
        canPrice={canPrice}
        canReadCost={canReadCost}
      />
    </div>
  );
}
