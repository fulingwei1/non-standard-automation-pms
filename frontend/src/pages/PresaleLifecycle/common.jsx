import { useState } from "react";
import { lifecycle } from "../../services/presaleLifecycle";
import { useRecords, Feedback, Pager } from "../PresaleProjectLibrary/shared";

export const stages = [
  ["询盘与需求", ["NEW", "ANALYZED"]],
  ["方案与核价", ["CONFIRMED", "PLANNED", "COSTED"]],
  ["工程评审", ["REVIEW", "ENGINEERED"]],
  ["报价审批", ["QUOTED", "QUOTE_REVIEW"]],
  ["合同与交接", ["CONTRACT", "CONTRACT_REVIEW", "SIGNED"]],
  ["项目复盘", ["HANDED_OVER", "CLOSED"]],
];

export const states = {
  NEW: "待录入",
  ANALYZED: "待澄清",
  CONFIRMED: "需求已确认",
  PLANNED: "初步方案",
  COSTED: "已核价",
  REVIEW: "工程评审中",
  ENGINEERED: "工程已通过",
  QUOTED: "销售报价草稿",
  QUOTE_REVIEW: "报价审批",
  CONTRACT: "合同草稿",
  CONTRACT_REVIEW: "合同审批",
  SIGNED: "已签待交接",
  HANDED_OVER: "已移交项目",
  CLOSED: "复盘已入库",
};

export const actions = {
  intake: "提取需求",
  confirm: "确认需求",
  "link-opportunity": "核对客户并关联商机",
  plan: "生成初稿",
  cost: "确认核价",
  "clone-tier": "派生配置档",
  "select-tier": "选定签约档",
  "activate-tier": "切换编辑档",
  "review-submit": "提交工程评审",
  engineering: "工程评审",
  quote: "生成销售草稿",
  "quote-submit": "提交报价审批",
  decision: "审批处理",
  contract: "拟定合同",
  "contract-submit": "提交合同审批",
  "register-signature": "登记已签合同",
  handover: "交接项目",
  feedback: "复盘入库",
  reopen: "退回修订",
  withdraw: "撤回审批",
};

export function useFlowQuery(method, params, epoch = 0) {
  return useRecords(method, params, epoch, lifecycle);
}

export function decisionText(status) {
  return (
    {
      APPROVED: "已批准",
      REJECTED: "已驳回",
      CANCELLED: "已取消",
      WITHDRAWN: "已撤回",
      PENDING: "待审批",
      COMPLETED: "已处理",
      DRAFT: "草稿",
      IN_PROGRESS: "办理中",
      PENDING_APPROVAL: "待审批",
      WAITING: "等待前序节点",
      SKIPPED: "已跳过",
      RETURNED: "已退回",
      WITHDRAW: "撤回",
      CANCEL: "取消",
      TRANSFER: "转审",
      TRANSFERRED: "已转审",
      TERMINATED: "已终止",
      TIMEOUT: "已超时",
      EXPIRED: "已过期",
      AUTO_PASS: "超时通过",
      AUTO_REJECT: "超时驳回",
      RETURN: "退回",
      ADD_APPROVER: "加签",
      DELEGATED: "已委托",
      APPROVE: "通过",
      REJECT: "驳回",
    }[String(status || "").toUpperCase()] || "状态待核对"
  );
}

export function Confirm({ label, checked, onChange, disabled = false }) {
  return (
    <label className="pl-row sl-consent">
      <input
        type="checkbox"
        disabled={disabled}
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
      />
      {label}
    </label>
  );
}

export function Navigation({ flow }) {
  const current = stages.findIndex(([_, list]) => list.includes(flow.status));
  return (
    <ol className="sl-stages" aria-label="业务阶段">
      {stages.map(([title], index) => (
        <li
          key={title}
          aria-current={index === current ? "step" : undefined}
          className={index < current || flow.status === "CLOSED" ? "done" : ""}
        >
          <span>
            {index < current || flow.status === "CLOSED" ? "✓" : index + 1}
          </span>
          {title}
        </li>
      ))}
    </ol>
  );
}

export function Download({ flow, file }) {
  const [err, setErr] = useState("");
  return (
    <div>
      <button
        type="button"
        onClick={async () => {
          try {
            setErr("");
            await lifecycle.download(
              flow.ticket.id,
              file ? "sources/" + file.id : "handover",
              file?.name || flow.data.handover.project_code + "-交接包.json",
            );
          } catch {
            setErr("文件读取失败，请检查权限。");
          }
        }}
      >
        {file ? "下载原件" : "下载项目交接包"}
      </button>
      {err && <small role="alert">{err}</small>}
    </div>
  );
}

export function Lookup({ method, title, onPick }) {
  const [term, setTerm] = useState("");
  const [query, setQuery] = useState({ page: 1, page_size: 8 });
  const r = useFlowQuery(method, query);
  return (
    <div className="sl-lookup">
      <form
        className="pl-row"
        onSubmit={(e) => {
          e.preventDefault();
          setQuery({ ...query, keyword: term.trim(), page: 1 });
        }}
      >
        <input
          aria-label={"检索" + title}
          maxLength={method === "managers" ? 64 : 100}
          placeholder={"检索" + title}
          value={term}
          onChange={(e) => setTerm(e.target.value)}
        />
        <button>查询</button>
      </form>
      <Feedback request={r} />
      {(r.data?.items ?? []).map((row) => (
        <button key={row.id} className="pl-choice" onClick={() => onPick(row)}>
          <span>
            {row.name}
            <small>
              {row.customer && row.customer + " · "}
              {row.code || row.department} · #{row.id}
            </small>
          </span>
          选择
        </button>
      ))}
      <Pager data={r.data} onChange={(page) => setQuery({ ...query, page })} />
    </div>
  );
}

function LinkPicker({ flow, run }) {
  const [chosen, choose] = useState(null);
  const [checked, setChecked] = useState(false);
  if (!chosen)
    return <Lookup title="商机" method="opportunities" onPick={choose} />;
  return (
    <>
      <p>
        {chosen.code} · {chosen.name} · {chosen.customer}
      </p>
      <Confirm
        label={
          "已核实询盘「" +
          (flow.ticket.customer || flow.ticket.title) +
          "」属于客户「" +
          chosen.customer +
          "」"
        }
        checked={checked}
        onChange={setChecked}
      />
      <div className="sl-actions">
        <button
          onClick={() => {
            choose(null);
            setChecked(false);
          }}
        >
          重选
        </button>
        <button
          className="pl-primary"
          disabled={!checked}
          onClick={() =>
            run("link-opportunity", {
              opportunity_id: chosen.id,
              customer_id: chosen.customer_id,
              verified: checked,
            })
          }
        >
          确认关联商机
        </button>
      </div>
    </>
  );
}

export function LinkOpportunity({ flow, run }) {
  const [active, open] = useState(false);
  if (
    flow.ticket.opportunity_id ||
    !flow.permissions.owner ||
    !flow.permissions.link_opportunity
  )
    return null;
  return (
    <div className="sl-note">
      <p>正式送审前须核实客户主体，并关联您有权管理的商机。</p>
      {active ? (
        <LinkPicker flow={flow} run={run} />
      ) : (
        <button onClick={() => open(true)}>选择并关联商机</button>
      )}
    </div>
  );
}

export function Files({ flow }) {
  const sources = flow.data.sources || [];
  if (!sources.length) return null;
  return (
    <details className="sl-fold">
      <summary>询盘与原始资料 · {sources.length}</summary>
      {flow.data.inquiry && <p>{flow.data.inquiry}</p>}
      {sources.map((s) => (
        <div className="pl-row pl-between pl-record" key={s.id}>
          <div>
            {s.name}
            <small>
              提取 {s.text_length} 字 · {s.parts} 个片段
            </small>
          </div>
          <Download flow={flow} file={s} />
        </div>
      ))}
    </details>
  );
}

export function Reopen({
  run,
  text = "退回修订",
  action = "reopen",
  note = "当前版本及原因将保留在流程记录里。",
}) {
  const [reason, setReason] = useState("");
  return (
    <details className="sl-fold">
      <summary>{text}</summary>
      <p>{note}</p>
      <label>
        {action === "withdraw" ? "撤回原因" : "修订原因"}
        <input
          value={reason}
          maxLength={500}
          onChange={(e) => setReason(e.target.value)}
        />
      </label>
      <button
        disabled={reason.trim().length < 2}
        onClick={() => run(action, { comment: reason.trim() })}
      >
        {action === "withdraw" ? "确认撤回审批" : "确认修订"}
      </button>
    </details>
  );
}
