import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import api from "../services/api";
import { Button } from "../components/ui/button";

const CATEGORIES = ["机械", "电气", "视觉", "PLC", "上位机", "测试"];

function pct(v) {
  if (v == null || Number.isNaN(Number(v))) return "—";
  return `${(Number(v) * 100).toFixed(1)}%`;
}

function num(v, digits = 1) {
  if (v == null || Number.isNaN(Number(v))) return "—";
  return Number(v).toFixed(digits);
}

export default function ModuleAnalytics() {
  const [category, setCategory] = useState("");
  const [period, setPeriod] = useState("month");
  const [overview, setOverview] = useState(null);
  const [comparison, setComparison] = useState(null);
  const [rankings, setRankings] = useState(null);
  const [leaderboard, setLeaderboard] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    const params = {};
    if (category) params.category = category;
    try {
      const [ov, cmp, rk, lb] = await Promise.all([
        api.get("/ai-modules/analytics/overview", { params }),
        api.get("/ai-modules/analytics/reuse-comparison", { params }),
        api.get("/ai-modules/analytics/rankings", { params: { ...params, top_n: 10 } }),
        api.get("/ai-modules/incentive/leaderboard", { params: { period, limit: 20 } }),
      ]);
      setOverview((ov?.data?.data || ov?.data) || null);
      setComparison((cmp?.data?.data || cmp?.data) || null);
      setRankings((rk?.data?.data || rk?.data) || null);
      setLeaderboard((lb?.data?.data || lb?.data) || null);
    } catch (e) {
      setError(e?.response?.data?.detail || e?.message || "加载失败");
      setOverview(null);
      setComparison(null);
      setRankings(null);
      setLeaderboard(null);
    } finally {
      setLoading(false);
    }
  }, [category, period]);

  useEffect(() => {
    load();
  }, [load]);

  const exportCsv = async () => {
    try {
      const res = await api.get("/ai-modules/incentive/export.csv", {
        params: { period },
        responseType: "blob",
      });
      const blob = new Blob([res.data], { type: "text/csv;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `module_incentive_ledger_${period}.csv`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (_e) {
      alert("导出失败");
    }
  };

  const inventory = overview?.asset_inventory || {};
  const high = comparison?.high_reuse || {};
  const low = comparison?.low_reuse || {};

  return (
    <div className="p-6 max-w-6xl mx-auto space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">模块复用与知识资产看板</h1>
          <p className="text-sm text-muted-foreground">
            资产盘点、高低复用效益对比、红黑榜与工程师贡献积分（可导出台账，不改薪资）
          </p>
        </div>
        <div className="flex gap-2">
          <Button asChild size="sm" variant="outline">
            <Link to="/engineering/module-library">标准模块库</Link>
          </Button>
          <Button size="sm" onClick={exportCsv}>
            导出积分 CSV
          </Button>
        </div>
      </div>

      <div className="flex flex-wrap gap-2 items-center">
        <select
          className="border rounded px-2 py-1 text-sm"
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          aria-label="模块分类"
        >
          <option value="">全部分类</option>
          {CATEGORIES.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
        <select
          className="border rounded px-2 py-1 text-sm"
          value={period}
          onChange={(e) => setPeriod(e.target.value)}
          aria-label="积分周期"
        >
          <option value="month">按月</option>
          <option value="quarter">按季</option>
          <option value="year">按年</option>
        </select>
        <Button size="sm" variant="secondary" onClick={load}>
          刷新
        </Button>
      </div>

      {loading && <p className="text-sm text-muted-foreground">加载中…</p>}
      {error && <p className="text-sm text-red-600">{String(error)}</p>}

      {!loading && overview && (
        <section className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <KpiCard label="已发布标准模块" value={inventory.published_module_count} />
          <KpiCard label="活跃版本数" value={inventory.active_version_count} />
          <KpiCard label="候选池待审" value={inventory.pending_candidate_count} />
          <KpiCard label="活跃复用率" value={pct(inventory.active_reuse_rate)} />
        </section>
      )}

      {!loading && comparison && (
        <section className="space-y-2">
          <h2 className="text-lg font-semibold">
            高复用 vs 低复用项目对比（阈值 {pct(comparison.threshold)}）
          </h2>
          <div className="grid md:grid-cols-2 gap-4 text-sm">
            <CompareCard title={`高复用（${comparison.high_reuse_project_count || 0}）`} data={high} />
            <CompareCard title={`低复用（${comparison.low_reuse_project_count || 0}）`} data={low} />
          </div>
        </section>
      )}

      {!loading && rankings && (
        <section className="grid md:grid-cols-2 gap-4">
          <RankTable
            title="复用明星红榜"
            rows={rankings.red_list || []}
            columns={[
              { key: "module_name", label: "模块" },
              { key: "reuse_project_count", label: "复用项目" },
              { key: "coverage_amount", label: "覆盖金额", format: (v) => num(v, 0) },
              { key: "fault_rate", label: "故障率", format: pct },
            ]}
          />
          <RankTable
            title="故障/返工黑榜"
            rows={rankings.black_list || []}
            columns={[
              { key: "module_name", label: "模块" },
              { key: "fault_count", label: "故障" },
              { key: "ecn_count", label: "ECN" },
              {
                key: "pre_acceptance_loss",
                label: "终验前损失",
                format: (v) => num(v, 0),
              },
              {
                key: "post_acceptance_loss",
                label: "终验后费用",
                format: (v) => num(v, 0),
              },
            ]}
          />
        </section>
      )}

      {!loading && leaderboard && (
        <section className="space-y-2">
          <h2 className="text-lg font-semibold">工程师贡献积分排行</h2>
          <div className="overflow-x-auto border rounded">
            <table className="w-full text-sm">
              <thead className="bg-muted/40">
                <tr>
                  <th className="text-left p-2">名次</th>
                  <th className="text-left p-2">工程师</th>
                  <th className="text-right p-2">积分</th>
                  <th className="text-right p-2">流水笔数</th>
                </tr>
              </thead>
              <tbody>
                {(leaderboard.items || []).length === 0 && (
                  <tr>
                    <td colSpan={4} className="p-3 text-muted-foreground">
                      暂无积分流水
                    </td>
                  </tr>
                )}
                {(leaderboard.items || []).map((row) => (
                  <tr key={row.engineer_id} className="border-t">
                    <td className="p-2">{row.rank}</td>
                    <td className="p-2">{row.engineer_name}</td>
                    <td className="p-2 text-right">{num(row.total_points, 1)}</td>
                    <td className="p-2 text-right">{row.entry_count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}

function KpiCard({ label, value }) {
  return (
    <div className="border rounded p-3">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="text-xl font-semibold mt-1">{value ?? "—"}</div>
    </div>
  );
}

function CompareCard({ title, data }) {
  return (
    <div className="border rounded p-3 space-y-1">
      <div className="font-medium">{title}</div>
      <div>平均毛利率：{pct(data.avg_gross_margin_rate)}</div>
      <div>平均 ECN 次数：{num(data.avg_ecn_count, 2)}</div>
      <div>
        平均设计/调试工时：{num(data.avg_design_hours, 1)} / {num(data.avg_debug_hours, 1)}
      </div>
      <div>交付准时率：{pct(data.on_time_rate)}</div>
    </div>
  );
}

function RankTable({ title, rows, columns }) {
  return (
    <div className="space-y-2">
      <h2 className="text-lg font-semibold">{title}</h2>
      <div className="overflow-x-auto border rounded">
        <table className="w-full text-sm">
          <thead className="bg-muted/40">
            <tr>
              {columns.map((c) => (
                <th key={c.key} className="text-left p-2">
                  {c.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 && (
              <tr>
                <td colSpan={columns.length} className="p-3 text-muted-foreground">
                  暂无数据
                </td>
              </tr>
            )}
            {rows.map((row) => (
              <tr key={row.module_id} className="border-t">
                {columns.map((c) => (
                  <td key={c.key} className="p-2">
                    {c.format ? c.format(row[c.key]) : row[c.key]}
                    {c.key === "module_name" && row.needs_upgrade ? (
                      <span className="ml-1 text-xs text-red-600">需升级</span>
                    ) : null}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
