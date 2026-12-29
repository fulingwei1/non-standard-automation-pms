/**
 * 相似历史项目对标与报价校准面板
 * 用于报价创建/编辑页侧栏：检索相似项目、一键复用、漏项/偏低/毛利安全线校准
 */
import { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  GitCompare,
  Loader2,
  RefreshCw,
  ShieldAlert,
  Sparkles,
} from "lucide-react";

import { cn, formatCurrency } from "../../lib/utils";
import { quoteCalibrationApi } from "../../services/api/quoteCalibration";
import { Badge } from "../ui/badge";
import { Button } from "../ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "../ui/card";
import { Progress } from "../ui/progress";

function unwrap(response) {
  return response?.formatted ?? response?.data?.data ?? response?.data ?? response ?? {};
}

const LEVEL_STYLE = {
  HIGH: "bg-emerald-500/15 text-emerald-300",
  MEDIUM: "bg-sky-500/15 text-sky-300",
  LOW: "bg-amber-500/15 text-amber-300",
  MINIMAL: "bg-slate-500/15 text-slate-300",
};

function SimilarityBadge({ level }) {
  return (
    <span className={cn("rounded px-1.5 py-0.5 text-[10px] font-medium", LEVEL_STYLE[level] || LEVEL_STYLE.MINIMAL)}>
      {level}
    </span>
  );
}

export default function QuoteCalibrationPanel({
  quoteId,
  opportunity,
  items = [],
  totalPrice = 0,
  costTotal = 0,
  onApplyItems,
}) {
  const [tab, setTab] = useState("similar");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [similar, setSimilar] = useState([]);
  const [calibration, setCalibration] = useState(null);

  const buildCriteria = () => ({
    quote_id: quoteId || undefined,
    opportunity_id: opportunity?.id || undefined,
    equipment_type: opportunity?.equipment_type || undefined,
    industry: opportunity?.customer?.industry || opportunity?.industry || undefined,
    customer_type:
      opportunity?.customer?.customer_type ||
      opportunity?.customer?.customer_level ||
      undefined,
    items,
    total_price: totalPrice,
    cost_total: costTotal,
    top_n: 5,
    mode: "auto",
  });

  const loadSimilar = async () => {
    try {
      setLoading(true);
      setError("");
      let payload;
      if (quoteId) {
        const res = await quoteCalibrationApi.getSimilarForQuote(quoteId, { top_n: 5 });
        payload = unwrap(res);
      } else {
        const res = await quoteCalibrationApi.searchSimilarProjects(buildCriteria());
        payload = unwrap(res);
      }
      setSimilar(payload.items || []);
    } catch (err) {
      console.error(err);
      setError(err?.response?.data?.detail || err.message || "相似项目检索失败");
      setSimilar([]);
    } finally {
      setLoading(false);
    }
  };

  const runCalibration = async () => {
    try {
      setLoading(true);
      setError("");
      const res = await quoteCalibrationApi.calibrate(buildCriteria());
      const payload = unwrap(res);
      setCalibration(payload);
      if (Array.isArray(payload.similar_projects)) {
        setSimilar(payload.similar_projects);
      }
      setTab("calibration");
    } catch (err) {
      console.error(err);
      setError(err?.response?.data?.detail || err.message || "校准失败");
    } finally {
      setLoading(false);
    }
  };

  const handleReuse = async (projectId) => {
    try {
      setLoading(true);
      setError("");
      const res = await quoteCalibrationApi.reuseFromProject({
        project_id: projectId,
        quote_id: quoteId || undefined,
        include_structure: true,
        include_baseline_hours: true,
        include_bom: true,
        merge_mode: "replace",
      });
      const payload = unwrap(res);
      if (onApplyItems && Array.isArray(payload.draft_items)) {
        onApplyItems(payload.draft_items, payload.baseline_hours);
      }
    } catch (err) {
      console.error(err);
      setError(err?.response?.data?.detail || err.message || "复用失败");
    } finally {
      setLoading(false);
    }
  };

  const handleApplyCalibration = async () => {
    if (!calibration) return;
    try {
      setLoading(true);
      setError("");
      const res = await quoteCalibrationApi.applyCalibration({
        quote_id: quoteId || undefined,
        items,
        calibration,
        add_missing_items: true,
        adjust_underpriced: true,
      });
      const payload = unwrap(res);
      if (onApplyItems && Array.isArray(payload.items)) {
        onApplyItems(payload.items);
      }
    } catch (err) {
      console.error(err);
      setError(err?.response?.data?.detail || err.message || "采纳校准失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (quoteId || opportunity?.id || opportunity?.equipment_type) {
      loadSimilar();
    }
  }, [quoteId, opportunity?.id, opportunity?.equipment_type]);

  const margins = calibration?.margin_bands;

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-2">
        <div className="flex gap-1 rounded-lg bg-slate-900 p-1">
          {[
            { key: "similar", label: "相似项目" },
            { key: "calibration", label: "报价校准" },
          ].map((t) => (
            <button
              key={t.key}
              type="button"
              onClick={() => setTab(t.key)}
              className={cn(
                "rounded-md px-2.5 py-1 text-xs",
                tab === t.key ? "bg-slate-700 text-white" : "text-slate-400",
              )}
            >
              {t.label}
            </button>
          ))}
        </div>
        <Button variant="ghost" size="sm" onClick={tab === "similar" ? loadSimilar : runCalibration} disabled={loading}>
          {loading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
        </Button>
      </div>

      {error ? (
        <div className="rounded-md border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
          {typeof error === "string" ? error : JSON.stringify(error)}
        </div>
      ) : null}

      {tab === "similar" ? (
        <div className="space-y-3">
          <div className="flex gap-2">
            <Button size="sm" variant="outline" className="flex-1" onClick={loadSimilar} disabled={loading}>
              <GitCompare className="mr-1 h-3.5 w-3.5" />
              检索相似项目
            </Button>
            <Button size="sm" className="flex-1" onClick={runCalibration} disabled={loading}>
              <Sparkles className="mr-1 h-3.5 w-3.5" />
              运行校准
            </Button>
          </div>

          {!loading && similar.length === 0 ? (
            <p className="text-xs text-slate-500">暂无匹配的已完工/已验收历史项目</p>
          ) : null}

          {similar.map((p) => (
            <Card key={p.project_id} className="border-slate-800 bg-slate-900/60">
              <CardHeader className="space-y-1 p-3 pb-2">
                <div className="flex items-start justify-between gap-2">
                  <CardTitle className="text-sm text-white">{p.project_name}</CardTitle>
                  <SimilarityBadge level={p.similarity_level} />
                </div>
                <div className="text-[11px] text-slate-400">
                  {p.project_code} · {p.equipment_type || "-"} · {p.industry || "-"}
                </div>
              </CardHeader>
              <CardContent className="space-y-2 p-3 pt-0">
                <div className="flex items-center justify-between text-[11px] text-slate-300">
                  <span>相似度</span>
                  <span>{p.similarity_score}%</span>
                </div>
                <Progress value={Math.min(100, p.similarity_score || 0)} className="h-1.5" />
                <div className="grid grid-cols-2 gap-2 text-[11px] text-slate-400">
                  <div>历史报价 {formatCurrency(p.quoted_amount || 0)}</div>
                  <div>实际成本 {formatCurrency(p.actual_cost_total || 0)}</div>
                  <div>合同额 {formatCurrency(p.contract_amount || 0)}</div>
                  <div>
                    实际毛利{" "}
                    {p.actual_margin_pct == null ? "-" : `${p.actual_margin_pct}%`}
                  </div>
                </div>
                {p.overrun_reasons?.length ? (
                  <ul className="space-y-1 text-[11px] text-amber-300/90">
                    {p.overrun_reasons.slice(0, 3).map((reason) => (
                      <li key={reason} className="flex gap-1">
                        <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0" />
                        <span>{reason}</span>
                      </li>
                    ))}
                  </ul>
                ) : null}
                <Button size="sm" variant="secondary" className="w-full" onClick={() => handleReuse(p.project_id)} disabled={loading}>
                  一键复用模板
                </Button>
              </CardContent>
            </Card>
          ))}
        </div>
      ) : (
        <div className="space-y-3">
          {!calibration ? (
            <div className="space-y-2">
              <p className="text-xs text-slate-500">运行校准后可查看漏项、偏低预警与毛利安全线</p>
              <Button size="sm" className="w-full" onClick={runCalibration} disabled={loading}>
                开始校准
              </Button>
            </div>
          ) : (
            <>
              <Card className="border-slate-800 bg-slate-900/60">
                <CardContent className="space-y-2 p-3">
                  <div className="flex items-center justify-between">
                    <span className="text-xs text-slate-300">风险评分</span>
                    <Badge variant="outline">{calibration.risk_level}</Badge>
                  </div>
                  <Progress value={calibration.risk_score || 0} className="h-1.5" />
                  <p className="text-[11px] text-slate-400">{calibration.summary}</p>
                  <p className="text-[10px] text-slate-500">模式：{calibration.mode || "local"}</p>
                </CardContent>
              </Card>

              <section className="space-y-2">
                <h4 className="flex items-center gap-1 text-xs font-medium text-white">
                  <ShieldAlert className="h-3.5 w-3.5 text-amber-300" />
                  漏项检查
                </h4>
                {(calibration.missing_items || []).length === 0 ? (
                  <p className="text-[11px] text-emerald-300/80">未发现显著漏项</p>
                ) : (
                  (calibration.missing_items || []).map((m) => (
                    <div key={m.code} className="rounded-md border border-amber-500/20 bg-amber-500/5 p-2 text-[11px]">
                      <div className="flex justify-between gap-2 text-amber-100">
                        <span>{m.label}</span>
                        <span>{formatCurrency(m.suggested_amount || 0)}</span>
                      </div>
                      <p className="mt-1 text-slate-400">{m.reason}</p>
                    </div>
                  ))
                )}
              </section>

              <section className="space-y-2">
                <h4 className="flex items-center gap-1 text-xs font-medium text-white">
                  <AlertTriangle className="h-3.5 w-3.5 text-rose-300" />
                  偏低预警
                </h4>
                {(calibration.underpriced_warnings || []).length === 0 ? (
                  <p className="text-[11px] text-emerald-300/80">分项未显著低于历史均值</p>
                ) : (
                  (calibration.underpriced_warnings || []).map((w) => (
                    <div key={w.key} className="rounded-md border border-rose-500/20 bg-rose-500/5 p-2 text-[11px]">
                      <div className="flex justify-between text-rose-100">
                        <span>{w.label}</span>
                        <span>-{w.gap_pct}%</span>
                      </div>
                      <p className="mt-1 text-slate-400">
                        当前 {formatCurrency(w.current_amount)} / 历史均值 {formatCurrency(w.historical_mean)}
                      </p>
                      <p className="text-slate-500">
                        建议区间 {formatCurrency(w.suggested_range?.min || 0)} – {formatCurrency(w.suggested_range?.max || 0)}
                      </p>
                    </div>
                  ))
                )}
              </section>

              {margins ? (
                <section className="space-y-2">
                  <h4 className="text-xs font-medium text-white">毛利安全线</h4>
                  <div className="grid grid-cols-3 gap-2 text-center text-[11px]">
                    <div className="rounded-md bg-slate-800/80 p-2">
                      <div className="text-slate-400">保守</div>
                      <div className="text-white">{margins.conservative_pct}%</div>
                    </div>
                    <div className="rounded-md bg-slate-800/80 p-2">
                      <div className="text-slate-400">中性</div>
                      <div className="text-white">{margins.neutral_pct}%</div>
                    </div>
                    <div className="rounded-md bg-slate-800/80 p-2">
                      <div className="text-slate-400">乐观</div>
                      <div className="text-white">{margins.optimistic_pct}%</div>
                    </div>
                  </div>
                  <p
                    className={cn(
                      "rounded-md px-2 py-1.5 text-[11px]",
                      margins.below_approval_floor
                        ? "bg-rose-500/10 text-rose-200"
                        : "bg-emerald-500/10 text-emerald-200",
                    )}
                  >
                    {margins.approval_hint}
                  </p>
                </section>
              ) : null}

              <Button size="sm" className="w-full" onClick={handleApplyCalibration} disabled={loading}>
                <CheckCircle2 className="mr-1 h-3.5 w-3.5" />
                一键采纳校准建议
              </Button>
            </>
          )}
        </div>
      )}
    </div>
  );
}
