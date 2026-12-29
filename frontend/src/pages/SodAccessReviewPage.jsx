import { useCallback, useEffect, useState } from "react";
import { PageHeader } from "../components/layout";
import { sodAccessReviewApi } from "../services/api/sodAccessReview";

export default function SodAccessReviewPage() {
  const [rules, setRules] = useState([]);
  const [campaigns, setCampaigns] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [forceAdmin2fa, setForceAdmin2fa] = useState(false);
  const [message, setMessage] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [rulesRes, campaignsRes, policyRes] = await Promise.all([
        sodAccessReviewApi.listRules({ page: 1, page_size: 50 }),
        sodAccessReviewApi.listCampaigns({ page: 1, page_size: 20 }),
        sodAccessReviewApi.getAdmin2faPolicy(),
      ]);
      setRules(rulesRes?.data?.items || rulesRes?.items || []);
      setCampaigns(campaignsRes?.data?.items || campaignsRes?.items || []);
      setForceAdmin2fa(Boolean(policyRes?.data?.force_admin_2fa));
    } catch (err) {
      console.error("Failed to load SOD access review:", err);
      setError(err?.message || "加载失败");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleGenerate = async (periodType) => {
    setMessage("");
    try {
      await sodAccessReviewApi.generateCampaign({ period_type: periodType });
      setMessage(`已生成 ${periodType} 权限复核任务`);
      await load();
    } catch (err) {
      setError(err?.message || "生成复核任务失败");
    }
  };

  const handleExport = async (kind) => {
    setMessage("");
    try {
      const blob =
        kind === "matrix"
          ? await sodAccessReviewApi.exportMatrix("csv")
          : await sodAccessReviewApi.exportAudit("csv");
      const url = window.URL.createObjectURL(blob?.data || blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = kind === "matrix" ? "ipo_permission_matrix.csv" : "ipo_permission_audit.csv";
      anchor.click();
      window.URL.revokeObjectURL(url);
      setMessage("导出成功");
    } catch (err) {
      setError(err?.message || "导出失败");
    }
  };

  const handleToggle2fa = async () => {
    try {
      const next = !forceAdmin2fa;
      await sodAccessReviewApi.setAdmin2faPolicy(next);
      setForceAdmin2fa(next);
      setMessage(next ? "已开启管理员强制 2FA" : "已关闭管理员强制 2FA");
    } catch (err) {
      setError(err?.message || "更新 2FA 策略失败");
    }
  };

  return (
    <div className="space-y-6" data-testid="sod-access-review-page">
      <PageHeader
        title="SOD 权限复核"
        description="不相容岗位分离互斥规则、定期权限复核与 IPO 权限矩阵导出"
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

      <section className="space-y-3">
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="text-lg font-semibold">安全策略</h2>
          <button
            type="button"
            className="rounded border px-3 py-1.5 text-sm"
            onClick={handleToggle2fa}
            data-testid="toggle-admin-2fa"
          >
            管理员强制 2FA：{forceAdmin2fa ? "已开启" : "未开启"}
          </button>
        </div>
      </section>

      <section className="space-y-3">
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="text-lg font-semibold">互斥规则</h2>
          <button type="button" className="rounded border px-3 py-1.5 text-sm" onClick={load}>
            刷新
          </button>
        </div>
        {loading ? (
          <p className="text-sm text-muted-foreground">加载中…</p>
        ) : (
          <div className="overflow-x-auto rounded border">
            <table className="min-w-full text-sm">
              <thead className="bg-muted/40 text-left">
                <tr>
                  <th className="px-3 py-2">编码</th>
                  <th className="px-3 py-2">名称</th>
                  <th className="px-3 py-2">严重级别</th>
                  <th className="px-3 py-2">状态</th>
                </tr>
              </thead>
              <tbody>
                {rules.map((rule) => (
                  <tr key={rule.id} className="border-t">
                    <td className="px-3 py-2 font-mono text-xs">{rule.rule_code}</td>
                    <td className="px-3 py-2">{rule.rule_name}</td>
                    <td className="px-3 py-2">{rule.severity}</td>
                    <td className="px-3 py-2">{rule.is_active ? "启用" : "停用"}</td>
                  </tr>
                ))}
                {rules.length === 0 ? (
                  <tr>
                    <td className="px-3 py-4 text-muted-foreground" colSpan={4}>
                      暂无规则
                    </td>
                  </tr>
                ) : null}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="space-y-3">
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="text-lg font-semibold">定期权限复核</h2>
          <button
            type="button"
            className="rounded border px-3 py-1.5 text-sm"
            onClick={() => handleGenerate("quarterly")}
            data-testid="generate-quarterly"
          >
            生成季度复核
          </button>
          <button
            type="button"
            className="rounded border px-3 py-1.5 text-sm"
            onClick={() => handleGenerate("semi_annual")}
          >
            生成半年度复核
          </button>
          <button
            type="button"
            className="rounded border px-3 py-1.5 text-sm"
            onClick={() => handleExport("matrix")}
            data-testid="export-matrix"
          >
            导出权限矩阵
          </button>
          <button
            type="button"
            className="rounded border px-3 py-1.5 text-sm"
            onClick={() => handleExport("audit")}
          >
            导出审计底稿
          </button>
        </div>
        <ul className="space-y-2 text-sm">
          {campaigns.map((c) => (
            <li key={c.id} className="rounded border px-3 py-2">
              {c.period_label} · {c.period_type} · {c.status}
            </li>
          ))}
          {campaigns.length === 0 ? (
            <li className="text-muted-foreground">暂无复核任务</li>
          ) : null}
        </ul>
      </section>
    </div>
  );
}
