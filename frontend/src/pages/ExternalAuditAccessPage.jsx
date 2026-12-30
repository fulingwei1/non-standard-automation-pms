import { useCallback, useEffect, useMemo, useState } from "react";
import { PageHeader } from "../components/layout";
import AuditWatermarkOverlay from "../components/audit/AuditWatermarkOverlay";
import { externalAuditApi } from "../services/api/externalAudit";
import ExternalAuditIssueDialog from "./ExternalAuditIssueDialog";

// 复用的主题样式，随浅色/深色模式切换
const PRIMARY_BTN_CLASS =
  "rounded bg-primary px-3 py-2 text-sm text-primary-foreground hover:bg-primary/90";
const FILTER_CLASS =
  "form-control-theme rounded border border-slate-200 bg-white px-2 py-1 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100";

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

/** 兼容 Axios ResponseModel 信封：formatted / data.data / data */
function unwrapApiPayload(response) {
  return response?.formatted ?? response?.data?.data ?? response?.data ?? response ?? null;
}

function extractIssuedToken(response) {
  const payload = unwrapApiPayload(response);
  return (
    payload?.raw_token ||
    payload?.data?.raw_token ||
    response?.formatted?.raw_token ||
    response?.data?.data?.raw_token ||
    null
  );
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
  const [issuedGrantNo, setIssuedGrantNo] = useState(null);
  const [copyHint, setCopyHint] = useState("");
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
      setDashboard(unwrapApiPayload(dashRes));
      const grantPayload = unwrapApiPayload(grantsRes);
      const logPayload = unwrapApiPayload(logsRes);
      setGrants(grantPayload?.items || grantsRes?.items || []);
      setLogs(logPayload?.items || logsRes?.items || []);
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

  const handleCopyToken = async () => {
    if (!issuedToken) return;
    try {
      if (navigator?.clipboard?.writeText) {
        await navigator.clipboard.writeText(issuedToken);
      } else {
        const area = document.createElement("textarea");
        area.value = issuedToken;
        document.body.appendChild(area);
        area.select();
        document.execCommand("copy");
        document.body.removeChild(area);
      }
      setCopyHint("已复制到剪贴板");
    } catch (err) {
      console.error("Copy token failed:", err);
      setCopyHint("复制失败，请手动选中复制");
    }
  };

  const handleIssue = async (event) => {
    event.preventDefault();
    setMessage("");
    setError(null);
    setCopyHint("");
    try {
      const res = await externalAuditApi.issueGrant({
        ...form,
        days_valid: Number(form.days_valid) || 30,
      });
      const payload = unwrapApiPayload(res);
      const token = extractIssuedToken(res);
      if (!token) {
        setError("授权已创建，但未返回一次性令牌，请检查接口响应");
        await load();
        return;
      }
      setIssuedToken(token);
      setIssuedGrantNo(payload?.grant?.grant_no || payload?.grant_no || null);
      setShowIssue(false);
      setForm(EMPTY_FORM);
      setMessage("授权已签发。明文令牌仅展示一次，请立即复制并交给访客。");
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
        <div className="status-danger rounded px-4 py-3 text-sm">
          {error}
        </div>
      ) : null}
      {message ? (
        <div className="status-success rounded px-4 py-3 text-sm">
          {message}
        </div>
      ) : null}

      {issuedToken ? (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
          data-testid="issued-token-dialog"
          role="dialog"
          aria-modal="true"
          aria-labelledby="issued-token-title"
        >
          <div className="w-full max-w-lg rounded border border-border bg-card p-5 text-foreground shadow-lg">
            <h3 id="issued-token-title" className="text-lg font-semibold text-foreground">
              一次性访问令牌
            </h3>
            <p className="status-warning mt-3 rounded px-3 py-2 text-sm" data-testid="issued-token-warning">
              该明文令牌仅展示一次，关闭后无法再次查看。请立即复制并妥善交给会计师/券商访客。
            </p>
            {issuedGrantNo ? (
              <div className="mt-3 text-xs text-muted-foreground">
                授权编号：<span className="font-mono">{issuedGrantNo}</span>
              </div>
            ) : null}
            <code
              className="mt-3 block break-all rounded border border-border bg-surface-200 px-3 py-2 text-sm text-foreground"
              data-testid="issued-token-value"
            >
              {issuedToken}
            </code>
            {copyHint ? (
              <div className="mt-2 text-xs text-[var(--status-success-fg)]" data-testid="issued-token-copy-hint">
                {copyHint}
              </div>
            ) : null}
            <div className="mt-4 flex flex-wrap justify-end gap-2">
              <button
                type="button"
                className={PRIMARY_BTN_CLASS}
                data-testid="copy-issued-token-btn"
                onClick={handleCopyToken}
              >
                一键复制令牌
              </button>
              <button
                type="button"
                className="rounded border border-border px-3 py-2 text-sm text-foreground hover:bg-surface-200"
                data-testid="dismiss-issued-token-btn"
                onClick={() => {
                  setIssuedToken(null);
                  setIssuedGrantNo(null);
                  setCopyHint("");
                }}
              >
                我已保存，关闭
              </button>
            </div>
          </div>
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
          <div key={card.label} className="rounded border border-border bg-card px-4 py-3">
            <div className="text-xs text-muted-foreground">{card.label}</div>
            <div className="mt-1 text-2xl font-semibold text-foreground">{card.value}</div>
          </div>
        ))}
      </section>

      <section className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-lg font-semibold text-foreground">授权管理</h2>
          <button
            type="button"
            className={PRIMARY_BTN_CLASS}
            onClick={() => setShowIssue(true)}
            data-testid="issue-grant-btn"
          >
            签发新授权
          </button>
        </div>

        {loading ? (
          <div className="text-sm text-muted-foreground">加载中…</div>
        ) : (
          <div className="overflow-x-auto rounded border border-border bg-card text-foreground">
            <table className="min-w-full text-left text-sm">
              <thead className="bg-surface-200 text-muted-foreground">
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
                  <tr key={g.id} className="border-t border-border">
                    <td className="px-3 py-2 font-mono text-xs">{g.grant_no}</td>
                    <td className="px-3 py-2">{g.org_name}</td>
                    <td className="px-3 py-2">{g.intermediary_type}</td>
                    <td className="px-3 py-2">
                      {g.visitor_name}
                      <div className="text-xs text-muted-foreground">{g.visitor_email}</div>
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
                        className="text-xs text-primary underline"
                        onClick={() => handleExtend(g.id)}
                        disabled={g.status === "REVOKED"}
                      >
                        延长
                      </button>
                      <button
                        type="button"
                        className="text-xs text-[var(--status-danger-fg)] underline"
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
                    <td className="px-3 py-6 text-center text-muted-foreground" colSpan={9}>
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
          <h2 className="text-lg font-semibold text-foreground">审计访问与导出日志</h2>
          <div className="flex flex-wrap items-center gap-2">
            <select
              className={FILTER_CLASS}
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
              className={FILTER_CLASS}
              value={logFilters.blocked}
              onChange={(e) => setLogFilters((p) => ({ ...p, blocked: e.target.value }))}
            >
              <option value="">拦截状态</option>
              <option value="true">已拦截</option>
              <option value="false">未拦截</option>
            </select>
            <button
              type="button"
              className="rounded border border-border bg-card px-3 py-1 text-sm text-foreground hover:bg-surface-200"
              onClick={handleExportLogs}
            >
              导出 CSV
            </button>
          </div>
        </div>
        <div className="overflow-x-auto rounded border border-border bg-card text-foreground">
          <table className="min-w-full text-left text-sm">
            <thead className="bg-surface-200 text-muted-foreground">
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
                <tr key={log.id} className="border-t border-border">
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
                  <td className="px-3 py-6 text-center text-muted-foreground" colSpan={6}>
                    暂无访问日志
                  </td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </div>
      </section>

      {showIssue ? (
        <ExternalAuditIssueDialog
          form={form}
          setForm={setForm}
          onSubmit={handleIssue}
          onCancel={() => setShowIssue(false)}
        />
      ) : null}
    </div>
  );
}
