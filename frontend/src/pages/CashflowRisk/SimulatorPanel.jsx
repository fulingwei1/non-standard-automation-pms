import { useEffect, useState } from "react";
import { Button } from "../../components/ui";
import { cashflowRiskApi } from "../../services/api/cashflowRisk";
import { errText, LIGHT_CLASS, money, pct } from "./utils";

const PRESETS = ["3-3-3-1", "0-5-4-1"];

function ResultBlock({ result }) {
  if (!result) return null;
  return (
    <div className="grid gap-3 md:grid-cols-5">
      <div className="rounded border border-slate-200 p-3">
        <p className="text-xs text-slate-500">峰值占用</p>
        <p className="mt-1 text-lg font-medium">{money(result.peak_occupation)}</p>
      </div>
      <div className="rounded border border-slate-200 p-3">
        <p className="text-xs text-slate-500">资金利息</p>
        <p className="mt-1 text-lg font-medium">{money(result.interest_cost)}</p>
      </div>
      <div className="rounded border border-slate-200 p-3">
        <p className="text-xs text-slate-500">扣息前毛利率</p>
        <p className="mt-1 text-lg font-medium">{pct(result.gross_margin_before)}</p>
      </div>
      <div className="rounded border border-slate-200 p-3">
        <p className="text-xs text-slate-500">扣息后净毛利</p>
        <p className="mt-1 text-lg font-medium">{pct(result.net_margin_after)}</p>
      </div>
      <div className="rounded border border-slate-200 p-3">
        <p className="text-xs text-slate-500">风险等级</p>
        <span
          className={
            "mt-1 inline-block rounded px-2 py-0.5 text-sm " +
            (LIGHT_CLASS[result.risk_level] || "")
          }
        >
          {result.risk_level}
        </span>
      </div>
    </div>
  );
}

export function SimulatorPanel() {
  const [form, setForm] = useState({
    contract_amount: "1000000",
    total_cost: "750000",
    payment_scheme: "3-3-3-1",
  });
  const [result, setResult] = useState(null);
  const [compare, setCompare] = useState(null);
  const [snapshots, setSnapshots] = useState([]);
  const [error, setError] = useState("");

  const payload = () => ({
    contract_amount: form.contract_amount,
    total_cost: form.total_cost,
    payment_scheme: form.payment_scheme,
  });

  const loadSnapshots = async () => {
    try {
      const res = await cashflowRiskApi.listSnapshots({ limit: 20 });
      setSnapshots(res.data?.data?.items || []);
    } catch (e) {
      setError(errText(e));
    }
  };

  useEffect(() => {
    loadSnapshots();
  }, []);

  const calculate = async (saveSnapshot) => {
    try {
      const res = await cashflowRiskApi.calculateOccupation({
        ...payload(),
        save_snapshot: Boolean(saveSnapshot),
        scheme_name: form.payment_scheme,
      });
      setResult(res.data?.data?.result || null);
      setError("");
      if (saveSnapshot) await loadSnapshots();
    } catch (e) {
      setError(errText(e));
    }
  };

  const runCompare = async () => {
    try {
      const res = await cashflowRiskApi.compareSchemes({
        contract_amount: form.contract_amount,
        total_cost: form.total_cost,
        schemes: PRESETS.map((scheme) => ({
          payment_scheme: scheme,
          scheme_name: scheme,
        })),
      });
      setCompare(res.data?.data || null);
      setError("");
    } catch (e) {
      setError(errText(e));
    }
  };

  return (
    <div className="space-y-4">
      {error && <p className="text-sm text-rose-600">{error}</p>}
      <div className="flex flex-wrap items-end gap-3">
        <label className="text-sm">
          合同金额
          <input
            className="ml-2 rounded border border-slate-300 px-2 py-1.5"
            value={form.contract_amount}
            onChange={(e) => setForm({ ...form, contract_amount: e.target.value })}
          />
        </label>
        <label className="text-sm">
          总成本
          <input
            className="ml-2 rounded border border-slate-300 px-2 py-1.5"
            value={form.total_cost}
            onChange={(e) => setForm({ ...form, total_cost: e.target.value })}
          />
        </label>
        <label className="text-sm">
          付款方案
          <input
            className="ml-2 rounded border border-slate-300 px-2 py-1.5"
            placeholder="如 3-3-3-1"
            value={form.payment_scheme}
            onChange={(e) => setForm({ ...form, payment_scheme: e.target.value })}
          />
        </label>
        <div className="flex flex-wrap gap-2">
          {PRESETS.map((scheme) => (
            <Button
              key={scheme}
              type="button"
              variant="outline"
              onClick={() => setForm({ ...form, payment_scheme: scheme })}
            >
              {scheme}
            </Button>
          ))}
          <Button type="button" onClick={() => calculate(false)}>
            开始测算
          </Button>
          <Button type="button" variant="outline" onClick={() => calculate(true)}>
            测算并保存
          </Button>
          <Button type="button" variant="outline" onClick={runCompare}>
            对比方案
          </Button>
        </div>
      </div>
      <ResultBlock result={result} />
      {compare && (
        <div className="space-y-2">
          <p className="text-sm text-slate-600">
            最优方案 {compare.best_scheme} · 最差方案 {compare.worst_scheme} ·
            净毛利差 {pct(compare.net_margin_spread)}
          </p>
          <div className="overflow-x-auto">
            <table className="min-w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500">
                  <th className="px-2 py-2">方案</th>
                  <th className="px-2 py-2">峰值占用</th>
                  <th className="px-2 py-2">利息</th>
                  <th className="px-2 py-2">扣息前毛利</th>
                  <th className="px-2 py-2">扣息后净毛利</th>
                  <th className="px-2 py-2">风险</th>
                </tr>
              </thead>
              <tbody>
                {(compare.items || []).map((row) => (
                  <tr key={row.scheme_name} className="border-b border-slate-100">
                    <td className="px-2 py-2">{row.scheme_name}</td>
                    <td className="px-2 py-2">{money(row.peak_occupation)}</td>
                    <td className="px-2 py-2">{money(row.interest_cost)}</td>
                    <td className="px-2 py-2">{pct(row.gross_margin_before)}</td>
                    <td className="px-2 py-2">{pct(row.net_margin_after)}</td>
                    <td className="px-2 py-2">
                      <span
                        className={
                          "rounded px-2 py-0.5 text-xs " +
                          (LIGHT_CLASS[row.risk_level] || "")
                        }
                      >
                        {row.risk_level}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
      {snapshots.length > 0 && (
        <div className="overflow-x-auto">
          <p className="mb-2 text-sm text-slate-600">最近测算快照</p>
          <table className="min-w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-slate-500">
                <th className="px-2 py-2">方案</th>
                <th className="px-2 py-2">峰值占用</th>
                <th className="px-2 py-2">净毛利</th>
                <th className="px-2 py-2">风险</th>
              </tr>
            </thead>
            <tbody>
              {snapshots.map((s) => (
                <tr key={s.id} className="border-b border-slate-100">
                  <td className="px-2 py-2">{s.scheme_name || s.payment_scheme}</td>
                  <td className="px-2 py-2">{money(s.peak_occupation)}</td>
                  <td className="px-2 py-2">{pct(s.net_margin_after)}</td>
                  <td className="px-2 py-2">{s.risk_level}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
