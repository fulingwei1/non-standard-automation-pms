import { useEffect, useState } from "react";
import { revenueComplianceApi } from "../../services/api/revenueCompliance";
import { STATUS_LABELS, formatMoney } from "./utils";

export function StockingPanel({ canWrite, canApprove }) {
  const [rows, setRows] = useState([]);
  const [candidates, setCandidates] = useState([]);
  const [error, setError] = useState("");
  const [form, setForm] = useState({
    special_reason: "",
    estimated_amount: "",
    approver_id: "",
    expected_contract_date: "",
    project_id: "",
    trigger_type: "STOCKING",
    trigger_ref: "",
  });

  const load = async () => {
    try {
      setError("");
      const [list, scan] = await Promise.all([
        revenueComplianceApi.listStocking({ page: 1, page_size: 50 }),
        revenueComplianceApi.scanStocking(),
      ]);
      setRows(list?.data?.items || list?.items || []);
      setCandidates(scan?.data?.items || scan?.items || []);
    } catch (e) {
      setError(e?.message || "加载失败");
    }
  };

  useEffect(() => {
    load();
  }, []);

  const create = async () => {
    try {
      setError("");
      await revenueComplianceApi.createStocking({
        special_reason: form.special_reason,
        estimated_amount: Number(form.estimated_amount),
        approver_id: Number(form.approver_id),
        expected_contract_date: form.expected_contract_date,
        project_id: form.project_id ? Number(form.project_id) : null,
        trigger_type: form.trigger_type,
        trigger_ref: form.trigger_ref || null,
      });
      setForm((f) => ({ ...f, special_reason: "", estimated_amount: "" }));
      await load();
    } catch (e) {
      setError(e?.response?.data?.detail || e?.message || "登记失败");
    }
  };

  const approve = async (id) => {
    try {
      await revenueComplianceApi.approveStocking(id, {});
      await load();
    } catch (e) {
      setError(e?.response?.data?.detail || e?.message || "审批失败");
    }
  };

  const linkContract = async (id) => {
    const contractId = window.prompt("请输入补签合同 ID");
    if (!contractId) return;
    try {
      await revenueComplianceApi.linkStockingContract(id, {
        contract_id: Number(contractId),
      });
      await load();
    } catch (e) {
      setError(e?.response?.data?.detail || e?.message || "回填失败");
    }
  };

  return (
    <div className="space-y-6">
      {error && (
        <p className="rounded-md status-danger px-3 py-2 text-sm">{error}</p>
      )}

      {candidates.length > 0 && (
        <div className="rounded-md status-warning px-3 py-2 text-sm">
          自动扫描到 {candidates.length} 条「无合同已发货」候选，请补登特批。
        </div>
      )}

      {canWrite && (
        <div className="space-y-3 border-b border-border pb-4">
          <h3 className="text-sm font-semibold text-foreground">特批登记</h3>
          <div className="grid gap-2 md:grid-cols-3">
            <input
              className="form-control-theme rounded border border-slate-200 bg-white px-2 py-1.5 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              placeholder="特批原因（必填）"
              value={form.special_reason}
              onChange={(e) =>
                setForm((f) => ({ ...f, special_reason: e.target.value }))
              }
            />
            <input
              className="form-control-theme rounded border border-slate-200 bg-white px-2 py-1.5 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              placeholder="预估金额"
              value={form.estimated_amount}
              onChange={(e) =>
                setForm((f) => ({ ...f, estimated_amount: e.target.value }))
              }
            />
            <input
              className="form-control-theme rounded border border-slate-200 bg-white px-2 py-1.5 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              placeholder="审批人用户ID（≠申请人）"
              value={form.approver_id}
              onChange={(e) =>
                setForm((f) => ({ ...f, approver_id: e.target.value }))
              }
            />
            <input
              type="date"
              className="form-control-theme rounded border border-slate-200 bg-white px-2 py-1.5 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              value={form.expected_contract_date}
              onChange={(e) =>
                setForm((f) => ({
                  ...f,
                  expected_contract_date: e.target.value,
                }))
              }
            />
            <input
              className="form-control-theme rounded border border-slate-200 bg-white px-2 py-1.5 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              placeholder="项目ID"
              value={form.project_id}
              onChange={(e) =>
                setForm((f) => ({ ...f, project_id: e.target.value }))
              }
            />
            <button
              type="button"
              className="rounded bg-primary px-3 py-1.5 text-sm text-primary-foreground"
              onClick={create}
            >
              提交特批
            </button>
          </div>
        </div>
      )}

      <div className="overflow-x-auto">
        <table className="min-w-full text-left text-sm">
          <thead className="border-b text-muted-foreground">
            <tr>
              <th className="py-2 pr-3">特批单号</th>
              <th className="py-2 pr-3">项目</th>
              <th className="py-2 pr-3">金额</th>
              <th className="py-2 pr-3">预计补签</th>
              <th className="py-2 pr-3">状态</th>
              <th className="py-2 pr-3">禁确认</th>
              <th className="py-2 pr-3">操作</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr
                key={r.id}
                className={
                  "border-b border-border " +
                  (r.is_overdue ? "bg-red-50 dark:bg-red-950/50" : "")
                }
              >
                <td className="py-2 pr-3">{r.stocking_no}</td>
                <td className="py-2 pr-3">{r.project_id || "-"}</td>
                <td className="py-2 pr-3">{formatMoney(r.estimated_amount)}</td>
                <td className="py-2 pr-3">{r.expected_contract_date}</td>
                <td className="py-2 pr-3">
                  <span className={r.is_overdue ? "font-medium text-red-700 dark:text-red-300" : ""}>
                    {STATUS_LABELS[r.status] || r.status}
                    {r.is_overdue ? "（红灯）" : ""}
                  </span>
                </td>
                <td className="py-2 pr-3">{r.revenue_blocked ? "是" : "否"}</td>
                <td className="py-2 pr-3 space-x-2">
                  {canApprove && r.status === "PENDING" && (
                    <button
                      type="button"
                      className="underline"
                      onClick={() => approve(r.id)}
                    >
                      审批
                    </button>
                  )}
                  {canWrite && r.status !== "CONTRACTED" && (
                    <button
                      type="button"
                      className="underline"
                      onClick={() => linkContract(r.id)}
                    >
                      回填合同
                    </button>
                  )}
                </td>
              </tr>
            ))}
            {!rows.length && (
              <tr>
                <td colSpan={7} className="py-4 text-muted-foreground">
                  暂无先备货后签合同台账。
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
