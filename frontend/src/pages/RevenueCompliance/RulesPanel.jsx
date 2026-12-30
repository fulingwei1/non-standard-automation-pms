import { useEffect, useState } from "react";
import { revenueComplianceApi } from "../../services/api/revenueCompliance";
import { MODE_LABELS, STATUS_LABELS, formatMoney } from "./utils";

export function RulesPanel({ canWrite, canApprove }) {
  const [rules, setRules] = useState([]);
  const [records, setRecords] = useState([]);
  const [error, setError] = useState("");
  const [form, setForm] = useState({
    recognition_mode: "FINAL_ACCEPTANCE",
    business_type: "NON_STANDARD_EQUIPMENT",
    contract_id: "",
    remark: "",
  });
  const [recog, setRecog] = useState({
    contract_id: "",
    recognized_amount: "",
    recognition_mode: "FINAL_ACCEPTANCE",
    auto_confirm: false,
  });
  const [precheck, setPrecheck] = useState(null);

  const load = async () => {
    try {
      setError("");
      const [r1, r2] = await Promise.all([
        revenueComplianceApi.listRules({ page: 1, page_size: 50 }),
        revenueComplianceApi.listRecords({ page: 1, page_size: 50 }),
      ]);
      setRules(r1?.data?.items || r1?.items || []);
      setRecords(r2?.data?.items || r2?.items || []);
    } catch (e) {
      setError(e?.message || "加载失败");
    }
  };

  useEffect(() => {
    load();
  }, []);

  const saveRule = async () => {
    try {
      setError("");
      await revenueComplianceApi.upsertRule({
        ...form,
        contract_id: form.contract_id ? Number(form.contract_id) : null,
      });
      await load();
    } catch (e) {
      setError(e?.response?.data?.detail || e?.message || "保存规则失败");
    }
  };

  const runPrecheck = async () => {
    try {
      setError("");
      const res = await revenueComplianceApi.checkPreconditions({
        contract_id: Number(recog.contract_id),
        recognition_mode: recog.recognition_mode,
      });
      setPrecheck(res?.data || res);
    } catch (e) {
      setError(e?.response?.data?.detail || e?.message || "前置校验失败");
    }
  };

  const createRecog = async () => {
    try {
      setError("");
      await revenueComplianceApi.createRecognition({
        contract_id: Number(recog.contract_id),
        recognized_amount: Number(recog.recognized_amount),
        recognition_mode: recog.recognition_mode,
        auto_confirm: Boolean(recog.auto_confirm),
      });
      await load();
    } catch (e) {
      setError(e?.response?.data?.detail || e?.message || "发起确认失败");
    }
  };

  const confirmRecog = async (id) => {
    try {
      setError("");
      await revenueComplianceApi.confirmRecognition(id);
      await load();
    } catch (e) {
      setError(e?.response?.data?.detail || e?.message || "确认失败");
    }
  };

  return (
    <div className="space-y-6">
      {error && (
        <p className="rounded-md status-danger px-3 py-2 text-sm">{error}</p>
      )}

      {canWrite && (
        <div className="space-y-3 border-b border-border pb-4">
          <h3 className="text-sm font-semibold text-foreground">配置确认规则</h3>
          <div className="flex flex-wrap gap-2">
            <select
              className="form-control-theme rounded border border-slate-200 bg-white px-2 py-1.5 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              value={form.recognition_mode}
              onChange={(e) =>
                setForm((f) => ({ ...f, recognition_mode: e.target.value }))
              }
            >
              {Object.entries(MODE_LABELS).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
            <input
              className="form-control-theme rounded border border-slate-200 bg-white px-2 py-1.5 text-sm text-slate-900 placeholder:text-slate-500 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100 dark:placeholder:text-slate-400"
              placeholder="合同ID（可空=租户默认）"
              value={form.contract_id}
              onChange={(e) =>
                setForm((f) => ({ ...f, contract_id: e.target.value }))
              }
            />
            <button
              type="button"
              className="rounded bg-primary px-3 py-1.5 text-sm text-primary-foreground"
              onClick={saveRule}
            >
              保存规则
            </button>
          </div>
        </div>
      )}

      <div>
        <h3 className="mb-2 text-sm font-semibold text-foreground">规则列表</h3>
        <div className="overflow-x-auto">
          <table className="min-w-full text-left text-sm">
            <thead className="border-b text-muted-foreground">
              <tr>
                <th className="py-2 pr-3">编号</th>
                <th className="py-2 pr-3">模式</th>
                <th className="py-2 pr-3">合同</th>
                <th className="py-2 pr-3">启用</th>
              </tr>
            </thead>
            <tbody>
              {rules.map((r) => (
                <tr key={r.id} className="border-b border-border">
                  <td className="py-2 pr-3">{r.rule_no}</td>
                  <td className="py-2 pr-3">
                    {MODE_LABELS[r.recognition_mode] || r.recognition_mode}
                  </td>
                  <td className="py-2 pr-3">{r.contract_id || "-"}</td>
                  <td className="py-2 pr-3">{r.is_active ? "是" : "否"}</td>
                </tr>
              ))}
              {!rules.length && (
                <tr>
                  <td colSpan={4} className="py-4 text-muted-foreground">
                    暂无规则，默认按终验时点确认。
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {canWrite && (
        <div className="space-y-3 border-t border-border pt-4">
          <h3 className="text-sm font-semibold text-foreground">发起收入确认</h3>
          <div className="flex flex-wrap gap-2">
            <input
              className="form-control-theme rounded border border-slate-200 bg-white px-2 py-1.5 text-sm text-slate-900 placeholder:text-slate-500 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100 dark:placeholder:text-slate-400"
              placeholder="合同ID"
              value={recog.contract_id}
              onChange={(e) =>
                setRecog((f) => ({ ...f, contract_id: e.target.value }))
              }
            />
            <input
              className="form-control-theme rounded border border-slate-200 bg-white px-2 py-1.5 text-sm text-slate-900 placeholder:text-slate-500 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100 dark:placeholder:text-slate-400"
              placeholder="不含税金额"
              value={recog.recognized_amount}
              onChange={(e) =>
                setRecog((f) => ({ ...f, recognized_amount: e.target.value }))
              }
            />
            <select
              className="form-control-theme rounded border border-slate-200 bg-white px-2 py-1.5 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              value={recog.recognition_mode}
              onChange={(e) =>
                setRecog((f) => ({ ...f, recognition_mode: e.target.value }))
              }
            >
              {Object.entries(MODE_LABELS).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
            <button
              type="button"
              className="rounded bg-surface-200 text-foreground px-3 py-1.5 text-sm"
              onClick={runPrecheck}
            >
              前置校验
            </button>
            <button
              type="button"
              className="rounded bg-primary px-3 py-1.5 text-sm text-primary-foreground"
              onClick={createRecog}
            >
              一键确认申请
            </button>
          </div>
          {precheck && (
            <div
              className={
                "rounded-md px-3 py-2 text-sm " +
                (precheck.passed
                  ? "status-success"
                  : "status-warning")
              }
            >
              {precheck.passed
                ? "前置条件通过"
                : `拦截：${(precheck.errors || []).join("；")}`}
            </div>
          )}
        </div>
      )}

      <div>
        <h3 className="mb-2 text-sm font-semibold text-foreground">确认台账</h3>
        <div className="overflow-x-auto">
          <table className="min-w-full text-left text-sm">
            <thead className="border-b text-muted-foreground">
              <tr>
                <th className="py-2 pr-3">单号</th>
                <th className="py-2 pr-3">合同</th>
                <th className="py-2 pr-3">模式</th>
                <th className="py-2 pr-3">金额</th>
                <th className="py-2 pr-3">状态</th>
                <th className="py-2 pr-3">前置</th>
                <th className="py-2 pr-3">操作</th>
              </tr>
            </thead>
            <tbody>
              {records.map((r) => (
                <tr key={r.id} className="border-b border-border">
                  <td className="py-2 pr-3">{r.record_no}</td>
                  <td className="py-2 pr-3">{r.contract_id}</td>
                  <td className="py-2 pr-3">
                    {MODE_LABELS[r.recognition_mode] || r.recognition_mode}
                  </td>
                  <td className="py-2 pr-3">
                    {formatMoney(r.recognized_amount_gross)}
                  </td>
                  <td className="py-2 pr-3">
                    <span
                      className={
                        r.status === "BLOCKED"
                          ? "text-red-700 dark:text-red-300"
                          : r.cutoff_risk_flag
                            ? "text-amber-700 dark:text-amber-300"
                            : ""
                      }
                    >
                      {STATUS_LABELS[r.status] || r.status}
                    </span>
                  </td>
                  <td className="py-2 pr-3">
                    {r.precondition_passed ? "通过" : "未通过"}
                  </td>
                  <td className="py-2 pr-3">
                    {canApprove && r.status === "DRAFT" && (
                      <button
                        type="button"
                        className="text-sm text-foreground underline"
                        onClick={() => confirmRecog(r.id)}
                      >
                        确认
                      </button>
                    )}
                  </td>
                </tr>
              ))}
              {!records.length && (
                <tr>
                  <td colSpan={7} className="py-4 text-muted-foreground">
                    暂无收入确认记录。
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
