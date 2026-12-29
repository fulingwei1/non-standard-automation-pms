import { LineModelEditor } from "./LineModel";
import { useState } from "react";
import { BookOpen, Calculator, History, Plus } from "lucide-react";
import { projectLibrary as api } from "../../services/projectLibrary";
import Archive from "./Archive";
import {
  explain,
  Feedback,
  money,
  Pager,
  tierLabel,
  useRecords,
  quantityOK,
} from "./shared";
import { Line, Summary, PriceLookup } from "./CostFields";
import { makeRow, uuid, lossOK, lossFields } from "./costRows";
import { asArray } from "../../utils/safeArray";
import "./library.css";

function Ticket({ ticket, setTicket }) {
  const [text, setText] = useState("");
  const [query, setQuery] = useState({ page: 1 });
  const request = useRecords("tickets", { ...query, page_size: 20 });
  const options = asArray(request.data?.items);
  return (
    <div className="pl-card">
      <div className="pl-row">
        <form
          className="pl-row"
          onSubmit={(e) => {
            e.preventDefault();
            setQuery({ keyword: text, page: 1 });
          }}
        >
          <input
            aria-label="工单检索"
            maxLength={100}
            placeholder="工单号或标题"
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
          <button>查找</button>
        </form>
        <select
          aria-label="目标售前工单"
          className="pl-grow"
          value={ticket}
          onChange={(e) => setTicket(e.target.value)}
        >
          <option value="">选择目标售前工单</option>
          {ticket && !options.some((t) => String(t.id) === ticket) && (
            <option value={ticket}>工单 #{ticket}</option>
          )}
          {options.map((t) => (
            <option key={t.id} value={t.id}>
              {t.number} · {t.title}
              {t.opportunity_id ? "" : "（未关联商机）"}
            </option>
          ))}
        </select>
      </div>
      <Feedback request={request} />
      <Pager
        data={request.data}
        onChange={(page) => setQuery({ ...query, page })}
      />
    </div>
  );
}

function HistoryList({ ticket, refresh, promote, busy }) {
  const [page, setPage] = useState(1);
  const request = useRecords(
    "drafts",
    ticket ? { ticket_id: Number(ticket), page, page_size: 5 } : null,
    refresh,
  );
  return (
    <div className="pl-card">
      <h2>我的核价草稿</h2>
      <p>
        {ticket
          ? "采纳后创建销售报价草稿，仍需走原有审核流程。"
          : "先选择目标售前工单。"}
      </p>
      <Feedback request={request} />
      {(request.data?.items ?? []).map((item) => (
        <details key={item.id} className="pl-section">
          <summary>
            {item.number} · {money(item.total)} ·{" "}
            {{
              draft: "草稿",
              accepted: "已采纳",
              approved: "已审核",
              rejected: "已驳回",
              pending_approval: "待审批",
              sent: "已发送",
              cancelled: "已取消",
            }[String(item.status).toLowerCase()] || "状态待核对"}
          </summary>
          <Summary result={item} />
          {["draft", "approved"].includes(item.status) && (
            <button
              disabled={busy || !item.opportunity_id}
              onClick={() => promote(item)}
            >
              转销售报价草稿
            </button>
          )}
        </details>
      ))}
      <Pager data={request.data} onChange={setPage} />
    </div>
  );
}

export default function PresaleProjectLibrary() {
  const access = useRecords("capabilities", {});
  if (!access.data)
    return (
      <main className="project-library">
        <Feedback request={access} />
      </main>
    );
  if (!access.data.archive && !access.data.cost)
    return (
      <main className="project-library">
        <p>当前账号没有项目档案或成本查看权限。</p>
      </main>
    );
  return <LibraryWorkspace rights={access.data} />;
}

function LibraryWorkspace({ rights }) {
  const [suggestionId, setSuggestionId] = useState(
    () =>
      Number(new URLSearchParams(window.location.search).get("suggestion")) ||
      null,
  );
  const suggestion = useRecords(
    "suggestion",
    rights.price ? suggestionId : null,
  );
  const [tab, setTab] = useState(
    suggestionId && rights.price
      ? "cost"
      : rights.archive
        ? "library"
        : rights.price
          ? "cost"
          : "prices",
  );
  const [ticket, setTicket] = useState(
    () => new URLSearchParams(window.location.search).get("ticket_id") || "",
  );
  const [lines, setLines] = useState([]);
  const [margin, setMargin] = useState("");
  const [tax, setTax] = useState("");
  const [tier, setTier] = useState("standard");
  const [preview, setPreview] = useState(null);
  const [model, setModel] = useState(null);
  const [confirmed, setConfirmed] = useState(false);
  const [message, notify] = useState("");
  const [error, warn] = useState("");
  const [busy, setBusy] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const [requestId, setId] = useState(uuid);
  function reset() {
    setPreview(null);
    setConfirmed(false);
    warn("");
    notify("");
    setId(uuid());
  }
  function replace(rows) {
    reset();
    setLines(rows);
  }
  function navigate(key) {
    setTab(key);
    warn("");
    notify("");
  }
  const selected = new Set(lines.map((l) => l.bom?.id).filter(Boolean));
  const incomplete = lines.filter(
    (l) =>
      !l.name.trim() ||
      !l.unit.trim() ||
      !quantityOK(l.quantity) ||
      !lossOK(l) ||
      (l.source === "estimate"
        ? !(Number(l.price) > 0 && l.reason.trim())
        : !l.ref),
  ).length;
  function payload() {
    return {
      ticket_id: Number(ticket),
      ...(model
        ? {
            line_model: {
              ...model,
              history_token: preview?.line_model?.history_token,
            },
          }
        : {}),
      margin_pct: margin,
      tax_pct: tax,
      tier,
      items: lines.map((l) => ({
        name: l.name,
        unit: l.unit,
        quantity: l.quantity,
        ...lossFields(l),
        source: l.source,
        source_id: l.ref?.id,
        bom_item_id: l.bom?.id,
        unit_cost: l.source === "estimate" ? l.price : l.ref?.price,
        reason: l.reason,
        category: l.category,
      })),
    };
  }
  async function run(action) {
    setBusy(true);
    warn("");
    notify("");
    try {
      await action();
    } catch (e) {
      warn(explain(e));
    } finally {
      setBusy(false);
    }
  }
  function promote(item) {
    if (
      !window.confirm(
        "将 " +
          item.ticket_no +
          " 的 " +
          money(item.total) +
          " 含税报价写入商机 #" +
          item.opportunity_id +
          "，生成待审核销售草稿？",
      )
    )
      return;
    run(async () => {
      const res = await api.promote(item.id);
      notify("已生成销售报价草稿 " + res.quote_code + "，待审核。未对外发送。");
      setRefresh((r) => r + 1);
    });
  }
  return (
    <main className="project-library">
      <header className="pl-row pl-between">
        <div>
          <small className="pl-accent">售前工程 / 项目复用</small>
          <h1>历史项目与核价</h1>
          <a
            href={
              "/presales/lifecycle" +
              (ticket ? "?ticket_id=" + encodeURIComponent(ticket) : "")
            }
          >
            打开售前到交付 →
          </a>
        </div>
        <div className="pl-tabs">
          {[
            ...(rights.archive ? [["library", "历史项目", BookOpen]] : []),
            ...(rights.price
              ? [
                  ["cost", "核价清单 · " + lines.length, Calculator],
                  ["history", "核价记录", History],
                ]
              : []),
            ...(rights.cost ? [["prices", "价格查询", Calculator]] : []),
          ].map(([k, title, Icon]) => (
            <button
              key={k}
              disabled={busy}
              aria-pressed={tab === k}
              onClick={() => navigate(k)}
            >
              <Icon size={15} />
              {title}
            </button>
          ))}
        </div>
      </header>
      {suggestionId && tab === "cost" && (
        <div className="pl-card">
          <Feedback request={suggestion} />
          {suggestion.data &&
            (Number(ticket) !== suggestion.data.presale_ticket_id ? (
              <p className="pl-warn">原工单与所选工单不一致，无法带入。</p>
            ) : (
              <div className="pl-row pl-between">
                <span>
                  {suggestion.data.quotation_number} ·
                  仅带入名称、数量和单位，全部成本须另行核实。
                </span>
                <button
                  disabled={busy || !asArray(suggestion.data.items).length}
                  onClick={() => {
                    const rows = asArray(suggestion.data.items).map((item) => ({
                      ...makeRow(null),
                      name: item.name || "",
                      quantity: String(item.quantity ?? ""),
                      unit: item.unit || "项",
                      category: item.category || "服务",
                    }));
                    replace([...lines, ...rows]);
                    setTier(suggestion.data.quotation_type);
                    setSuggestionId(null);
                  }}
                >
                  带入待核价项
                </button>
              </div>
            ))}
        </div>
      )}
      {message && (
        <div className="pl-notice" role="status">
          {message}
        </div>
      )}
      {error && (
        <p className="pl-warning" role="alert">
          {error}
        </p>
      )}
      {tab === "prices" && <PriceLookup canPurchase={rights.purchase} />}
      {rights.archive && (
        <div hidden={tab !== "library"}>
          <Archive
            selected={selected}
            canCheckSamples={rights.line_history}
            canPrice={rights.price && rights.bom}
            canReadCost={rights.cost}
            onAdd={(rows) => {
              replace([...lines, ...rows.map(makeRow)]);
              setTab("cost");
            }}
          />
        </div>
      )}
      {rights.price && (tab === "cost" || tab === "history") && (
        <fieldset disabled={busy}>
          <Ticket
            ticket={ticket}
            setTicket={(value) => {
              reset();
              setTicket(value);
              setModel(null);
            }}
          />
          {tab === "history" ? (
            <HistoryList
              key={ticket}
              ticket={ticket}
              refresh={refresh}
              promote={promote}
              busy={busy}
            />
          ) : (
            <div className="pl-card">
              <div className="pl-row pl-between">
                <h2>未税成本清单</h2>
                <button
                  disabled={lines.length >= 200}
                  onClick={() => replace([...lines, makeRow(null)])}
                >
                  <Plus size={15} />
                  添加成本项
                </button>
              </div>
              <p>
                按人民币核算。用量可调整；采购价与标准价由原单读取，工程估算需记录依据。
              </p>
              {rights.bom && !lines.length && (
                <button onClick={() => navigate("library")}>
                  从历史项目带入 BOM
                </button>
              )}
              {lines.map((row, i) => (
                <Line
                  key={row.key}
                  row={row}
                  canPurchase={rights.purchase}
                  index={i}
                  edit={(change) =>
                    replace(
                      lines.map((l) => (l === row ? { ...l, ...change } : l)),
                    )
                  }
                  remove={() => replace(lines.filter((l) => l !== row))}
                />
              ))}
              <LineModelEditor
                ticket={ticket}
                history={rights.line_history}
                value={model}
                change={(next) => {
                  reset();
                  setModel(next);
                }}
              />
              <div className="pl-row pl-controls">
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
                  目标毛利率 %
                  <input
                    value={margin}
                    type="number"
                    min="0"
                    max="99.99"
                    step="0.01"
                    placeholder="必填"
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
                    min="0"
                    max="100"
                    step="0.01"
                    placeholder="必填"
                    onChange={(e) => {
                      reset();
                      setTax(e.target.value);
                    }}
                  />
                </label>
                <button
                  className="pl-primary"
                  disabled={
                    !ticket ||
                    !lines.length ||
                    lines.length > 200 ||
                    !!incomplete ||
                    (model && !model.scope_checked) ||
                    !margin ||
                    !tax ||
                    busy
                  }
                  onClick={() =>
                    run(async () => {
                      setPreview(null);
                      setConfirmed(false);
                      const body = payload();
                      if (body.line_model) delete body.line_model.history_token;
                      setPreview(await api.preview(body));
                    })
                  }
                >
                  计算报价
                </button>
              </div>
              {incomplete > 0 && (
                <p className="pl-warn">
                  有 {incomplete} 项的数量、单价或依据不完整。数量须大于 0
                  且最多 4 位小数。
                </p>
              )}
              <p>
                {model
                  ? "模型按整单目标毛利或客户限价计算，销售单价按分分配，尾差在单项费用中列明。"
                  : "按目标毛利反推销售单价，单价保留两位小数，四位成本单价向上取整。档位只区分方案，不自动加价。"}
              </p>
              {preview && (
                <>
                  <Summary result={preview} />
                  <label className="pl-row">
                    <input
                      type="checkbox"
                      checked={confirmed}
                      onChange={(e) => setConfirmed(e.target.checked)}
                    />
                    已核对工单、范围、成本依据及税率
                  </label>
                  <button
                    className="pl-primary"
                    disabled={!confirmed || busy}
                    onClick={() =>
                      run(async () => {
                        const saved = await api.save({
                          ...payload(),
                          confirmed: true,
                          request_id: requestId,
                        });
                        replace([]);
                        setModel(null);
                        setTab("history");
                        setRefresh((r) => r + 1);
                        notify(
                          "已保存 " +
                            saved.number +
                            "，展开记录可查看依据并转销售报价草稿。",
                        );
                      })
                    }
                  >
                    保存核价草稿
                  </button>
                </>
              )}
            </div>
          )}
        </fieldset>
      )}
    </main>
  );
}
