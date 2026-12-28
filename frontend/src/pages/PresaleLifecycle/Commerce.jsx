import Experience from "../PresaleProjectLibrary/Experience";
import { useState } from "react";
import { Feedback, money } from "../PresaleProjectLibrary/shared";
import {
  Confirm,
  decisionText,
  Download,
  Lookup,
  Reopen,
  useFlowQuery,
} from "./common";
import { Confirmed, Estimate } from "./Planning";

function Approval({ flow, run }) {
  const [note, setNote] = useState("");
  const [agreed, check] = useState(false);
  const a = flow.approval;
  if (!a) return null;
  const isQuote = a.kind === "QUOTE";
  const mayRevise =
    flow.permissions.owner &&
    flow.permissions.cost &&
    (isQuote ? flow.permissions.price : flow.permissions.contract);
  const task = a.steps.find((t) => t.mine);
  const permitted =
    task &&
    (isQuote
      ? flow.permissions.approve_quote
      : flow.permissions.approve_contract);
  return (
    <div className="pl-section">
      <div className="pl-row pl-between">
        <h3>{isQuote ? "报价及毛利率审批" : "合同审批"}</h3>
        <span className="sl-status">{decisionText(a.status)}</span>
      </div>
      <small>{a.number}</small>
      {a.steps.map((t) => (
        <div key={t.id} className="pl-record">
          <div className="pl-row pl-between">
            <b>
              {t.node} · {t.assignee || "待分配"}
            </b>
            <span>{decisionText(t.action || t.status)}</span>
          </div>
          {t.comment && <p>{t.comment}</p>}
        </div>
      ))}
      {permitted && (
        <>
          <label>
            审批意见
            <textarea
              value={note}
              rows={3}
              onChange={(e) => setNote(e.target.value)}
              maxLength={1000}
            />
          </label>
          <Confirm
            checked={agreed}
            onChange={check}
            label={
              isQuote
                ? flow.data.approval_brief
                  ? "我已核对报价版本、含税金额、交期和未税毛利率"
                  : "我已复核报价版本、成本、未税毛利和风险边界"
                : "我已核对合同主体、报价、付款、交期和验收条款"
            }
          />
          <div className="sl-actions">
            {["reject", "approve"].map((type) => (
              <button
                key={type}
                className={type === "approve" ? "pl-primary" : ""}
                disabled={
                  note.trim().length < 2 || (!agreed && type === "approve")
                }
                onClick={() =>
                  run("decision", {
                    task_id: task.id,
                    decision: type,
                    comment: note,
                  })
                }
              >
                {type === "approve" ? "批准当前节点" : "驳回本单"}
              </button>
            ))}
          </div>
        </>
      )}
      {mayRevise && a.status === "PENDING" && (
        <Reopen
          run={run}
          text={isQuote ? "撤回报价审批" : "撤回合同审批"}
          action="withdraw"
          note="仅发起人可撤回本次待办。历史审批留存，修订后需重新提交。"
        />
      )}
      {mayRevise &&
        ["REJECTED", "WITHDRAWN", "CANCELLED"].includes(a.status) && (
          <Reopen
            run={run}
            text={isQuote ? "修改报价" : "修订合同"}
            note={
              isQuote
                ? "原报价将标记为取消，修订后需重新评审。"
                : "原审批记录保留，修订后重新提交。"
            }
          />
        )}
    </div>
  );
}

function ContractEditor({ flow, run }) {
  const c = flow.data.contract;
  const [form, setForm] = useState({
    name: c?.name || flow.ticket.title + "销售合同",
    payment_terms: c?.payment_terms || "",
    delivery_terms: c?.delivery_terms || "",
    acceptance: c?.acceptance || flow.data.confirmed?.acceptance || "",
  });
  const dirty = !c || Object.keys(form).some((k) => c[k] !== form[k]);
  return (
    <section className="pl-section">
      <h3>{c ? "核对合同条款" : "从批准的报价拟定合同"}</h3>
      <p>合同金额与交付物沿用已批准版本。不确定的条款请先向客户核实。</p>
      {Object.entries({
        name: "合同名称",
        payment_terms: "付款条款",
        delivery_terms: "交付条款",
        acceptance: "合同验收标准",
      }).map(([k, label]) => (
        <label key={k}>
          {label}
          <textarea
            rows={k === "name" ? 1 : 2}
            value={form[k]}
            maxLength={
              {
                name: 195,
                acceptance: 2200,
                payment_terms: 1500,
                delivery_terms: 1200,
              }[k]
            }
            onChange={(e) => setForm({ ...form, [k]: e.target.value })}
          />
        </label>
      ))}
      <div className="sl-actions">
        <button
          disabled={
            !dirty || Object.values(form).some((v) => v.trim().length < 2)
          }
          className="pl-primary"
          onClick={() => run("contract", form)}
        >
          {c ? "保存合同修订" : "生成合同草稿"}
        </button>
        {c && (
          <button
            disabled={dirty}
            className="pl-primary"
            onClick={() => run("contract-submit")}
          >
            提交合同审批
          </button>
        )}
      </div>
    </section>
  );
}

function SignRecord({ run }) {
  const [date, setDate] = useState("");
  const [no, setNo] = useState("");
  const [source, setSource] = useState("");
  const [verified, check] = useState(false);
  return (
    <section className="pl-section">
      <h3>登记线下签署结果</h3>
      <p className="pl-warn">
        本步骤只登记已经签署的合同。不会代签、盖章或发送文件。
      </p>
      <div className="sl-pairs">
        <label>
          实际签署日
          <input
            type="date"
            value={date}
            onChange={(e) => setDate(e.target.value)}
          />
        </label>
        <label>
          客户合同编号
          <input
            value={no}
            onChange={(e) => setNo(e.target.value)}
            maxLength={100}
          />
        </label>
      </div>
      <label>
        已签原件归档编号或位置
        <input
          value={source}
          onChange={(e) => setSource(e.target.value)}
          maxLength={250}
        />
      </label>
      <Confirm
        checked={verified}
        onChange={check}
        label="我已逐项核对双方签署的原件与本次审批版本一致"
      />
      <button
        disabled={!verified || !date || !no.trim() || source.trim().length < 2}
        className="pl-primary"
        onClick={() => {
          if (window.confirm("确认按已签原件登记合同 " + no + "？"))
            run("register-signature", {
              signed_on: date,
              customer_reference: no,
              file_reference: source,
              verified,
            });
        }}
      >
        登记已签事实
      </button>
    </section>
  );
}

function Transfer({ flow, run }) {
  const [manager, pick] = useState(null);
  const [name, setName] = useState(flow.ticket.title);
  const [deliveryDate, setDate] = useState("");
  const [note, setNote] = useState("");
  return (
    <section className="pl-section">
      <h3>交接给项目经理</h3>
      <p>
        带入技术方案和风险处置，以审定成本作为预算。只生成待工程确认的 BOM
        草稿，不自动采购。
      </p>
      <label>
        项目名称
        <input
          maxLength={180}
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
      </label>
      <label>
        计划交付日
        <input
          type="date"
          value={deliveryDate}
          onChange={(e) => setDate(e.target.value)}
        />
      </label>
      {manager ? (
        <div className="pl-row pl-between">
          <b>
            项目经理 · {manager.name} / {manager.department}
          </b>
          <button onClick={() => pick(null)}>更换项目经理</button>
        </div>
      ) : (
        <Lookup title="项目经理" method="managers" onPick={pick} />
      )}
      <label>
        交接说明
        <textarea
          rows={3}
          value={note}
          onChange={(e) => setNote(e.target.value)}
          maxLength={1600}
          placeholder="注明待确认事项、交付责任和项目特殊约束。"
        />
      </label>
      <button
        className="pl-primary"
        disabled={
          !manager ||
          !deliveryDate ||
          name.trim().length < 2 ||
          note.trim().length < 2
        }
        onClick={() => {
          if (
            window.confirm(
              "确认新建项目「" + name + "」并交接给 " + manager.name + "？",
            )
          )
            run("handover", {
              name,
              manager_id: manager.id,
              delivery_date: deliveryDate,
              instructions: note,
            });
        }}
      >
        创建项目并交接
      </button>
    </section>
  );
}

function ApprovalBrief({ flow, run }) {
  const result = flow.data.approval_brief;
  const contract = result.contract;
  return (
    <>
      <h2>{contract ? "合同审批摘要" : "报价审批摘要"}</h2>
      <p>
        {flow.ticket.customer} · {result.number} / {result.version}
      </p>
      <div className="pl-metrics">
        <div>
          <small>含税金额</small>
          <strong>{money(result.total)}</strong>
        </div>
        <div>
          <small>交期</small>
          <strong>{result.lead_days} 天</strong>
        </div>
        {!contract && (
          <div>
            <small>未税毛利率</small>
            <strong>{result.gross_margin}%</strong>
          </div>
        )}
      </div>
      {contract ? (
        <div className="sl-note">
          <b>
            {contract.name} · {contract.number}
          </b>
          <p>付款 {contract.payment_terms}</p>
          <p>交付 {contract.delivery_terms}</p>
          <p>验收 {contract.acceptance}</p>
        </div>
      ) : (
        <p
          className={
            result.margin_policy.level === "normal" ? "sl-note" : "pl-warning"
          }
        >
          系统最低毛利率 {result.margin_policy.minimum}% · 预警线{" "}
          {result.margin_policy.warning}%
        </p>
      )}
      <small>
        此页仅展示当前分配给你的审批事项。内部成本、供应商价格和客户原件不随审批摘要披露。
      </small>
      <Approval flow={flow} run={run} />
    </>
  );
}

export function Commercial({ flow, run }) {
  const { estimate, sales, contract, signature, review } = flow.data;
  const { permissions: p, status, approval } = flow;
  const passed = approval?.status === "APPROVED";
  if (flow.data.approval_brief) return <ApprovalBrief flow={flow} run={run} />;
  if (!estimate || !p.cost) return <p>请由具有成本查看权限的负责人核对。</p>;
  return (
    <>
      <div className="pl-row pl-between">
        <h2>{contract ? "合同与交接" : "销售报价及毛利率"}</h2>
        <small>
          {sales.number} / {sales.version} · 截止 {sales.valid_until}
        </small>
      </div>
      <Confirmed flow={flow} />
      <p>{estimate.overview}</p>
      <p>
        交期 {estimate.lead_days} 天 · {estimate.estimated_hours} 小时 ·
        工程评审 {review.name}
      </p>
      <details className="sl-fold">
        <summary>工程审核及风险处置</summary>
        <p>{sales.risk_terms}</p>
      </details>
      <Estimate result={estimate} />
      {status === "QUOTED" && p.owner && p.price && p.submit_quote && (
        <>
          <button className="pl-primary" onClick={() => run("quote-submit")}>
            提交报价和毛利率审批
          </button>
          <Reopen
            run={run}
            text="撤销草稿并重新核价"
            note="原销售草稿标记为取消，修订后需重新审核。"
          />
        </>
      )}
      {contract && (
        <div className="sl-note">
          <b>
            {contract.number} · {contract.name}
          </b>
          <p>付款 {contract.payment_terms}</p>
          <p>交付 {contract.delivery_terms}</p>
          <p>验收 {contract.acceptance}</p>
        </div>
      )}
      <Approval flow={flow} run={run} />
      {p.owner &&
        p.contract &&
        ((status === "QUOTE_REVIEW" && passed) || status === "CONTRACT") && (
          <ContractEditor flow={flow} run={run} />
        )}
      {status === "CONTRACT_REVIEW" && passed && p.sign && (
        <SignRecord run={run} />
      )}
      {signature && (
        <div className="sl-note">
          签署日 {signature.date} · 客户合同 {signature.customer_reference} ·
          归档依据 {signature.file_reference}
        </div>
      )}
      {status === "SIGNED" && p.create_project && p.handover && (
        <Transfer flow={flow} run={run} />
      )}
    </>
  );
}

export function KnowledgeReturn({ flow, run }) {
  const [epoch, setEpoch] = useState(0);
  const { permissions: p } = flow;
  const canRead = p.feedback && p.cost && p.project_visible;
  const r = useFlowQuery("feedback", canRead ? flow.ticket.id : null, epoch);
  const { data } = r;
  const { handover, feedback } = flow.data;
  const [note, setNote] = useState(feedback?.findings || "");
  const [checked, check] = useState(false);
  if (!handover)
    return (
      <>
        <h2>项目已交接</h2>
        <p>当前账号没有该项目的交接资料或复盘明细访问权限。</p>
      </>
    );
  return (
    <>
      <div className="pl-row pl-between">
        <h2>项目复盘与知识回填</h2>
        {p.project_visible && (
          <a href={"/projects/" + handover.project_id}>
            {handover.project_code} · 打开原项目 ↗
          </a>
        )}
      </div>
      <p>
        {handover.name} · {handover.manager} · 计划交付 {handover.delivery_date}
      </p>
      <div className="sl-note">
        <b>{handover.bom_no} · 移交时为草稿</b>
        <p>{handover.instructions}</p>
        <p>
          {handover.payment_count
            ? "已按合同生成 " + handover.payment_count + " 期收款计划"
            : "付款比例未能可靠拆分，请在项目中核实收款计划。"}
        </p>
        {p.pack && p.cost && p.project_visible && <Download flow={flow} />}
      </div>
      <Confirmed flow={flow} />
      {!canRead && (
        <p className="sl-note">
          复盘明细仅对具备该项目、知识、成本、验收和工时读取权限的成员开放。
        </p>
      )}
      {canRead && (
        <div className="pl-row pl-between">
          <h3>实际结果与核价基线</h3>
          <button
            onClick={() => {
              setEpoch((v) => v + 1);
              check(false);
            }}
          >
            刷新原单
          </button>
        </div>
      )}
      <Feedback request={r} />
      {data && (
        <>
          <div className="pl-metrics">
            <div>
              <small>报价成本</small>
              <strong>{money(data.quote_cost)}</strong>
            </div>
            <div>
              <small>实际明细 · {data.cost_rows} 笔</small>
              <strong>{money(data.actual_total_cost)}</strong>
            </div>
            <div>
              <small>实际 − 报价成本</small>
              <strong>{money(data.cost_deviation)}</strong>
            </div>
            <div>
              <small>预计工时</small>
              <strong>{Number(data.estimated_hours)} h</strong>
            </div>
            <div>
              <small>已审批工时</small>
              <strong>
                {data.approved_hours == null
                  ? "暂无"
                  : Number(data.approved_hours) + " h"}
              </strong>
            </div>
            <div>
              <small>按未税合同额估算毛利</small>
              <strong>
                {data.actual_margin == null ? "暂无" : data.actual_margin + "%"}
              </strong>
            </div>
          </div>
          <small>
            仅统计已录入的实际项目成本，未包含尚未归集的费用。不能代替财务结算。
          </small>
          {Object.entries(data.breakdown).map(([k, v]) => (
            <div key={k} className="pl-row pl-between">
              <span>{k}</span>
              {money(v)}
            </div>
          ))}
          <div className="pl-section">
            <h3>验收结果与整改经验</h3>
            {data.orders.map((o) => (
              <div key={o.id} className="sl-pair">
                <b>
                  {o.no} · {o.kind}
                </b>
                <p>
                  {o.result || o.status} {o.conclusion}
                </p>
              </div>
            ))}
            {data.issues.map((issue) => (
              <div key={issue.id} className="pl-record">
                <b>
                  {issue.no} · {issue.title}
                </b>
                <p>
                  {issue.status} · {issue.solution || "未记录解决方法"}
                </p>
              </div>
            ))}
            {!data.orders.length && <p>尚未查到验收单</p>}
          </div>
          {!!data.problems.length && (
            <div className="pl-warning">{data.problems.join("；")}</div>
          )}
          {feedback && data?.project_id && p.line_history && (
            <Experience key={data.project_id} id={data.project_id} />
          )}
          {feedback && (
            <div className="sl-note">
              已关联知识案例 #{feedback.case_id} ·{" "}
              {data.changed
                ? "原始资料已变化，请重新复核"
                : "与上次回填依据一致"}
            </div>
          )}
          {flow.permissions.knowledge && !data.problems.length && (
            <>
              <label>
                补充工程经验
                <textarea
                  rows={4}
                  maxLength={1800}
                  value={note}
                  onChange={(e) => {
                    setNote(e.target.value);
                    check(false);
                  }}
                  placeholder="建议复用哪些模块？实际偏差和问题原因是什么？下次如何规避？"
                />
              </label>
              <Confirm
                checked={checked}
                onChange={check}
                label="已核对实际成本、工时、验收结果及脱敏内容，仅在原项目可见范围使用"
              />
              <button
                className="pl-primary"
                disabled={
                  !checked ||
                  note.trim().length < 2 ||
                  (feedback &&
                    !data.changed &&
                    note.trim() === feedback.findings)
                }
                onClick={() =>
                  run("feedback", {
                    basis: data.basis,
                    findings: note,
                    verified: checked,
                  })
                }
              >
                {feedback ? "更新原知识案例" : "确认回填项目知识库"}
              </button>
            </>
          )}
        </>
      )}
    </>
  );
}
