/**
 * 老板 / PMO 异常总览
 * 异常项目清单、毛利排行、回款排行，支持钻取到项目经理工作台
 */
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { RefreshCw } from "lucide-react";
import { PageHeader } from "../../../components/layout";
import {
  ApiIntegrationError,
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  LoadingSpinner,
} from "../../../components/ui";
import { roleWorkbenchApi } from "../../../services/api/roleWorkbench";
import {
  EmptyHint,
  formatMoney,
  formatPct,
  HealthBadge,
  MetricCard,
  ShortcutLink,
  TrafficBadge,
  unwrapData,
} from "../shared";

function ReasonBadges({ reasons }) {
  return (
    <div className="flex flex-wrap gap-1">
      {(reasons || []).map((reason) => (
        <Badge key={reason} className="bg-rose-500/15 text-rose-300">
          {reason}
        </Badge>
      ))}
    </div>
  );
}

export default function ExecutiveOverview() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const reload = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const res = await roleWorkbenchApi.getExecutiveOverview({ limit: 20 });
      setData(unwrapData(res));
    } catch (err) {
      console.error("Failed to load executive overview:", err);
      setError(err);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    reload();
  }, [reload]);

  const exceptions = data?.exception_projects || [];
  const marginRanking = data?.margin_ranking || [];
  const paymentRanking = data?.payment_ranking || [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="老板 / PMO 异常总览"
        description="聚焦延期、齐套缺料、毛利红线与验收卡点，支持钻取项目经理工作台"
        actions={
          <div className="flex gap-2">
            <ShortcutLink to="/finance/margin-cost-redline">毛利红线</ShortcutLink>
            <ShortcutLink to="/otd/dashboard">OTD 看板</ShortcutLink>
            <Button variant="outline" size="sm" onClick={reload} disabled={loading}>
              <RefreshCw className={`mr-2 h-4 w-4 ${loading ? "animate-spin" : ""}`} />
              刷新
            </Button>
          </div>
        }
      />

      {error ? <ApiIntegrationError error={error} onRetry={reload} /> : null}
      {loading && !data ? <LoadingSpinner /> : null}

      <div className="grid gap-3 md:grid-cols-3">
        <MetricCard
          label="异常项目"
          value={exceptions.length}
          tone={exceptions.length ? "red" : "green"}
        />
        <MetricCard label="毛利排行样本" value={marginRanking.length} />
        <MetricCard label="回款排行样本" value={paymentRanking.length} />
      </div>

      <Card hover={false}>
        <CardHeader>
          <CardTitle className="text-base">异常项目清单</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2">
          {exceptions.length === 0 ? (
            <EmptyHint>当前无异常项目</EmptyHint>
          ) : (
            exceptions.map((item) => (
              <Link
                key={item.id}
                to={item.drill_path || `/workbench/pm?projectId=${item.id}`}
                className="flex flex-col gap-2 rounded-xl border border-white/10 px-4 py-3 transition hover:border-white/25 hover:bg-white/[0.03] md:flex-row md:items-center md:justify-between"
              >
                <div>
                  <div className="font-medium text-slate-100">
                    {item.project_code || item.code} · {item.project_name || item.name}
                  </div>
                  <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-500">
                    <span>阶段 {item.stage || "—"}</span>
                    <HealthBadge health={item.health} />
                  </div>
                </div>
                <ReasonBadges reasons={item.reasons} />
              </Link>
            ))
          )}
        </CardContent>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card hover={false}>
          <CardHeader>
            <CardTitle className="text-base">项目毛利排行</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            {marginRanking.length === 0 ? (
              <EmptyHint>暂无毛利排行数据</EmptyHint>
            ) : (
              marginRanking.map((row, index) => (
                <Link
                  key={row.project_id || row.id || index}
                  to={`/workbench/pm?projectId=${row.project_id || row.id}&tab=margin`}
                  className="flex items-center justify-between rounded-lg border border-white/5 px-3 py-2 text-sm hover:border-white/20"
                >
                  <div className="min-w-0">
                    <div className="truncate font-medium text-slate-200">
                      #{index + 1} {row.project_code || row.code} {row.project_name || row.name}
                    </div>
                    <div className="text-xs text-slate-500">
                      预测毛利 {formatPct(row.forecast_margin_rate ?? row.current_margin_rate)}
                    </div>
                  </div>
                  <TrafficBadge light={row.risk_level} />
                </Link>
              ))
            )}
          </CardContent>
        </Card>

        <Card hover={false}>
          <CardHeader>
            <CardTitle className="text-base">项目回款排行</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            {paymentRanking.length === 0 ? (
              <EmptyHint>暂无回款排行数据</EmptyHint>
            ) : (
              paymentRanking.map((row, index) => (
                <Link
                  key={row.project_id || row.id || index}
                  to={
                    row.project_id
                      ? `/workbench/pm?projectId=${row.project_id}`
                      : "/sales/receivables"
                  }
                  className="flex items-center justify-between rounded-lg border border-white/5 px-3 py-2 text-sm hover:border-white/20"
                >
                  <div className="min-w-0">
                    <div className="truncate font-medium text-slate-200">
                      #{index + 1} {row.project_code || row.code} {row.project_name || row.name}
                    </div>
                    <div className="text-xs text-slate-500">
                      未收 {formatMoney(row.unreceived_amount)}
                    </div>
                  </div>
                  <div className="font-semibold text-emerald-300">
                    {formatMoney(row.received_amount)}
                  </div>
                </Link>
              ))
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
