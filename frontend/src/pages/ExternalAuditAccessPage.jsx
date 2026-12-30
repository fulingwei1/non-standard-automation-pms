import { useCallback, useEffect, useMemo, useState } from "react";
import { PageHeader } from "../components/layout";
import AuditWatermarkOverlay from "../components/audit/AuditWatermarkOverlay";
import { externalAuditApi } from "../services/api/externalAudit";

const SCOPE_OPTIONS = [
  { code: "revenue", label: "收入确认" },
  { code: "inventory", label: "存货核查" },
  { code: "voucher", label: "凭证查阅" },
  { code: "workpaper", label: "底稿中心" },
  { code: "ai_evidence", label: "AI 证据" },
  { code: "rd_compliance", label: "研发合规" },
];

const EMPTY_FORM = {
  org_name: "",
  intermediary_type: "CPA",
  visitor_name: "",
  visitor_email: "",
  scopes: ["revenue", "voucher"],
  mask_level: "STANDARD",
  days_valid: 30,
  watermark_template: "{org} | {visitor} | {date} | {grant_no}",
  remark: "",
};

function parseScopes(scopesJson) {
  try {
    const parsed = JSON.parse(scopesJson || "[]");
    return Array.isArray(parsed) ? parsed.join(", ") : "";
  } catch {
    return "";
  }
}

export default function ExternalAuditAccessPage() {
  const [dashboard, setDashboard] = useState(null);
  const [grants, setGrants] = useState([]);
  const [logs, setLogs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [message, setMessage] = useState("");
  const [showIssue, setShowIssue] = useState(false);
  const [form, setForm] = useState(EMPTY_FORM);
  const [issuedToken, setIssuedToken] = useState(null);
  const [logFilters, setLogFilters] = useState({ action: "", blocked: "" });

  const watermarkText = useMemo(() => {
    const today = new Date().toISOString().slice(0, 10);
    return `预览水印 | 外部审计 | ${today}`;
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const params = { page: 1, page_size: 50 };
      if (logFilters.action) params.action = logFilters.action;
      if (logFilters.blocked !== "") params.blocked = logFilters.blocked === "true";
      const [dashRes, grantsRes, logsRes] = await Promise.all([
        externalAuditApi.getDashboard(),
        externalAuditApi.listGrants({ page: 1, page_size: 50 }),
        externalAuditApi.listAccessLogs(params),
      ]);
      setDashboard(dashRes?.data || dashRes || null);
      setGrants(grantsRes?.items || grantsRes?.data?.items || []);
      setLogs(logsRes?.items || logsRes?.data?.items || []);
    } catch (err) {
      console.error("Failed to load external audit page:", err);
      setError(err?.message || "加载失败");
    } finally {
      setLoading(false);
    }
  }, [logFilters.action, logFilters.blocked]);

  useEffect(() => {
    load();
  }, [load]);

  const toggleScope = (code) => {
    setForm((prev) => {
      const exists = prev.scopes.includes(code);
      return {
        ...prev,
        scopes: exists ? prev.scopes.filter((s) => s !== code) : [...prev.scopes, code],
      };
    });
  };

  const handleIssue = async (event) => {
    event.preventDefault();
    setMessage("");
    setError(null);
    try {
      const res = await externalAuditApi.issueGrant({
        ...form,
        days_valid: Number(form.days_valid) || 30,
      });
      const payload = res?.data || res;
      setIssuedToken(payload?.raw_token || null);
      setShowIssue(false);
      setForm(EMPTY_FORM);
      setMessage("授权已签发，请立即保存令牌（仅显示一次）");
      await load();
    } catch (err) {
      setError(err?.message || "签发失败");
    }
  };

  const handleExtend = async (id) => {
    try {
      await externalAuditApi.extendGrant(id, { extra_days: 30 });
      setMessage("已延长 30 天");
      await load();
    } catch (err) {
      setError(err?.message || "延长失败");
    }
  };

  const handleRevoke = async (id) => {
    try {
      await externalAuditApi.revokeGrant(id, { reason: "管理员立即吊销" });
      setMessage("授权已吊销");
      await load();
    } catch (err) {
      setError(err?.message || "吊销失败");
    }
  };

  const handleExportLogs = async () => {
    try {
      const params = {};
      if (logFilters.action) params.action = logFilters.action;
      if (logFilters.blocked !== "") params.blocked = logFilters.blocked === "true";
      const blobRes = await externalAuditApi.exportAccessLogs(params);
      const blob = blobRes?.data || blobRes;
      const url = window.URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "external_audit_access_logs.csv";
      anchor.click();
      window.URL.revokeObjectURL(url);
      setMessage("日志 CSV 已导出");
    } catch (err) {
      setError(err?.message || "导出失败");
    }
  };

  return (
    <div className="relative space-y-6" data-testid="external-audit-access-page">
      <AuditWatermarkOverlay text={watermarkText} />

      <PageHeader
        title="外部审计访问授权"
        description="为券商/会计师/律师签发只读审计授权，并管理动态水印与脱敏导出台账"
      />

      {error ? (
        <div className="rounded border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      ) : null}
      {message ? (
        <div className="rounded border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">
          {message}
        </div>
      ) : null}

      {issuedToken ? (
        <div
          className="rounded border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900"
          data-testid="issued-token-banner"
        >
          <div className="font-medium">请妥善保存以下令牌（仅显示一次）</div>
          <code className="mt-2 block break-all rounded bg-white px-2 py-1">{issuedToken}</code>
          <button
            type="button"
            className="mt-2 text-xs underline"
            onClick={() => setIssuedToken(null)}
          >
            我已保存，关闭提示
          </button>
        </div>
      ) : null}

      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        {[
          { label: "生效中授权", value: dashboard?.active_grants ?? "-" },
          { label: "近7天访问", value: dashboard?.access_last_7d ?? "-" },
          { label: "近7天导出", value: dashboard?.exports_last_7d ?? "-" },
          { label: "近7天拦截", value: dashboard?.blocked_last_7d ?? "-" },
          { label: "7天内到期", value: dashboard?.expiring_within_7d ?? "-" },
        ].map((card) => (
          <div key={card.label} className="rounded border border-slate-200 bg-white px-4 py-3">
            <div className="text-xs text-slate-500">{card.label}</div>
            <div className="mt-1 text-2xl font-semibold text-slate-900">{card.value}</div>
          </div>
        ))}
      </section>

      <section className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-lg font-semibold">授权管理</h2>
          <button
            type="button"
            className="rounded bg-slate-900 px-3 py-2 text-sm text-white"
            onClick={() => setShowIssue(true)}
            data-testid="issue-grant-btn"
          >
            签发新授权
          </button>
        </div>

        {loading ? (
          <div className="text-sm text-slate-500">加载中…</div>
        ) : (
          <div className="overflow-x-auto rounded border border-slate-200">
            <table className="min-w-full text-left text-sm">
              <thead className="bg-slate-50 text-slate-600">
                <tr>
                  <th className="px-3 py-2">授权编号</th>
                  <th className="px-3 py-2">机构</th>
                  <th className="px-3 py-2">类型</th>
                  <th className="px-3 py-2">访客</th>
                  <th className="px-3 py-2">范围</th>
                  <th className="px-3 py-2">脱敏</th>
                  <th className="px-3 py-2">状态</th>
                  <th className="px-3 py-2">到期</th>
                  <th className="px-3 py-2">操作</th>
                </tr>
              </thead>
              <tbody>
                {grants.map((g) => (
                  <tr key={g.id} className="border-t border-slate-100">
                    <td className="px-3 py-2 font-mono text-xs">{g.grant_no}</td>
                    <td className="px-3 py-2">{g.org_name}</td>
                    <td className="px-3 py-2">{g.intermediary_type}</td>
                    <td className="px-3 py-2">
                      {g.visitor_name}
                      <div className="text-xs text-slate-500">{g.visitor_email}</div>
                    </td>
                    <td className="px-3 py-2 text-xs">{parseScopes(g.scopes_json)}</td>
                    <td className="px-3 py-2">{g.mask_level}</td>
                    <td className="px-3 py-2">{g.status}</td>
                    <td className="px-3 py-2 text-xs">
                      {g.expires_at ? String(g.expires_at).slice(0, 19) : "-"}
                    </td>
                    <td className="px-3 py-2 space-x-2 whitespace-nowrap">
                      <button
                        type="button"
                        className="text-xs text-blue-700 underline"
                        onClick={() => handleExtend(g.id)}
                        disabled={g.status === "REVOKED"}
                      >
                        延长
                      </button>
                      <button
                        type="button"
                        className="text-xs text-red-700 underline"
                        onClick={() => handleRevoke(g.id)}
                        disabled={g.status === "REVOKED"}
                      >
                        吊销
                      </button>
                    </td>
                  </tr>
                ))}
                {!grants.length ? (
                  <tr>
                    <td className="px-3 py-6 text-center text-slate-500" colSpan={9}>
                      暂无外部授权
                    </td>
                  </tr>
                ) : null}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-lg font-semibold">审计访问与导出日志</h2>
          <div className="flex flex-wrap items-center gap-2">
            <select
              className="rounded border border-slate-300 px-2 py-1 text-sm"
              value={logFilters.action}
              onChange={(e) => setLogFilters((p) => ({ ...p, action: e.target.value }))}
            >
              <option value="">全部动作</option>
              <option value="VIEW">VIEW</option>
              <option value="EXPORT">EXPORT</option>
              <option value="WRITE_BLOCKED">WRITE_BLOCKED</option>
              <option value="SCOPE_BLOCKED">SCOPE_BLOCKED</option>
              <option value="AUTH_BLOCKED">AUTH_BLOCKED</option>
            </select>
            <select
              className="rounded border border-slate-300 px-2 py-1 text-sm"
              value={logFilters.blocked}
              onChange={(e) => setLogFilters((p) => ({ ...p, blocked: e.target.value }))}
            >
              <option value="">拦截状态</option>
              <option value="true">已拦截</option>
              <option value="false">未拦截</option>
            </select>
            <button
              type="button"
              className="rounded border border-slate-300 px-3 py-1 text-sm"
              onClick={handleExportLogs}
            >
              导出 CSV
            </button>
          </div>
        </div>
        <div className="overflow-x-auto rounded border border-slate-200">
          <table className="min-w-full text-left text-sm">
            <thead className="bg-slate-50 text-slate-600">
              <tr>
                <th className="px-3 py-2">时间</th>
                <th className="px-3 py-2">机构</th>
                <th className="px-3 py-2">访客</th>
                <th className="px-3 py-2">动作</th>
                <th className="px-3 py-2">路径</th>
                <th className="px-3 py-2">拦截</th>
              </tr>
            </thead>
            <tbody>
              {logs.map((log) => (
                <tr key={log.id} className="border-t border-slate-100">
                  <td className="px-3 py-2 text-xs">
                    {log.created_at ? String(log.created_at).slice(0, 19) : "-"}
                  </td>
                  <td className="px-3 py-2">{log.org_name || "-"}</td>
                  <td className="px-3 py-2">{log.visitor_name || "-"}</td>
                  <td className="px-3 py-2">{log.action}</td>
                  <td className="px-3 py-2 text-xs">{log.target_path || "-"}</td>
                  <td className="px-3 py-2">{log.blocked ? "是" : "否"}</td>
                </tr>
              ))}
              {!logs.length ? (
                <tr>
                  <td className="px-3 py-6 text-center text-slate-500" colSpan={6}>
                    暂无访问日志
                  </td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </div>
      </section>

      {showIssue ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <form
            className="max-h-[90vh] w-full max-w-xl overflow-y-auto rounded bg-white p-5 shadow-lg"
            onSubmit={handleIssue}
            data-testid="issue-grant-dialog"
          >
            <h3 className="text-lg font-semibold">签发外部只读授权</h3>
            <div className="mt-4 space-y-3">
              <label className="block text-sm">
                机构名称
                <input
                  required
                  className="mt-1 w-full rounded border border-slate-300 px-2 py-1"
                  value={form.org_name}
                  onChange={(e) => setForm((p) => ({ ...p, org_name: e.target.value }))}
                />
              </label>
              <label className="block text-sm">
                中介类型
                <select
                  className="mt-1 w-full rounded border border-slate-300 px-2 py-1"
                  value={form.intermediary_type}
                  onChange={(e) =>
                    setForm((p) => ({ ...p, intermediary_type: e.target.value }))
                  }
                >
                  <option value="BROKER">券商 BROKER</option>
                  <option value="CPA">会计师 CPA</option>
                  <option value="LAWYER">律师 LAWYER</option>
                  <option value="OTHER">其他 OTHER</option>
                </select>
              </label>
              <label className="block text-sm">
                访客姓名
                <input
                  required
                  className="mt-1 w-full rounded border border-slate-300 px-2 py-1"
                  value={form.visitor_name}
                  onChange={(e) => setForm((p) => ({ ...p, visitor_name: e.target.value }))}
                />
              </label>
              <label className="block text-sm">
                访客邮箱
                <input
                  required
                  type="email"
                  className="mt-1 w-full rounded border border-slate-300 px-2 py-1"
                  value={form.visitor_email}
                  onChange={(e) => setForm((p) => ({ ...p, visitor_email: e.target.value }))}
                />
              </label>
              <div className="text-sm">
                <div className="mb-1">核查范围</div>
                <div className="flex flex-wrap gap-2">
                  {SCOPE_OPTIONS.map((opt) => (
                    <label key={opt.code} className="inline-flex items-center gap-1 text-xs">
                      <input
                        type="checkbox"
                        checked={form.scopes.includes(opt.code)}
                        onChange={() => toggleScope(opt.code)}
                      />
                      {opt.label}
                    </label>
                  ))}
                </div>
              </div>
              <label className="block text-sm">
                脱敏级别
                <select
                  className="mt-1 w-full rounded border border-slate-300 px-2 py-1"
                  value={form.mask_level}
                  onChange={(e) => setForm((p) => ({ ...p, mask_level: e.target.value }))}
                >
                  <option value="STANDARD">STANDARD</option>
                  <option value="STRICT">STRICT</option>
                  <option value="NONE">NONE</option>
                </select>
              </label>
              <label className="block text-sm">
                有效天数
                <input
                  type="number"
                  min={1}
                  max={365}
                  className="mt-1 w-full rounded border border-slate-300 px-2 py-1"
                  value={form.days_valid}
                  onChange={(e) => setForm((p) => ({ ...p, days_valid: e.target.value }))}
                />
              </label>
            </div>
            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                className="rounded border border-slate-300 px-3 py-2 text-sm"
                onClick={() => setShowIssue(false)}
              >
                取消
              </button>
              <button
                type="submit"
                className="rounded bg-slate-900 px-3 py-2 text-sm text-white"
                disabled={!form.scopes.length}
              >
                签发
              </button>
            </div>
          </form>
        </div>
      ) : null}
    </div>
  );
}
