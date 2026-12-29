import { useState } from "react";
import { ModelResult } from "./LineModel";
import { materialRow, lossOK } from "./costRows";
import { Trash2, Search } from "lucide-react";
import {
  Feedback,
  money,
  Pager,
  sourceLabel,
  tierLabel,
  useRecords,
} from "./shared";
import { asArray } from "../../utils/safeArray";

function PricePicker({ row, onPick }) {
  const Row = onPick ? "button" : "div";
  const [keyword, setKeyword] = useState("");
  const [query, setQuery] = useState({ page: 1, keyword: "" });
  const request = useRecords("prices", {
    ...query,
    source: row.source,
    page_size: 5,
  });
  return (
    <div className="pl-picker">
      <form
        className="pl-row"
        onSubmit={(e) => {
          e.preventDefault();
          setQuery({ page: 1, keyword: keyword.trim() });
        }}
      >
        <input
          className="pl-grow"
          placeholder="名称、编码或规格"
          aria-label="检索价格"
          maxLength={100}
          value={keyword}
          onChange={(e) => setKeyword(e.target.value)}
        />
        <button>
          <Search size={14} /> 查价
        </button>
      </form>
      <Feedback request={request} />
      {(request.data?.items ?? []).map((p) => (
        <Row
          key={p.id}
          className={onPick ? "pl-choice" : "pl-record pl-row pl-between"}
          onClick={onPick ? () => onPick(p) : undefined}
        >
          <span>
            {p.name} {p.specification}
            <small>
              {p.reference} · {p.date}
            </small>
          </span>
          <b>
            {money(p.price)} / {p.unit}
          </b>
        </Row>
      ))}
      {asArray(request.data?.items).length === 0 && request.data && (
        <p>暂无匹配价格</p>
      )}
      <Pager
        data={request.data}
        onChange={(page) => setQuery({ ...query, page })}
      />
    </div>
  );
}

export function PriceLookup({ canPurchase }) {
  const [source, setSource] = useState("standard");
  return (
    <section className="pl-card">
      <h2>价格查询</h2>
      <p>只读查询已生效的标准成本。采购原单价格还需采购读取权限和项目范围。</p>
      {canPurchase && (
        <div className="pl-tabs">
          <button
            aria-pressed={source === "standard"}
            onClick={() => setSource("standard")}
          >
            标准成本
          </button>
          <button
            aria-pressed={source === "purchase"}
            onClick={() => setSource("purchase")}
          >
            历史采购
          </button>
        </div>
      )}
      <PricePicker key={source} row={{ source }} />
    </section>
  );
}

export function Line({
  row,
  edit,
  remove,
  index,
  canPurchase = false,
  canRemove = true,
}) {
  const { bom, source, ref } = row;
  const manual = source === "estimate";
  const [picking, setPicking] = useState(false);
  const price = manual ? row.price : ref?.price;
  const pending =
    row.price_status === "待询价" ||
    (row.kind === "material" &&
      source === "estimate" &&
      !(Number(row.price) > 0) &&
      !ref);
  return (
    <div className="pl-line">
      <div className="pl-row pl-between">
        <b>
          成本项 {index + 1}{" "}
          {pending && (
            <span className="pl-warn" style={{ marginLeft: 6 }}>
              待询价
            </span>
          )}
          {bom &&
            bom.number +
              " / " +
              bom.version +
              " · " +
              bom.code +
              " " +
              (bom.specification || "")}
        </b>
        <button
          aria-label={"移除成本项 " + (index + 1)}
          disabled={!canRemove}
          title={!canRemove ? "至少保留一项物料和一项人工" : "移除此项"}
          onClick={remove}
        >
          <Trash2 size={15} />
        </button>
      </div>
      {row.group && (
        <small>
          {row.group} · {row.selectionNote}
        </small>
      )}
      <div className="pl-fields">
        {!row.kind && !bom && manual && (
          <label>
            成本类别
            <select
              value={row.category}
              onChange={(e) =>
                edit({
                  category: e.target.value,
                  lossPercent: "",
                  lossReason: "",
                })
              }
            >
              {Array.from(
                new Set([
                  row.category,
                  "材料",
                  "人工",
                  "外协",
                  "制造费用",
                  "包装",
                  "服务",
                ]),
              )
                .filter(Boolean)
                .map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
            </select>
          </label>
        )}
        <label>
          名称
          <input
            value={row.name}
            maxLength={200}
            disabled={!!bom || !manual}
            placeholder={manual ? "如安装调试" : "请先选价"}
            onChange={(e) => edit({ name: e.target.value })}
          />
        </label>
        <label>
          数量
          <input
            type="number"
            step="0.0001"
            min="0.0001"
            max={row.kind === "material" ? "999999.9999" : "99999999.9999"}
            value={row.quantity}
            onChange={(e) => edit({ quantity: e.target.value })}
          />
        </label>
        <label>
          单位
          <input
            value={row.unit}
            maxLength={20}
            disabled={!!bom || !manual}
            onChange={(e) => edit({ unit: e.target.value })}
          />
        </label>
        <label>
          依据
          <select
            value={source}
            onChange={(e) => {
              const next = e.target.value;
              edit({
                source: next,
                ref: bom?.[next],
                price: "",
                reason: "",
                lossPercent: "",
                lossReason: "",
              });
              setPicking(!bom && next !== "estimate");
            }}
          >
            {Object.entries(sourceLabel)
              .filter(([k]) => {
                if (k === "purchase")
                  return canPurchase || row.source === "purchase";
                if (k === "rfq") return row.source === "rfq" || !!row.rfqId;
                return true;
              })
              .map(([k, label]) => (
                <option key={k} value={k}>
                  {label}
                </option>
              ))}
          </select>
        </label>
        <label>
          未税单位成本
          <input
            type="number"
            min="0.0001"
            step="0.0001"
            disabled={!manual}
            placeholder="待核价"
            value={price ?? ""}
            onChange={(e) => edit({ price: e.target.value })}
          />
        </label>
      </div>
      {materialRow(row) && (
        <>
          <div className="pl-row">
            <label>
              正常损耗率 %
              <input
                type="number"
                step="0.01"
                min="0"
                max="100"
                placeholder="0"
                value={row.lossPercent || ""}
                onChange={(e) => edit({ lossPercent: e.target.value })}
              />
            </label>
            {Number(row.lossPercent) > 0 ? (
              <label className="pl-grow">
                损耗依据
                <input
                  maxLength={300}
                  placeholder="如同规格线缆的裁切记录"
                  value={row.lossReason || ""}
                  onChange={(e) => edit({ lossReason: e.target.value })}
                />
              </label>
            ) : (
              <small>按净用量加计，数量或单价已含损耗时填 0。</small>
            )}
          </div>
          {!lossOK(row) && (
            <small className="pl-warn">
              损耗率为 0 至 100，最多两位小数。计提损耗请填写依据。
            </small>
          )}
        </>
      )}
      {manual && !bom && row.kind === "material" && (
        <label>
          型号与规格
          <input
            value={row.specification || ""}
            maxLength={200}
            placeholder="记录选型、关键参数或待确认项"
            onChange={(e) => edit({ specification: e.target.value })}
          />
        </label>
      )}
      {manual ? (
        <label>
          工程估算依据
          <input
            placeholder="如评审记录编号、工时测算或供应商询价依据"
            value={row.reason}
            maxLength={500}
            onChange={(e) => edit({ reason: e.target.value })}
          />
        </label>
      ) : (
        <div className="pl-row pl-between">
          {ref ? (
            <p>
              {ref.reference} {ref.date} {ref.specification}
              {ref.expiry && "有效至 " + ref.expiry}
            </p>
          ) : (
            <p className="pl-warn">
              {bom
                ? "没有完全匹配的单价，可切换工程估算并填写依据。"
                : "请选择价格来源。"}
            </p>
          )}
          {!bom && (
            <button onClick={() => setPicking((v) => !v)}>
              {picking ? "收起" : "选择来源"}
            </button>
          )}
        </div>
      )}
      {picking && !bom && !manual && (
        <PricePicker
          key={source}
          row={row}
          onPick={(p) => {
            edit({
              ref: p,
              specification: "",
              name: p.name,
              unit: p.unit,
              category: row.kind ? row.category : p.category || "材料",
              lossPercent: "",
              lossReason: "",
            });
            setPicking(false);
          }}
        />
      )}
    </div>
  );
}

export function Summary({ result }) {
  return (
    <div className="pl-summary">
      <b>
        {result.ticket_no} · {tierLabel[result.tier]} ·{" "}
        {result.opportunity_id
          ? "商机 #" + result.opportunity_id
          : "尚未关联商机"}
      </b>
      <div className="pl-metrics">
        <div>
          <small>未税成本</small>
          <strong>{money(result.cost_total)}</strong>
        </div>
        <div>
          <small>未税销售额</small>
          <strong>{money(result.subtotal)}</strong>
        </div>
        <div>
          <small>毛利率</small>
          <strong>{result.gross_margin}%</strong>
        </div>
        <div>
          <small>毛利</small>
          <strong>{money(result.profit)}</strong>
        </div>
        <div>
          <small>税额 · {result.tax_pct}%</small>
          <strong>{money(result.tax)}</strong>
        </div>
        <div>
          <small>含税报价</small>
          <strong className="pl-accent">{money(result.total)}</strong>
        </div>
      </div>
      {result.line_model && <ModelResult model={result.line_model} />}
      {asArray(result.items).map((line, i) => (
        <div key={i} className="pl-record">
          <div className="pl-row pl-between">
            <b>
              {line.name} × {line.quantity} {line.unit}
            </b>
            <span>
              成本 {money(line.cost_total)} 未税售价 {money(line.total_price)}
            </span>
          </div>
          <small>
            {sourceLabel[line.evidence.source]} · {line.evidence.reference}
            {" · "}
            {line.evidence.date} {line.evidence.bom_no}{" "}
            {line.evidence.bom_version} 单价 {money(line.unit_cost)}
          </small>
        </div>
      ))}
    </div>
  );
}
