import { TabsContent, Progress } from "../../components/ui";
import { cn, formatCurrency } from "../../lib/utils";
import { BarChart as BarChartComponent } from "../../components/charts";
import { toFiniteNumber } from "./numberUtils";

export default function ProjectProfitabilityTab({ projectProfitability }) {
  const ready = (projectProfitability || []).filter(
    (p) => p.margin != null && p.revenueWithoutTax > 0,
  );
  return (
    <TabsContent value="project" className="space-y-6 mt-6">
      <p className="text-xs text-slate-400">
        仅按已签未税合同额与已归集项目成本测算。可比 {ready.length} 项，待核{" "}
        {(projectProfitability || []).length - ready.length}{" "}
        项。未完工项目仍可能追加成本。
      </p>
      <div>
        <h3 className="text-lg font-semibold text-white mb-4">
          项目毛利率对比
        </h3>
        {ready.length > 0 ? (
          <BarChartComponent
            data={ready.map((p) => ({
              project:
                p.project?.length > 8
                  ? p.project.slice(0, 8) + "..."
                  : p.project,
              margin: toFiniteNumber(p.margin),
            }))}
            xField="project"
            yField="margin"
            height={250}
            colors={ready.map((p) =>
              toFiniteNumber(p.margin) >= 30
                ? "#10b981"
                : toFiniteNumber(p.margin) >= 20
                  ? "#f59e0b"
                  : "#ef4444",
            )}
            formatter={(v) => `${v}%`}
            label={{
              position: "top",
              style: { fill: "#94a3b8" },
              formatter: (datum) => `${datum.margin}%`,
            }}
          />
        ) : (
          <p>暂无可比项目</p>
        )}
      </div>

      {/* 项目收入成本对比 */}
      <div>
        <h3 className="text-lg font-semibold text-white mb-4">
          未税合同额与已归集成本
        </h3>
        {ready.length > 0 ? (
          <BarChartComponent
            data={ready.flatMap((p) => [
              {
                project:
                  p.project?.length > 8
                    ? p.project.slice(0, 8) + "..."
                    : p.project,
                type: "未税合同额",
                value: toFiniteNumber(p.revenueWithoutTax),
              },
              {
                project:
                  p.project?.length > 8
                    ? p.project.slice(0, 8) + "..."
                    : p.project,
                type: "成本",
                value: toFiniteNumber(p.postedCost),
              },
            ])}
            xField="project"
            yField="value"
            seriesField="type"
            isGroup
            height={280}
            colors={["#f59e0b", "#ef4444"]}
            formatter={(v) => `¥${(v / 10000).toFixed(0)}万`}
          />
        ) : (
          <p>暂无可比项目</p>
        )}
      </div>

      {/* 项目盈利明细列表 */}
      <div>
        <h3 className="text-lg font-semibold text-white mb-4">项目盈利明细</h3>
        <div className="space-y-3">
          {(projectProfitability || []).map((project, index) => {
            const statusColors = {
              good: "bg-emerald-500",
              warning: "bg-amber-500",
              critical: "bg-red-500",
              pending: "bg-slate-500",
            };
            const margin =
              project.margin == null ? null : toFiniteNumber(project.margin);
            return (
              <div
                key={index}
                className="p-4 bg-slate-800/40 rounded-lg border border-slate-700/50"
              >
                <div className="flex items-start justify-between mb-3">
                  <div className="flex-1">
                    <div className="flex items-center gap-2 mb-1">
                      <span className="font-medium text-white">
                        {project.project}
                      </span>
                      <div
                        className={cn(
                          "w-2 h-2 rounded-full",
                          statusColors[project.status],
                        )}
                      />
                    </div>
                  </div>
                  <div className="text-right">
                    <div className="text-lg font-bold text-amber-400">
                      未税合同额{" "}
                      {project.revenueWithoutTax == null
                        ? "待核"
                        : formatCurrency(project.revenueWithoutTax)}
                    </div>
                    <div className="text-sm text-emerald-400">
                      测算毛利{" "}
                      {project.profit == null
                        ? "待核"
                        : formatCurrency(project.profit)}
                    </div>
                  </div>
                </div>
                <div className="space-y-2">
                  <div className="flex items-center justify-between text-xs">
                    <span className="text-slate-400">已归集成本</span>
                    <span className="text-red-400">
                      {formatCurrency(project.postedCost)}
                    </span>
                  </div>
                  <div className="flex items-center justify-between text-xs">
                    <span className="text-slate-400">毛利率</span>
                    <span
                      className={cn(
                        "font-medium",
                        margin >= 30
                          ? "text-emerald-400"
                          : margin >= 20
                            ? "text-amber-400"
                            : "text-red-400",
                      )}
                    >
                      {margin == null ? "待核" : margin.toFixed(2) + "%"}
                    </span>
                  </div>
                  {project.marginNote && (
                    <p className="text-xs text-amber-400">
                      {project.marginNote}
                    </p>
                  )}
                  {margin != null && (
                    <Progress
                      value={Math.min(100, Math.max(0, margin))}
                      className={cn(
                        "h-2",
                        margin >= 30
                          ? "bg-emerald-500/20"
                          : margin >= 20
                            ? "bg-amber-500/20"
                            : "bg-red-500/20",
                      )}
                    />
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </TabsContent>
  );
}
