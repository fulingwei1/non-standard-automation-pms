import { useCallback, useEffect, useState } from "react";
import api from "../../services/api";
import { Confirm } from "../../pages/PresaleLifecycle/common";

const CATEGORIES = ["机械", "电气", "视觉", "PLC", "上位机", "测试"];

const DECISIONS = [
  { value: "FULL_REUSE", label: "完全复用" },
  { value: "PARAM_TWEAK", label: "参数微调" },
  { value: "CUSTOM_NEW", label: "全新定制" },
];

const DECISION_LABEL = Object.fromEntries(DECISIONS.map((d) => [d.value, d.label]));

function unwrap(data) {
  return data?.data || data;
}

function formatPct(v) {
  const n = Number(v);
  if (Number.isNaN(n)) return "—";
  return `${n.toFixed(2)}%`;
}

function formatMoney(v) {
  const n = Number(v);
  if (Number.isNaN(n)) return "—";
  return n.toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

export default function ModuleConfiguratorPanel({ flowId, canEdit }) {
  const [keyword, setKeyword] = useState("");
  const [category, setCategory] = useState("");
  const [modules, setModules] = useState([]);
  const [modLoading, setModLoading] = useState(false);
  const [picked, setPicked] = useState(null);
  const [stationCode, setStationCode] = useState("");
  const [decision, setDecision] = useState("FULL_REUSE");
  const [quantity, setQuantity] = useState("1");
  const [nonreuseReason, setNonreuseReason] = useState("");
  const [riskAck, setRiskAck] = useState(false);
  const [selections, setSelections] = useState([]);
  const [summary, setSummary] = useState(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");

  const refreshSelections = useCallback(async () => {
    if (!flowId) return;
    try {
      const { data } = await api.get(
        `/ai-modules/configurator/flows/${flowId}/selections`,
      );
      const body = unwrap(data);
      setSelections(body?.items || []);
    } catch (_e) {
      setSelections([]);
    }
  }, [flowId]);

  const refreshSummary = useCallback(async () => {
    if (!flowId) return;
    try {
      const { data } = await api.get(
        `/ai-modules/configurator/flows/${flowId}/summary`,
      );
      setSummary(unwrap(data));
    } catch (_e) {
      setSummary(null);
    }
  }, [flowId]);

  const loadModules = useCallback(async () => {
    setModLoading(true);
    setError("");
    try {
      const params = { page: 1, page_size: 30 };
      if (keyword.trim()) params.keyword = keyword.trim();
      if (category) params.category = category;
      const { data } = await api.get("/ai-modules/configurator/modules", { params });
      const body = unwrap(data);
      setModules(body?.items || []);
    } catch (e) {
      setModules([]);
      setError(e?.response?.data?.detail?.message || e?.response?.data?.detail || "模块检索失败");
    } finally {
      setModLoading(false);
    }
  }, [keyword, category]);

  useEffect(() => {
    refreshSelections();
    refreshSummary();
  }, [refreshSelections, refreshSummary]);

  function pick(mod) {
    setPicked(mod);
    setRiskAck(false);
    setError("");
  }

  async function addSelection() {
    if (!canEdit || !picked) return;
    const station = stationCode.trim();
    if (!station) {
      setError("请填写工位编码");
      return;
    }
    const qty = Number(quantity);
    if (!(qty > 0)) {
      setError("数量须大于 0");
      return;
    }
    if (decision === "CUSTOM_NEW" && nonreuseReason.trim().length < 2) {
      setError("全新定制须填写不复用理由");
      return;
    }
    if (picked.high_risk && !riskAck) {
      setError("高风险模块须勾选风险确认");
      return;
    }
    const body = {
      station_code: station,
      decision,
      quantity: qty,
    };
    if (decision !== "CUSTOM_NEW") {
      body.module_id = picked.id;
      body.module_version_id = picked.published_version_id;
      if (picked.high_risk) body.risk_ack_json = { acknowledged: true };
    } else {
      body.nonreuse_reason = nonreuseReason.trim();
      if (picked.id) {
        body.module_id = picked.id;
        body.module_version_id = picked.published_version_id;
      }
    }
    setBusy("add");
    setError("");
    try {
      await api.post(`/ai-modules/configurator/flows/${flowId}/selections`, body);
      setStationCode("");
      setPicked(null);
      setRiskAck(false);
      await refreshSelections();
      await refreshSummary();
    } catch (e) {
      const detail = e?.response?.data?.detail;
      setError(
        typeof detail === "object"
          ? detail.message || JSON.stringify(detail)
          : detail || "保存选型失败",
      );
    } finally {
      setBusy("");
    }
  }

  async function removeRow(usageId) {
    if (!canEdit) return;
    setBusy(`del-${usageId}`);
    setError("");
    try {
      await api.delete(`/ai-modules/configurator/selections/${usageId}`);
      await refreshSelections();
      await refreshSummary();
    } catch (e) {
      setError(e?.response?.data?.detail || "删除失败");
    } finally {
      setBusy("");
    }
  }

  async function freezeBaseline() {
    if (!canEdit) return;
    if (!window.confirm("冻结后不可再改选型，确认冻结售前选型基线？")) return;
    setBusy("freeze");
    setError("");
    try {
      await api.post(`/ai-modules/configurator/flows/${flowId}/freeze-baseline`);
      await refreshSelections();
      await refreshSummary();
    } catch (e) {
      setError(e?.response?.data?.detail || "冻结失败");
    } finally {
      setBusy("");
    }
  }

  const frozen = selections.some((r) => r.status === "BASELINE_FROZEN");

  return (
    <section className="pl-card sl-fold" style={{ marginTop: 16 }}>
      <h3>标准模块配置器</h3>
      <p className="sl-note">
        按工位从已发布模块库选型，统计复用率与参考成本；冻结基线后随项目交接带入。
      </p>
      {error && (
        <p className="pl-warn" role="alert">
          {error}
        </p>
      )}

      <div className="sl-search pl-row">
        <label>
          关键词
          <input
            value={keyword}
            onChange={(e) => setKeyword(e.target.value)}
            placeholder="名称 / 编码"
            disabled={!canEdit}
          />
        </label>
        <label>
          分类
          <select value={category} onChange={(e) => setCategory(e.target.value)} disabled={!canEdit}>
            <option value="">全部</option>
            {CATEGORIES.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        </label>
        <button type="button" onClick={loadModules} disabled={modLoading}>
          {modLoading ? "检索中…" : "检索模块"}
        </button>
      </div>

      {modules.length > 0 && (
        <div className="sl-note">
          <b>可发布模块 {modules.length}</b>
          {modules.map((m) => (
            <button
              key={m.id}
              type="button"
              className={picked?.id === m.id ? "sl-option" : "pl-row"}
              style={{ display: "block", width: "100%", textAlign: "left", margin: "6px 0" }}
              onClick={() => pick(m)}
              disabled={!canEdit}
            >
              <b>{m.module_name}</b> · {m.module_code} · {m.category}
              {m.high_risk ? (
                <span className="pl-warn" style={{ marginLeft: 8 }}>
                  高风险
                </span>
              ) : null}
              <small>
                {" "}
                · 参考 {formatMoney(m.ref_cost)} · {m.version_label}
              </small>
            </button>
          ))}
        </div>
      )}

      {picked && canEdit && (
        <div className="sl-pairs">
          <label>
            目标工位编码
            <input
              value={stationCode}
              onChange={(e) => setStationCode(e.target.value)}
              maxLength={40}
              placeholder="如 ST01"
            />
          </label>
          <label>
            复用决策
            <select value={decision} onChange={(e) => setDecision(e.target.value)}>
              {DECISIONS.map((d) => (
                <option key={d.value} value={d.value}>
                  {d.label}
                </option>
              ))}
            </select>
          </label>
          <label>
            数量
            <input
              type="number"
              min="0.01"
              step="0.01"
              value={quantity}
              onChange={(e) => setQuantity(e.target.value)}
            />
          </label>
          {decision === "CUSTOM_NEW" && (
            <label>
              新造理由
              <input
                value={nonreuseReason}
                onChange={(e) => setNonreuseReason(e.target.value)}
                maxLength={500}
              />
            </label>
          )}
          {picked.high_risk && decision !== "CUSTOM_NEW" && (
            <Confirm
              checked={riskAck}
              onChange={setRiskAck}
              label="已阅读并确认该模块高风险条件，仍可承担选用后果"
            />
          )}
          <div className="sl-actions">
            <button type="button" className="pl-primary" disabled={busy === "add"} onClick={addSelection}>
              加入工位选型
            </button>
            <button type="button" onClick={() => setPicked(null)}>
              取消
            </button>
          </div>
        </div>
      )}

      <h4>当前选型</h4>
      {selections.length === 0 ? (
        <p className="sl-note">暂无工位选型记录</p>
      ) : (
        <table className="pl-record" style={{ width: "100%", fontSize: 14 }}>
          <thead>
            <tr>
              <th align="left">工位</th>
              <th align="left">模块</th>
              <th align="left">决策</th>
              <th align="right">数量</th>
              <th align="left">状态</th>
              {canEdit && <th align="left">操作</th>}
            </tr>
          </thead>
          <tbody>
            {selections.map((row) => (
              <tr key={row.id}>
                <td>{row.station_code}</td>
                <td>
                  {row.module_id ? `#${row.module_id}` : "—"}
                  {row.snapshot_json?.module_name ? ` · ${row.snapshot_json.module_name}` : ""}
                </td>
                <td>{DECISION_LABEL[row.decision] || row.decision}</td>
                <td align="right">{row.quantity ?? 1}</td>
                <td>{row.status}</td>
                {canEdit && (
                  <td>
                    <button
                      type="button"
                      disabled={frozen || busy === `del-${row.id}`}
                      onClick={() => removeRow(row.id)}
                    >
                      移除
                    </button>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {summary && (
        <div className="sl-note">
          <b>汇总</b>
          <p>
            工位复用率 {formatPct(summary.reuse_rate_station)} · 金额复用率{" "}
            {formatPct(summary.reuse_rate_amount)} · 参考总成本 {formatMoney(summary.total_cost)} ·
            最长交期 {summary.max_lead_days ?? 0} 天 · 待询价 {summary.pending_quote_count ?? 0} 项
          </p>
        </div>
      )}

      {canEdit && (
        <div className="sl-actions">
          <button
            type="button"
            className="pl-primary"
            disabled={frozen || busy === "freeze" || !selections.length}
            onClick={freezeBaseline}
          >
            {frozen ? "基线已冻结" : busy === "freeze" ? "冻结中…" : "冻结选型基线"}
          </button>
        </div>
      )}
    </section>
  );
}