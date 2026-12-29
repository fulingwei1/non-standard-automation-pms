import { useCallback, useEffect, useState } from "react";
import api from "../../services/api";

const DECISION_LABEL = {
  FULL_REUSE: "完全复用",
  PARAM_TWEAK: "参数微调",
  CUSTOM_NEW: "全新定制",
};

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

export default function ModuleReuseBoard({ projectId }) {
  const [gate, setGate] = useState(null);
  const [usages, setUsages] = useState([]);
  const [reason, setReason] = useState("");
  const [bomId, setBomId] = useState("");
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const load = useCallback(async () => {
    if (!projectId) return;
    setLoading(true);
    setError("");
    setMessage("");
    try {
      const [gateRes, usageRes] = await Promise.all([
        api.get(`/ai-modules/reuse-gate/projects/${projectId}`),
        api.get("/ai-modules/usages", { params: { project_id: projectId, page: 1, page_size: 100 } }),
      ]);
      setGate(unwrap(gateRes.data));
      const usageBody = unwrap(usageRes.data);
      setUsages(usageBody?.items || []);
    } catch (e) {
      setGate(null);
      setUsages([]);
      setError(e?.response?.data?.detail?.message || e?.response?.data?.detail || e.message || "加载失败");
    } finally {
      setLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    load();
  }, [load]);

  async function submitOverride(e) {
    e.preventDefault();
    if (!projectId) return;
    const technical_reason = reason.trim();
    if (technical_reason.length < 10) {
      setError("技术原因说明至少 10 字");
      return;
    }
    setBusy("override");
    setError("");
    setMessage("");
    try {
      const body = { technical_reason };
      if (bomId.trim()) body.bom_id = Number(bomId);
      const { data } = await api.post(`/ai-modules/reuse-gate/projects/${projectId}/override`, body);
      setMessage(unwrap(data)?.status ? `已提交放行申请 · ${unwrap(data).status}` : "放行申请已提交");
      setReason("");
      await load();
    } catch (err) {
      setError(err?.response?.data?.detail || "提交放行失败");
    } finally {
      setBusy("");
    }
  }

  async function feedbackCandidate(usageId) {
    setBusy(`fb-${usageId}`);
    setError("");
    setMessage("");
    try {
      await api.post(`/ai-modules/usages/${usageId}/feedback-candidate`);
      setMessage(`用法 #${usageId} 已标记为候选反馈`);
    } catch (err) {
      setError(err?.response?.data?.detail || "标记失败");
    } finally {
      setBusy("");
    }
  }

  if (!projectId) {
    return <p className="text-sm text-muted-foreground">请输入项目 ID 后加载复用看板</p>;
  }

  const metrics = gate?.metrics;
  const settings = gate?.settings;
  const blocked = gate?.blocked;
  const thresholdStation = settings?.station_threshold_pct;
  const thresholdAmount = settings?.amount_threshold_pct;

  return (
    <div className="space-y-4">
      {loading && <p className="text-sm text-muted-foreground">加载中…</p>}
      {error && (
        <div className="rounded-md border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-700">
          {typeof error === "string" ? error : JSON.stringify(error)}
        </div>
      )}
      {message && (
        <div className="rounded-md border border-green-300 bg-green-50 px-3 py-2 text-sm text-green-800">
          {message}
        </div>
      )}

      {gate && (
        <div className="rounded-lg border p-4 space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-medium">项目 #{projectId} 复用门禁</span>
            {settings?.enabled ? (
              blocked ? (
                <span className="text-sm text-red-600 font-medium">已阻断 BOM 发布</span>
              ) : (
                <span className="text-sm text-green-700">未阻断</span>
              )
            ) : (
              <span className="text-sm text-muted-foreground">门禁未启用</span>
            )}
          </div>
          {metrics && (
            <div className="grid gap-2 md:grid-cols-2 text-sm">
              <div>
                工位复用率：<b>{formatPct(metrics.reuse_rate_station)}</b>
                {thresholdStation != null ? `（阈值 ${formatPct(thresholdStation)}）` : null}
              </div>
              <div>
                金额复用率：<b>{formatPct(metrics.reuse_rate_amount)}</b>
                {thresholdAmount != null ? `（阈值 ${formatPct(thresholdAmount)}）` : null}
              </div>
              <div>参考总成本：{formatMoney(metrics.total_cost)}</div>
              <div>全新定制工位数：{metrics.custom_new_count ?? 0}</div>
            </div>
          )}
          {gate.override && (
            <p className="text-xs text-muted-foreground">
              最近放行申请 #{gate.override.id} · {gate.override.status}
            </p>
          )}
        </div>
      )}

      {blocked && (
        <form className="rounded-lg border p-4 space-y-3" onSubmit={submitOverride}>
          <h4 className="font-medium text-sm">提交技术放行申请</h4>
          <label className="block text-sm">
            技术原因（≥10 字）
            <textarea
              className="mt-1 w-full border rounded px-2 py-1 text-sm min-h-[80px]"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              maxLength={2000}
            />
          </label>
          <label className="block text-sm">
            关联 BOM ID（可选）
            <input
              className="mt-1 border rounded px-2 py-1 text-sm"
              value={bomId}
              onChange={(e) => setBomId(e.target.value)}
            />
          </label>
          <button
            type="submit"
            className="rounded bg-primary text-primary-foreground px-3 py-1.5 text-sm disabled:opacity-50"
            disabled={busy === "override"}
          >
            {busy === "override" ? "提交中…" : "提交放行审批"}
          </button>
        </form>
      )}

      <div className="rounded-lg border overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-muted/50">
            <tr>
              <th className="px-3 py-2 text-left">工位</th>
              <th className="px-3 py-2 text-left">模块</th>
              <th className="px-3 py-2 text-left">决策</th>
              <th className="px-3 py-2 text-right">数量</th>
              <th className="px-3 py-2 text-left">操作</th>
            </tr>
          </thead>
          <tbody>
            {usages.map((u) => (
              <tr key={u.id} className="border-t">
                <td className="px-3 py-2">{u.station_code}</td>
                <td className="px-3 py-2">{u.module_id ? `#${u.module_id}` : "—"}</td>
                <td className="px-3 py-2">{DECISION_LABEL[u.decision] || u.decision}</td>
                <td className="px-3 py-2 text-right">{u.quantity ?? 1}</td>
                <td className="px-3 py-2">
                  {["CUSTOM_NEW", "PARAM_TWEAK"].includes((u.decision || "").toUpperCase()) ? (
                    <button
                      type="button"
                      className="text-primary underline text-xs disabled:opacity-50"
                      disabled={busy === `fb-${u.id}`}
                      onClick={() => feedbackCandidate(u.id)}
                    >
                      一键反哺候选池
                    </button>
                  ) : (
                    "—"
                  )}
                </td>
              </tr>
            ))}
            {!usages.length && !loading ? (
              <tr>
                <td colSpan={5} className="px-3 py-6 text-center text-muted-foreground">
                  该项目暂无模块用法记录
                </td>
              </tr>
            ) : null}
          </tbody>
        </table>
      </div>

      <button
        type="button"
        className="text-sm text-muted-foreground underline"
        onClick={load}
        disabled={loading}
      >
        刷新
      </button>
    </div>
  );
}