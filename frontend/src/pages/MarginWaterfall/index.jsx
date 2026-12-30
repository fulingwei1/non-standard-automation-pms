/**
 * Project margin waterfall & post-mortem board.
 */

import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  AlertTriangle,
  CheckCircle2,
  FileText,
  RefreshCw,
  TrendingDown,
} from "lucide-react";
import { PageHeader } from "../../components/layout";
import { marginWaterfallApi } from "../../services/api/marginWaterfall";

const VIEW_STANDARD = "STANDARD_SCIENTIFIC";
const VIEW_SIMPLE = "SIMPLE_REVENUE";
const VIEW_COMPARE = "COMPARE";

function money(value) {
  const n = Number(value || 0);
  return n.toLocaleString("zh-CN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

function pct(value) {
  return `${Number(value || 0).toFixed(2)}%`;
}

function amountTone(value) {
  const n = Number(value || 0);
  if (n < 0) return "text-rose-600 dark:text-rose-300";
  if (n > 0) return "text-emerald-600 dark:text-emerald-300";
  return "text-muted-foreground";
}

export default function MarginWaterfallPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [scheme, setScheme] = useState(VIEW_STANDARD);
  const [board, setBoard] = useState(null);
  const [detail, setDetail] = useState(null);
  const [selectedId, setSelectedId] = useState(
    searchParams.get("project_id") ? Number(searchParams.get("project_id")) : null
  );
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [postMortem, setPostMortem] = useState(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [lessons, setLessons] = useState("");
  const [actions, setActions] = useState("");
  const [feedBack, setFeedBack] = useState(false);
  const [saving, setSaving] = useState(false);

  const activeScheme = scheme === VIEW_COMPARE ? VIEW_STANDARD : scheme;

  const loadBoard = useCallback(async () => {
    const res = await marginWaterfallApi.getRedlight({
      limit: 100,
      only_erosion: false,
      allocation_scheme: activeScheme,
      page_size: 100,
    });
    setBoard(res.data || res);
  }, [activeScheme]);

  const loadDetail = useCallback(
    async (projectId) => {
      if (!projectId) {
        setDetail(null);
        return;
      }
      const res = await marginWaterfallApi.getProjectWaterfall(projectId, {
        allocation_scheme: activeScheme,
      });
      setDetail(res.data || res);
    },
    [activeScheme]
  );

  const reload = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      await loadBoard();
    } catch (err) {
      console.error("Load margin waterfall failed:", err);
      setError("Failed to load margin waterfall board");
    } finally {
      setLoading(false);
    }
  }, [loadBoard]);

  useEffect(() => {
    reload();
  }, [reload]);

  useEffect(() => {
    if (!selectedId && board?.items?.length) {
      setSelectedId(board.items[0].project_id);
    }
  }, [board, selectedId]);

  useEffect(() => {
    if (selectedId) {
      loadDetail(selectedId);
      setSearchParams({ project_id: String(selectedId) }, { replace: true });
    }
  }, [selectedId, loadDetail, setSearchParams]);

  const dual = detail?.dual_allocation_net_contribution;
  const kpi = board?.kpi;

  const openPostMortem = async () => {
    if (!selectedId) return;
    try {
      setSaving(true);
      const res = await marginWaterfallApi.generatePostMortem({
        project_id: selectedId,
        allocation_scheme: activeScheme,
      });
      const data = res.data || res;
      setPostMortem(data);
      setLessons(data.lessons_learned || "");
      setActions(data.improvement_actions || "");
      setFeedBack(Boolean(data.feed_back_to_presale));
      setDrawerOpen(true);
    } catch (err) {
      console.error("Generate post-mortem failed:", err);
      setError("Failed to generate post-mortem draft");
    } finally {
      setSaving(false);
    }
  };

  const savePostMortem = async () => {
    if (!postMortem?.id) return;
    try {
      setSaving(true);
      const res = await marginWaterfallApi.updatePostMortem(postMortem.id, {
        lessons_learned: lessons,
        improvement_actions: actions,
        feed_back_to_presale: feedBack,
      });
      setPostMortem(res.data || res);
    } catch (err) {
      console.error("Save post-mortem failed:", err);
      setError("Failed to save post-mortem");
    } finally {
      setSaving(false);
    }
  };

  const approvePostMortem = async () => {
    if (!postMortem?.id) return;
    try {
      setSaving(true);
      const res = await marginWaterfallApi.approvePostMortem(postMortem.id);
      setPostMortem(res.data || res);
    } catch (err) {
      console.error("Approve post-mortem failed:", err);
      setError("Failed to approve post-mortem");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="毛利瀑布穿透与终验复盘"
        description="签约毛利到终验毛利的漏损归因；终验后售后费用独立列示，不进 COGS"
        actions={
          <button
            type="button"
            onClick={reload}
            className="inline-flex items-center gap-2 rounded-md border px-3 py-2 text-sm"
          >
            <RefreshCw className="h-4 w-4" />
            Refresh
          </button>
        }
      />

      {error ? (
        <div className="rounded-md status-danger px-4 py-3 text-sm">
          {error}
        </div>
      ) : null}

      <div className="flex flex-wrap gap-2">
        {[
          [VIEW_STANDARD, "标准科学分摊"],
          [VIEW_SIMPLE, "按营收简易分摊"],
          [VIEW_COMPARE, "双口径对比"],
        ].map(([key, label]) => (
          <button
            key={key}
            type="button"
            onClick={() => setScheme(key)}
            className={`rounded-md px-3 py-1.5 text-sm ${
              scheme === key
                ? "bg-primary text-primary-foreground"
                : "border bg-card text-foreground"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {loading ? (
        <div className="text-sm text-muted-foreground">Loading...</div>
      ) : (
        <>
          <div className="grid gap-4 md:grid-cols-4">
            <Kpi
              label="平均签约毛利率"
              value={pct(kpi?.avg_signed_margin_rate)}
            />
            <Kpi
              label="平均实际毛利率"
              value={pct(kpi?.avg_actual_margin_rate)}
              tone="warn"
            />
            <Kpi
              label="总毛利滑坡额"
              value={`¥${money(kpi?.total_margin_erosion)}`}
              tone="danger"
            />
            <Kpi
              label="红灯项目数"
              value={String(kpi?.redlight_count || 0)}
            />
          </div>

          <div className="grid gap-6 lg:grid-cols-5">
            <section className="space-y-3 lg:col-span-2">
              <h3 className="flex items-center gap-2 text-sm font-semibold text-foreground">
                <TrendingDown className="h-4 w-4" />
                毛利滑坡红灯榜
              </h3>
              <div className="overflow-hidden rounded-lg border bg-card">
                <table className="w-full text-left text-sm">
                  <thead className="bg-surface-200 text-muted-foreground">
                    <tr>
                      <th className="px-3 py-2">项目</th>
                      <th className="px-3 py-2">签约→实际</th>
                      <th className="px-3 py-2">滑坡</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(board?.items || []).map((row) => (
                      <tr
                        key={row.project_id}
                        className={`cursor-pointer border-t hover:bg-card-muted ${
                          selectedId === row.project_id ? "bg-primary/10" : ""
                        }`}
                        onClick={() => setSelectedId(row.project_id)}
                      >
                        <td className="px-3 py-2">
                          <div className="font-medium">{row.project_code}</div>
                          <div className="text-xs text-muted-foreground">
                            {row.project_name}
                          </div>
                        </td>
                        <td className="px-3 py-2">
                          {pct(row.signed_baseline_margin_rate)} →{" "}
                          {pct(row.actual_final_margin_rate)}
                        </td>
                        <td className={`px-3 py-2 ${amountTone(-row.margin_erosion_amount)}`}>
                          ¥{money(row.margin_erosion_amount)}
                        </td>
                      </tr>
                    ))}
                    {!board?.items?.length ? (
                      <tr>
                        <td
                          colSpan={3}
                          className="px-3 py-8 text-center text-muted-foreground"
                        >
                          No redlight projects
                        </td>
                      </tr>
                    ) : null}
                  </tbody>
                </table>
              </div>

              <div className="rounded-lg border bg-card p-4">
                <h4 className="mb-3 text-sm font-semibold">五大漏损归因排行</h4>
                <ul className="space-y-2">
                  {(board?.leak_ranking || []).map((leak) => (
                    <li
                      key={leak.code}
                      className="flex items-center justify-between text-sm"
                    >
                      <span>{leak.label}</span>
                      <span className="text-rose-600 dark:text-rose-300">
                        ¥{money(leak.erosion_amount)} ({pct(leak.share_pct)})
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            </section>

            <section className="space-y-4 lg:col-span-3">
              {!detail ? (
                <div className="rounded-lg border bg-card p-8 text-center text-muted-foreground">
                  Select a project to drill into the waterfall
                </div>
              ) : (
                <>
                  <div className="flex flex-wrap items-start justify-between gap-3 rounded-lg border bg-card p-4">
                    <div>
                      <div className="text-lg font-semibold">
                        {detail.project_code} · {detail.project_name}
                      </div>
                      <div className="mt-1 text-sm text-muted-foreground">
                        签约毛利 {pct(detail.signed_baseline_margin_rate)} → 实际终验毛利{" "}
                        {pct(detail.actual_final_margin_rate)} · 滑坡 ¥
                        {money(detail.margin_erosion_amount)}
                      </div>
                    </div>
                    <button
                      type="button"
                      disabled={saving}
                      onClick={openPostMortem}
                      className="inline-flex items-center gap-2 rounded-md bg-primary px-3 py-2 text-sm text-primary-foreground"
                    >
                      <FileText className="h-4 w-4" />
                      一键生成复盘报告
                    </button>
                  </div>

                  <div className="rounded-lg status-warning px-4 py-3 text-sm">
                    <div className="flex items-start gap-2">
                      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                      <div>
                        <strong>终验后售后期间费用（AFTER_SALES_EXPENSE）</strong>
                        ：¥{money(detail.after_sales_expense?.amount)} —{" "}
                        {detail.after_sales_expense?.note}
                      </div>
                    </div>
                  </div>

                  <div className="rounded-lg border bg-card p-4">
                    <h4 className="mb-3 text-sm font-semibold">毛利瀑布桥接</h4>
                    <ol className="space-y-2">
                      {(detail.bridges || []).map((step) => (
                        <li
                          key={step.code}
                          className="flex items-center justify-between border-b border-dashed border-border py-2 text-sm last:border-0"
                        >
                          <span className="text-foreground">
                            <span className="mr-2 text-xs text-muted-foreground">
                              {step.sign}
                            </span>
                            {step.label}
                          </span>
                          <span className={`font-medium ${amountTone(step.amount)}`}>
                            ¥{money(step.amount)}
                          </span>
                        </li>
                      ))}
                    </ol>
                  </div>

                  <div className="rounded-lg border bg-card p-4">
                    <h4 className="mb-3 text-sm font-semibold">
                      三费分摊后税前项目净贡献（双口径）
                    </h4>
                    {scheme === VIEW_COMPARE || dual ? (
                      <div className="grid gap-3 md:grid-cols-3">
                        <DualCard
                          title="标准科学分摊"
                          data={dual?.standard_scientific}
                        />
                        <DualCard
                          title="按营收简易分摊"
                          data={dual?.simple_revenue}
                        />
                        <div className="rounded-md border border-border p-3 text-sm">
                          <div className="text-muted-foreground">口径差额</div>
                          <div className={`mt-2 text-xl font-semibold ${amountTone(dual?.delta?.net_profit)}`}>
                            ¥{money(dual?.delta?.net_profit)}
                          </div>
                          <div className="mt-1 text-xs text-muted-foreground">
                            净利率差 {pct(dual?.delta?.net_margin_rate)}
                          </div>
                          <p className="mt-3 text-xs text-muted-foreground">{dual?.note}</p>
                        </div>
                      </div>
                    ) : null}
                  </div>
                </>
              )}
            </section>
          </div>
        </>
      )}

      {drawerOpen ? (
        <div className="fixed inset-0 z-40 flex justify-end bg-black/30">
          <div className="flex h-full w-full max-w-lg flex-col border-l border-border bg-card text-foreground shadow-xl">
            <div className="flex items-center justify-between border-b px-4 py-3">
              <div>
                <div className="font-semibold">项目复盘报告</div>
                <div className="text-xs text-muted-foreground">
                  {postMortem?.report_no} · {postMortem?.status}
                </div>
              </div>
              <button
                type="button"
                className="text-sm text-muted-foreground"
                onClick={() => setDrawerOpen(false)}
              >
                Close
              </button>
            </div>
            <div className="flex-1 space-y-4 overflow-y-auto p-4 text-sm">
              <div className="grid grid-cols-2 gap-3">
                <MiniStat
                  label="签约毛利"
                  value={`¥${money(postMortem?.contracted_margin_amount)}`}
                />
                <MiniStat
                  label="实际毛利"
                  value={`¥${money(postMortem?.actual_margin_amount)}`}
                />
                <MiniStat
                  label="滑坡"
                  value={`¥${money(postMortem?.margin_erosion_amount)}`}
                />
                <MiniStat
                  label="终验后费用"
                  value={`¥${money(postMortem?.after_sales_expense)}`}
                />
              </div>
              <div>
                <div className="mb-1 font-medium">Top5 成本超支</div>
                <ul className="space-y-1 text-muted-foreground">
                  {(postMortem?.top_overrun_items || []).map((item, idx) => (
                    <li key={`${item.code}-${idx}`}>
                      {item.label}: ¥{money(item.overrun_amount)}
                    </li>
                  ))}
                </ul>
              </div>
              <div>
                <div className="mb-1 font-medium">Top3 延期原因</div>
                <ul className="space-y-1 text-muted-foreground">
                  {(postMortem?.top_delay_reasons || []).map((item, idx) => (
                    <li key={`${item.reason}-${idx}`}>{item.reason}</li>
                  ))}
                </ul>
              </div>
              <label className="block">
                <span className="mb-1 block font-medium">经验教训</span>
                <textarea
                  className="form-control-theme min-h-[88px] w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
                  value={lessons}
                  onChange={(e) => setLessons(e.target.value)}
                  disabled={postMortem?.status === "APPROVED"}
                />
              </label>
              <label className="block">
                <span className="mb-1 block font-medium">改进动作</span>
                <textarea
                  className="form-control-theme min-h-[88px] w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
                  value={actions}
                  onChange={(e) => setActions(e.target.value)}
                  disabled={postMortem?.status === "APPROVED"}
                />
              </label>
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={feedBack}
                  onChange={(e) => setFeedBack(e.target.checked)}
                  disabled={postMortem?.status === "APPROVED"}
                />
                标记为反哺售前报价参考
              </label>
            </div>
            <div className="flex gap-2 border-t px-4 py-3">
              {postMortem?.status !== "APPROVED" ? (
                <>
                  <button
                    type="button"
                    disabled={saving}
                    onClick={savePostMortem}
                    className="rounded-md border px-3 py-2 text-sm"
                  >
                    Save
                  </button>
                  <button
                    type="button"
                    disabled={saving}
                    onClick={approvePostMortem}
                    className="inline-flex items-center gap-2 rounded-md bg-emerald-700 px-3 py-2 text-sm text-white"
                  >
                    <CheckCircle2 className="h-4 w-4" />
                    Approve
                  </button>
                </>
              ) : (
                <span className="text-sm text-emerald-700 dark:text-emerald-300">已定稿</span>
              )}
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}

function Kpi({ label, value, tone }) {
  const toneClass =
    tone === "danger"
      ? "border-rose-200 bg-rose-50 dark:border-rose-800/60 dark:bg-rose-950/50"
      : tone === "warn"
        ? "border-amber-200 bg-amber-50 dark:border-amber-800/60 dark:bg-amber-950/50"
        : "border-border bg-card";
  return (
    <div className={`rounded-lg border p-4 ${toneClass}`}>
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="mt-2 text-2xl font-semibold tracking-tight">{value}</div>
    </div>
  );
}

function DualCard({ title, data }) {
  return (
    <div className="rounded-md border border-border p-3 text-sm">
      <div className="text-muted-foreground">{title}</div>
      <div className="mt-2 text-xl font-semibold">
        ¥{money(data?.net_profit)}
      </div>
      <div className="mt-1 text-xs text-muted-foreground">
        净利率 {pct(data?.net_margin_rate)} · 三费 ¥{money(data?.total_sga)}
      </div>
    </div>
  );
}

function MiniStat({ label, value }) {
  return (
    <div className="rounded-md border bg-card-muted p-3">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="mt-1 font-semibold">{value}</div>
    </div>
  );
}
