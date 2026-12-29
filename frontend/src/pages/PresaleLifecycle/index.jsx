import { useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  ArrowLeft,
  ArrowRight,
  BriefcaseBusiness,
  RefreshCw,
  Search,
  Plus,
  Check,
} from "lucide-react";
import { lifecycle as api } from "../../services/presaleLifecycle";
import { uuid } from "../PresaleProjectLibrary/costRows";
import { Feedback, Pager, explain } from "../PresaleProjectLibrary/shared";
import { actions, states, Navigation, Lookup, useFlowQuery } from "./common";
import Intake, { PlanningNotice } from "./Intake";
import { PlanCost, Recommendations, TechnicalReview } from "./Planning";
import { TierCompare } from "./TierCompare";
import { Commercial, KnowledgeReturn } from "./Commerce";
import "../PresaleProjectLibrary/library.css";
import "./lifecycle.css";

function NewTicket({ select, rights }) {
  const [opp, pick] = useState(null);
  const [standalone, setStandalone] = useState(!rights.opportunities);
  const [customer, setCustomer] = useState("");
  const [title, setTitle] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function create() {
    setBusy(true);
    setError("");
    try {
      const result = await api.open({
        ...(standalone
          ? { customer_name: customer.trim() }
          : { opportunity_id: opp.id }),
        title: title.trim(),
      });
      select(result.id);
    } catch (e) {
      setError(explain(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <fieldset className="pl-card" disabled={busy}>
      <h2>发起客户询盘</h2>
      <PlanningNotice rights={rights} />
      {rights.opportunities && (
        <div className="pl-row pl-tabs">
          <button
            aria-pressed={!standalone}
            onClick={() => setStandalone(false)}
          >
            从商机发起
          </button>
          <button
            aria-pressed={standalone}
            onClick={() => {
              setStandalone(true);
              pick(null);
              setTitle("");
            }}
          >
            先登记询盘
          </button>
        </div>
      )}
      {standalone ? (
        <p>可先登记客户需求。提交工程评审前，需核实客户主体并关联已有商机。</p>
      ) : (
        <p>选择当前有权管理的商机。已有售前工单可直接从工单列表打开。</p>
      )}
      {!opp && !standalone ? (
        <Lookup
          title="商机"
          method="opportunities"
          onPick={(o) => {
            pick(o);
            setTitle(o.name);
          }}
        />
      ) : (
        <>
          {standalone ? (
            <label>
              询盘客户标识
              <input
                maxLength={100}
                placeholder="客户简称或询盘代号"
                value={customer}
                onChange={(e) => setCustomer(e.target.value)}
              />
            </label>
          ) : (
            <div className="pl-row pl-between">
              <b>
                {opp.code} · {opp.name} · {opp.customer}
              </b>
              <button onClick={() => pick(null)}>重新选择</button>
            </div>
          )}
          <label>
            售前工单标题
            <input
              value={title}
              maxLength={190}
              onChange={(e) => setTitle(e.target.value)}
            />
          </label>
          <button
            className="pl-primary"
            disabled={
              title.trim().length < 2 || (standalone && !customer.trim())
            }
            onClick={create}
          >
            创建或打开工单
          </button>
        </>
      )}
      {error && (
        <p role="alert" className="pl-warning">
          {error}
        </p>
      )}
    </fieldset>
  );
}

function Tickets({ select, initialTab }) {
  const capabilities = useFlowQuery("capabilities", {});
  const rights = capabilities.data?.permissions;
  if (!rights) return <Feedback request={capabilities} />;
  if (!rights.tickets && !rights.inbox)
    return <p className="pl-card">当前账号没有可查看的工单或审批事项。</p>;
  return (
    <TicketBoard select={select} initialTab={initialTab} rights={rights} />
  );
}

function TicketBoard({ select, initialTab, rights }) {
  const tabs = {
    ...(rights.tickets ? { tickets: "工单列表" } : {}),
    ...(rights.review ? { review: "待工程评审" } : {}),
    ...(rights.inbox ? { inbox: "我的审批" } : {}),
  };
  const [tab, choose] = useState(() =>
    (initialTab === "create" && rights.intake) ||
    Object.hasOwn(tabs, initialTab)
      ? initialTab
      : Object.keys(tabs)[0],
  );
  const [term, setTerm] = useState("");
  const [filter, setFilter] = useState({ page: 1, page_size: 12 });
  const [epoch, reload] = useState(0);
  const request = useFlowQuery(
    tab === "inbox" ? "inbox" : "tickets",
    tab === "create"
      ? null
      : tab === "inbox"
        ? { page: filter.page, page_size: 12 }
        : { ...filter, only_review: tab === "review" },
    epoch,
  );
  return (
    <>
      <header className="pl-row pl-between">
        <div>
          <small className="pl-accent">售前工程 / 业务协同</small>
          <h1>售前到交付</h1>
        </div>
        <div className="pl-row">
          {rights.library && (
            <a href="/presales/project-library">历史项目与核价 ↗</a>
          )}
          {rights.intake && (
            <button className="pl-primary" onClick={() => choose("create")}>
              <Plus size={16} />
              新询盘
            </button>
          )}
        </div>
      </header>
      <div className="pl-row pl-between sl-toolbar">
        <div className="pl-tabs">
          {Object.entries(tabs).map(([id, name]) => (
            <button
              key={id}
              aria-pressed={tab === id}
              onClick={() => {
                choose(id);
                setTerm("");
                setFilter({ page: 1, page_size: 12 });
              }}
            >
              {name}
            </button>
          ))}
        </div>
        <button
          aria-label="刷新商机与工单"
          onClick={() => reload((x) => x + 1)}
        >
          <RefreshCw size={16} />
          刷新
        </button>
      </div>
      {tab === "create" ? (
        <NewTicket select={select} rights={rights} />
      ) : (
        <section className="pl-card">
          {tab !== "inbox" && (
            <form
              className="pl-row sl-search"
              onSubmit={(e) => {
                e.preventDefault();
                setFilter({ page: 1, page_size: 12, keyword: term.trim() });
              }}
            >
              <input
                aria-label="查找工单"
                value={term}
                maxLength={100}
                placeholder="工单号、客户或项目名称"
                onChange={(e) => setTerm(e.target.value)}
              />
              <button>
                <Search size={15} />
                查找
              </button>
            </form>
          )}
          <Feedback request={request} />
          {(request.data?.items ?? []).map((t) => (
            <button
              key={t.task_id || t.id}
              className="sl-ticket"
              onClick={() => select(t.id, tab)}
            >
              <BriefcaseBusiness size={20} />
              <span>
                <small>
                  {t.number} · {t.customer || "未关联客户"}
                </small>
                <b>{t.title}</b>
              </span>
              <span>
                <small>{t.instance_no || t.applicant || "未记录发起人"}</small>
                {t.assignee || "未指派"}
              </span>
              <span className="sl-status">
                {states[t.status] || "状态待核对"}
              </span>
              <ArrowRight size={16} />
            </button>
          ))}
          <Pager
            data={request.data}
            onChange={(page) => setFilter({ ...filter, page })}
          />
        </section>
      )}
    </>
  );
}

function Exports({ flow }) {
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  const { permissions: perm, data } = flow;
  const canWord = perm.export_proposal && (data.technical || data.estimate);
  const canExcel = perm.export_cost && perm.cost && data.estimate;
  if (!perm.member || flow.status === "PLANNED" || (!canWord && !canExcel))
    return null;
  async function get(kind, file) {
    setBusy(true);
    setProblem("");
    try {
      await api.download(
        flow.ticket.id,
        "exports/" + kind + "?revision=" + flow.revision,
        flow.ticket.number + "-R" + flow.revision + "-" + file,
      );
    } catch (error) {
      setProblem(
        error?.response?.status === 409
          ? "工单有更新，请先刷新再导出。"
          : "导出失败，请检查工单或权限。",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="pl-card sl-exports">
      <h3>导出已保存版本</h3>
      <p>第 {flow.revision} 次记录，仅供内部核对。</p>
      {canWord && (
        <button
          disabled={busy}
          onClick={() => get("proposal", "技术方案.docx")}
        >
          下载技术方案 Word
        </button>
      )}
      {canExcel && (
        <button disabled={busy} onClick={() => get("cost", "内部核价.xlsx")}>
          下载内部核价 Excel
        </button>
      )}
      {problem && (
        <p className="pl-warn" role="alert">
          {problem}
        </p>
      )}
    </section>
  );
}

function Timeline({ flow }) {
  return (
    <aside className="sl-side">
      <Exports flow={flow} key={flow.revision} />
      <section className="pl-card">
        <h3>工单关联</h3>
        <dl>
          <dt>客户</dt>
          <dd>{flow.ticket.customer || "待关联"}</dd>
          <dt>发起人</dt>
          <dd>{flow.ticket.applicant || "未记录"}</dd>
          <dt>工程师</dt>
          <dd>{flow.ticket.assignee || "待指派"}</dd>
          <dt>商机</dt>
          <dd>
            {flow.ticket.opportunity_id
              ? "#" + flow.ticket.opportunity_id
              : "待关联"}
          </dd>
          {Object.entries({
            analysis_id: "需求单",
            solution_id: "方案",
            cost_draft_id: "核价单",
            quote_id: "销售报价",
            quote_version_id: "报价版本",
            contract_id: "合同",
            project_id: "项目",
            case_id: "复盘案例",
          })
            .filter(([k]) => flow.refs[k])
            .map(([k, label]) => (
              <div key={k}>
                <dt>{label}</dt>
                <dd>#{flow.refs[k]}</dd>
              </div>
            ))}
        </dl>
        {!flow.ticket.opportunity_id && flow.permissions.link_opportunity && (
          <p className="pl-warn">确认需求后可在本页关联商机。</p>
        )}
      </section>
      {!!flow.events.length && (
        <section className="pl-card">
          <h3>流程记录</h3>
          <ol className="sl-timeline">
            {flow.events.map((event) => (
              <li key={event.revision}>
                <b>{actions[event.action] || event.action}</b>
                <small>
                  {event.operator} · {event.at?.slice(5, 16).replace("T", " ")}
                </small>
                {event.comment && <small>{event.comment}</small>}
              </li>
            ))}
          </ol>
        </section>
      )}
    </aside>
  );
}

function Workspace({ ticket, leave }) {
  const [epoch, refresh] = useState(0);
  const query = useFlowQuery("flow", ticket, epoch);
  const flow = query.data;
  const [message, setMessage] = useState("");
  const [problem, setProblem] = useState("");
  const [pending, setPending] = useState("");
  const busy = useRef(false);
  const last = useRef(null);
  const top = useRef(null);
  const reset = () => {
    setProblem("");
    setMessage("");
    refresh((x) => x + 1);
  };
  async function run(action, fields = {}, callback = null) {
    if (busy.current || !flow) return;
    busy.current = true;
    setPending(action);
    setProblem("");
    setMessage("");
    const stamp = JSON.stringify([
      ticket,
      flow.revision,
      action,
      fields,
      fields.sources?.map((s) => [
        s.file.name,
        s.file.size,
        s.file.lastModified,
      ]),
    ]);
    if (last.current?.stamp !== stamp) last.current = { stamp, key: uuid() };
    const cmd = { ...fields, key: last.current.key, revision: flow.revision };
    try {
      if (callback) {
        callback(await api.preview(ticket, { ...cmd, action: "cost" }));
        return;
      }
      const res =
        action === "intake"
          ? await api.intake(ticket, cmd)
          : await api.act(ticket, { ...cmd, action });
      last.current = null;
      const text = res.replayed
        ? "相同请求已处理，已读取当前进度。"
        : actions[action] + "已完成";
      if (action === "decision" && !flow.permissions.member) {
        leave("inbox", text);
        return;
      }
      setMessage(text);
      refresh((x) => x + 1);
      top.current?.scrollIntoView?.({ block: "start" });
    } catch (e) {
      setProblem(explain(e));
      top.current?.scrollIntoView?.({ block: "start" });
    } finally {
      busy.current = false;
      setPending("");
    }
  }
  function step() {
    const ctx = { flow, run };
    switch (flow.status) {
      case "NEW":
      case "ANALYZED":
        return <Intake {...ctx} />;
      case "CONFIRMED":
        return <Recommendations {...ctx} />;
      case "PLANNED":
        return (
          <>
            <TierCompare {...ctx} />
            <PlanCost
              {...ctx}
              preview={(data, callback) => run("preview", data, callback)}
            />
          </>
        );
      case "COSTED":
        return (
          <>
            <TierCompare {...ctx} />
            <TechnicalReview {...ctx} />
          </>
        );
      case "REVIEW":
      case "ENGINEERED":
        return (
          <>
            <TierCompare {...ctx} />
            <TechnicalReview {...ctx} />
          </>
        );
      case "QUOTED":
      case "QUOTE_REVIEW":
      case "CONTRACT":
      case "CONTRACT_REVIEW":
      case "SIGNED":
        return (
          <>
            <TierCompare {...ctx} />
            <Commercial {...ctx} />
          </>
        );
      case "HANDED_OVER":
      case "CLOSED":
        return <KnowledgeReturn {...ctx} />;
      default:
        return <p>无法识别工单状态，请核实原始记录。</p>;
    }
  }
  return (
    <div ref={top} className="sl-work">
      <div className="pl-row pl-between">
        <button disabled={!!pending} onClick={() => leave()}>
          <ArrowLeft size={15} />
          返回工单
        </button>
        <button disabled={!!pending} onClick={reset}>
          <RefreshCw size={14} />
          刷新进度
        </button>
      </div>
      <Feedback request={query} />
      {flow && (
        <>
          <header className="pl-row pl-between">
            <div>
              <small>
                {flow.ticket.number} · 第 {flow.revision} 次记录
              </small>
              <h1>{flow.ticket.title}</h1>
            </div>
            <span className="sl-status">{states[flow.status]}</span>
          </header>
          <Navigation flow={flow} />
          {message && (
            <div role="status" className="pl-notice pl-row">
              <Check size={16} />
              {message}
            </div>
          )}
          {problem && (
            <p role="alert" className="pl-warning">
              {problem}
            </p>
          )}
          {pending && (
            <div role="status" className="pl-notice">
              {pending === "intake"
                ? "正在本机识别资料并核对证据，多页图纸需要一些时间…"
                : "正在核对原单并处理，请勿重复提交…"}
            </div>
          )}
          <div className="sl-columns">
            <fieldset
              className="pl-card sl-main"
              disabled={!!pending}
              key={flow.revision}
            >
              {step()}
            </fieldset>
            <Timeline flow={flow} />
          </div>
        </>
      )}
    </div>
  );
}

export default function PresaleLifecycle() {
  const [params, setParams] = useSearchParams();
  const [notice, setNotice] = useState("");
  const ticket = Number(params.get("ticket_id") || params.get("ticketId"));
  function select(id, tab) {
    setNotice("");
    const next = new URLSearchParams(params);
    next.set("ticket_id", String(id));
    next.delete("ticketId");
    if (tab) next.set("list", tab);
    setParams(next);
  }
  function leave(tab, message) {
    const next = new URLSearchParams(params);
    next.delete("ticket_id");
    next.delete("ticketId");
    if (tab) next.set("list", tab);
    setNotice(message || "");
    setParams(next);
  }
  return (
    <main className="project-library sl-page">
      {notice && (
        <div className="pl-notice" role="status">
          {notice}
        </div>
      )}
      {ticket > 0 && Number.isSafeInteger(ticket) ? (
        <Workspace key={ticket} ticket={ticket} leave={leave} />
      ) : (
        <Tickets initialTab={params.get("list")} select={select} />
      )}
    </main>
  );
}
