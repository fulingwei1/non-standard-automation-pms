import { useState, useEffect } from "react";
import { motion } from "framer-motion";
import {
  ArrowLeftRight,
  TrendingUp,
  TrendingDown,
  DollarSign,
  BarChart3,
  AlertTriangle,
} from "lucide-react";
import { PageHeader } from "../components/layout";
import { staggerContainer, fadeIn } from "../lib/animations";
import { quoteCompareApi } from "../services/api/quoteCompare";

const pct = (v) => (v == null ? "待核" : v + "%");
const yuan = (v) =>
  Number(v || 0).toLocaleString("zh-CN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
const signed = (v) => {
  if (v == null) return "—";
  const n = Number(v);
  return (n > 0 ? "+" : "") + yuan(n);
};

export default function QuoteActualCompare() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);
  const [selectedId, setSelectedId] = useState(null);
  const [detail, setDetail] = useState(null);

  useEffect(() => {
    (async () => {
      try {
        const res = await quoteCompareApi.list();
        setData(res.data || res);
      } catch {
        setError(true);
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      return;
    }
    let cancelled = false;
    (async () => {
      try {
        const res = await quoteCompareApi.detail(selectedId);
        if (!cancelled) setDetail(res.data || res);
      } catch {
        if (!cancelled) setDetail(null);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [selectedId]);

  const s = data?.summary || {};
  const projects = data?.projects || [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="三算对比"
        subtitle="售前估算 · 立项预算 · 实际成本（主营 COGS）"
      />
      {error ? (
        <p role="alert">三算对比加载失败，请检查成本权限或稍后重试。</p>
      ) : loading ? (
        <div className="text-center text-slate-500 py-12">加载中...</div>
      ) : (
        <motion.div
          variants={staggerContainer}
          initial="hidden"
          animate="visible"
          className="space-y-6"
        >
          <motion.div
            variants={fadeIn}
            className="grid grid-cols-2 md:grid-cols-4 gap-4"
          >
            {[
              {
                icon: BarChart3,
                label: "项目数",
                value: s.total_projects,
                color: "text-blue-400",
              },
              {
                icon: DollarSign,
                label: "售前估算合计",
                value: "¥" + yuan(s.total_presale_estimate),
                color: "text-slate-300",
              },
              {
                icon: TrendingUp,
                label: "立项预算毛利率",
                value: pct(s.overall_initiation_margin),
                color: "text-blue-400",
              },
              {
                icon: AlertTriangle,
                label: "执行超支项目",
                value: s.overrun_count,
                color: "text-red-400",
              },
            ].map((c, i) => (
              <div
                key={i}
                className="bg-surface-1/50 border border-white/5 rounded-xl p-4"
              >
                <div className="flex items-center gap-2 mb-2">
                  <c.icon className={`w-4 h-4 ${c.color}`} />
                  <span className="text-xs text-slate-400">{c.label}</span>
                </div>
                <div className={`text-2xl font-bold ${c.color}`}>{c.value}</div>
              </div>
            ))}
          </motion.div>

          <motion.div
            variants={fadeIn}
            className="bg-surface-1/50 border border-white/5 rounded-xl p-5"
          >
            <h3 className="text-sm font-bold text-white mb-4 flex items-center gap-2">
              <ArrowLeftRight className="w-4 h-4 text-blue-400" /> 三算项目明细
            </h3>
            <p className="text-xs text-slate-400 mb-3">
              立项调整偏差 = 立项预算 − 售前估算；执行控制偏差 = 实际成本 −
              立项预算。实际成本仅计终验前主营业务成本，终验后材料/售后费用单列不扣毛利。
            </p>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="border-b border-white/10">
                    {[
                      "项目",
                      "未税合同额",
                      "售前估算",
                      "立项预算",
                      "实际成本",
                      "立项调整偏差",
                      "执行控制偏差",
                      "毛利率变化",
                      "状态",
                    ].map((h) => (
                      <th
                        key={h}
                        className="text-left text-slate-400 py-2 px-2 whitespace-nowrap"
                      >
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {projects.map((p) => (
                    <tr
                      key={p.project_id}
                      className={`border-b border-white/5 hover:bg-white/[0.02] cursor-pointer ${
                        selectedId === p.project_id ? "bg-white/[0.04]" : ""
                      }`}
                      onClick={() => setSelectedId(p.project_id)}
                    >
                      <td className="py-2.5 px-2">
                        <div className="text-slate-300">{p.project_name}</div>
                        <div className="text-[10px] text-slate-500">
                          {p.project_code}
                          {p.initiation_locked ? " · 已锁定立项" : " · 未锁定"}
                        </div>
                        {p.margin_note && (
                          <div className="text-amber-400">{p.margin_note}</div>
                        )}
                      </td>
                      <td className="py-2 px-2 text-slate-300">
                        {p.amount_without_tax == null
                          ? "待核"
                          : "¥" + yuan(p.amount_without_tax)}
                      </td>
                      <td className="py-2 px-2 text-slate-400">
                        ¥{yuan(p.presale_estimate)}
                      </td>
                      <td className="py-2 px-2 text-slate-300">
                        ¥{yuan(p.initiation_budget)}
                      </td>
                      <td className="py-2 px-2 text-slate-300 font-mono">
                        {p.actual_cost === 0 && p.cost_note
                          ? "待核"
                          : "¥" + yuan(p.actual_cost)}
                      </td>
                      <td
                        className={`py-2 px-2 font-mono ${
                          Number(p.initiation_adjustment) > 0
                            ? "text-amber-400"
                            : Number(p.initiation_adjustment) < 0
                              ? "text-emerald-400"
                              : "text-slate-400"
                        }`}
                      >
                        {signed(p.initiation_adjustment)}
                      </td>
                      <td
                        className={`py-2 px-2 font-mono ${
                          Number(p.execution_variance) > 0
                            ? "text-red-400"
                            : Number(p.execution_variance) < 0
                              ? "text-emerald-400"
                              : "text-slate-400"
                        }`}
                      >
                        {signed(p.execution_variance)}
                      </td>
                      <td
                        className={`py-2 px-2 font-mono ${
                          p.margin_change_vs_initiation == null
                            ? "text-slate-400"
                            : p.margin_change_vs_initiation >= 0
                              ? "text-emerald-400"
                              : "text-red-400"
                        }`}
                      >
                        {p.margin_change_vs_initiation == null
                          ? "待核"
                          : (p.margin_change_vs_initiation > 0 ? "+" : "") +
                            Number(p.margin_change_vs_initiation).toFixed(2)}
                      </td>
                      <td className="py-2 px-2">
                        {p.overrun == null ? (
                          "待核"
                        ) : p.overrun ? (
                          <span className="text-red-400 flex items-center gap-1">
                            <TrendingDown className="w-3 h-3" />
                            超支
                          </span>
                        ) : (
                          <span className="text-emerald-400 flex items-center gap-1">
                            <TrendingUp className="w-3 h-3" />
                            节余
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </motion.div>

          {detail?.category_breakdown?.length > 0 && (
            <motion.div
              variants={fadeIn}
              className="bg-surface-1/50 border border-white/5 rounded-xl p-5"
            >
              <h3 className="text-sm font-bold text-white mb-2">
                成本类别三算 · {detail.project?.name || detail.project?.code}
              </h3>
              <p className="text-xs text-slate-400 mb-4">
                终验后期间费用 ¥{yuan(detail.project?.post_acceptance_expense)}{" "}
                （不计入主营实际成本）
              </p>
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b border-white/10">
                      {[
                        "成本类别",
                        "售前估算",
                        "立项预算",
                        "实际成本",
                        "立项调整",
                        "执行偏差",
                      ].map((h) => (
                        <th
                          key={h}
                          className="text-left text-slate-400 py-2 px-2"
                        >
                          {h}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {detail.category_breakdown.map((row) => (
                      <tr
                        key={row.cost_category}
                        className="border-b border-white/5"
                      >
                        <td className="py-2 px-2 text-slate-300">
                          {row.cost_item}
                        </td>
                        <td className="py-2 px-2 text-slate-400">
                          ¥{yuan(row.presale_estimate)}
                        </td>
                        <td className="py-2 px-2 text-slate-300">
                          ¥{yuan(row.initiation_budget)}
                        </td>
                        <td className="py-2 px-2 text-slate-300">
                          ¥{yuan(row.actual_cost)}
                        </td>
                        <td className="py-2 px-2 font-mono">
                          {signed(row.initiation_adjustment)}
                        </td>
                        <td className="py-2 px-2 font-mono">
                          {signed(row.execution_variance)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </motion.div>
          )}
        </motion.div>
      )}
    </div>
  );
}
