import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { ecnApi } from "../../services/api";

function Section({ title, children, action }) {
  return (
    <div className="rounded-lg border border-slate-700 bg-slate-800/40 p-4 space-y-3">
      <div className="flex items-center justify-between gap-3">
        <h3 className="text-sm font-semibold text-slate-100">{title}</h3>
        {action}
      </div>
      {children}
    </div>
  );
}

export function ECNAdvancedClosedLoopPanel({ ecn }) {
  const ecnId = ecn?.id;
  const [notices, setNotices] = useState([]);
  const [dispositions, setDispositions] = useState([]);
  const [checklist, setChecklist] = useState(null);
  const [candidates, setCandidates] = useState(null);
  const [selectedProjects, setSelectedProjects] = useState([]);
  const [loading, setLoading] = useState(false);

  const loadAll = useCallback(async () => {
    if (!ecnId) return;
    setLoading(true);
    try {
      const [nRes, dRes, cRes] = await Promise.all([
        ecnApi.listSupplierNotices(ecnId),
        ecnApi.listMaterialDispositions(ecnId),
        ecnApi.getExecutionChecklist(ecnId),
      ]);
      setNotices(nRes.data?.items || nRes.data?.data?.items || []);
      setDispositions(dRes.data?.items || dRes.data?.data?.items || []);
      setChecklist(cRes.data?.data || cRes.data || null);
    } catch (error) {
      console.error(error);
    } finally {
      setLoading(false);
    }
  }, [ecnId]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleAutoNotices = async () => {
    try {
      await ecnApi.autoGenerateSupplierNotices(ecnId, { auto_send: true });
      toast.success("已生成并发送供应商签收通知");
      loadAll();
    } catch (error) {
      toast.error(error.response?.data?.detail || "生成失败");
    }
  };

  const handleAck = async (noticeId) => {
    try {
      await ecnApi.acknowledgeSupplierNotice(noticeId, {
        acknowledged_by_name: "Supplier Contact",
        ack_remark: "Drawing change acknowledged",
      });
      toast.success("签收确认成功");
      loadAll();
    } catch (error) {
      toast.error(error.response?.data?.detail || "签收失败");
    }
  };

  const handleInitChecklist = async () => {
    try {
      const res = await ecnApi.initExecutionChecklist(ecnId);
      setChecklist(res.data?.data || res.data);
      toast.success("核销清单已初始化");
    } catch (error) {
      toast.error(error.response?.data?.detail || "初始化失败");
    }
  };

  const handleCheckItem = async (item) => {
    try {
      const res = await ecnApi.updateChecklistItem(item.id, {
        is_checked: !item.is_checked,
        executor_name: "Current User",
      });
      setChecklist((prev) => ({
        ...(prev || {}),
        summary: res.data?.data?.summary || res.data?.summary,
        items: (prev?.items || []).map((row) =>
          row.id === item.id ? res.data?.data?.item || res.data?.item || row : row
        ),
      }));
    } catch (error) {
      toast.error(error.response?.data?.detail || "更新失败");
    }
  };

  const handleMarkCommon = async () => {
    try {
      await ecnApi.markCommonDefect(ecnId, {
        is_common_defect: true,
        platform_module_code: ecn?.platform_module_code || undefined,
      });
      toast.success("已标记共性缺陷");
    } catch (error) {
      toast.error(error.response?.data?.detail || "标记失败");
    }
  };

  const handleSearchExpand = async () => {
    try {
      const res = await ecnApi.findExpandCandidates(ecnId);
      setCandidates(res.data?.data || res.data);
      setSelectedProjects([]);
    } catch (error) {
      toast.error(error.response?.data?.detail || "检索失败");
    }
  };

  const toggleProject = (projectId) => {
    setSelectedProjects((prev) =>
      prev.includes(projectId)
        ? prev.filter((id) => id !== projectId)
        : [...prev, projectId]
    );
  };

  const handleBatchExpand = async () => {
    if (!selectedProjects.length) {
      toast.error("请先勾选目标项目");
      return;
    }
    try {
      const res = await ecnApi.batchCreateExpandEcns(ecnId, {
        project_ids: selectedProjects,
        include_delivered: true,
      });
      toast.success(
        `已横展创建 ${res.data?.data?.created_count ?? res.data?.created_count ?? 0} 条 ECN`
      );
    } catch (error) {
      toast.error(error.response?.data?.detail || "横展失败");
    }
  };

  if (!ecnId) return null;

  const summary = checklist?.summary;
  const allCandidates = [
    ...(candidates?.in_progress || []),
    ...(candidates?.delivered || []),
  ];

  return (
    <div className="space-y-4">
      {loading && (
        <p className="text-xs text-slate-400">Loading closed-loop panels...</p>
      )}

      <Section
        title="Supplier Drawing Acknowledgment"
        action={
          <button
            type="button"
            onClick={handleAutoNotices}
            className="px-3 py-1.5 text-xs rounded bg-blue-600 hover:bg-blue-500"
          >
            Auto Generate & Send
          </button>
        }
      >
        {(notices || []).length === 0 ? (
          <p className="text-sm text-slate-400">No supplier notices yet.</p>
        ) : (
          <div className="space-y-2">
            {(notices || []).map((n) => (
              <div
                key={n.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded border border-slate-700 px-3 py-2 text-sm"
              >
                <div>
                  <div className="font-mono text-slate-200">{n.notice_no}</div>
                  <div className="text-slate-400">
                    {n.supplier_name || "Supplier"} · {n.old_drawing_version} →{" "}
                    {n.new_drawing_version} · {n.status}
                  </div>
                </div>
                {(n.status === "SENT" || n.status === "OVERDUE") && (
                  <button
                    type="button"
                    onClick={() => handleAck(n.id)}
                    className="px-2 py-1 text-xs rounded bg-emerald-600 hover:bg-emerald-500"
                  >
                    Acknowledge
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
      </Section>

      <Section title="WIP / Stock Disposition">
        {(dispositions || []).length === 0 ? (
          <p className="text-sm text-slate-400">
            Run material impact analysis first, then set disposition.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full text-sm">
              <thead className="text-slate-400">
                <tr>
                  <th className="text-left py-1 pr-3">Material</th>
                  <th className="text-left py-1 pr-3">Disposition</th>
                  <th className="text-left py-1 pr-3">Net P&L</th>
                  <th className="text-left py-1">Cost Bucket</th>
                </tr>
              </thead>
              <tbody>
                {(dispositions || []).map((d) => (
                  <tr key={d.id} className="border-t border-slate-700">
                    <td className="py-1.5 pr-3">
                      {d.material_code} {d.material_name}
                    </td>
                    <td className="py-1.5 pr-3">{d.disposition || "PENDING"}</td>
                    <td className="py-1.5 pr-3">{d.net_pnl ?? d.actual_loss ?? 0}</td>
                    <td className="py-1.5">{d.cost_bucket || "-"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Section>

      <Section
        title="Execution Checklist"
        action={
          <button
            type="button"
            onClick={handleInitChecklist}
            className="px-3 py-1.5 text-xs rounded bg-blue-600 hover:bg-blue-500"
          >
            Init Checklist
          </button>
        }
      >
        {summary && (
          <p
            className={`text-sm ${
              summary.blocking ? "text-amber-400" : "text-emerald-400"
            }`}
          >
            {summary.message}
          </p>
        )}
        <div className="space-y-2">
          {(checklist?.items || []).map((item) => (
            <label
              key={item.id}
              className="flex items-start gap-3 rounded border border-slate-700 px-3 py-2 text-sm"
            >
              <input
                type="checkbox"
                checked={!!item.is_checked}
                onChange={() => handleCheckItem(item)}
                className="mt-1"
              />
              <span>
                <span className="text-slate-200">
                  [{item.phase_name}] {item.title}
                </span>
                {item.completed_at && (
                  <span className="block text-xs text-slate-400">
                    Done at {item.completed_at}
                  </span>
                )}
              </span>
            </label>
          ))}
        </div>
      </Section>

      <Section
        title="Horizontal Expand"
        action={
          <div className="flex gap-2">
            <button
              type="button"
              onClick={handleMarkCommon}
              className="px-3 py-1.5 text-xs rounded bg-slate-600 hover:bg-slate-500"
            >
              Mark Common Defect
            </button>
            <button
              type="button"
              onClick={handleSearchExpand}
              className="px-3 py-1.5 text-xs rounded bg-blue-600 hover:bg-blue-500"
            >
              Search Projects
            </button>
          </div>
        }
      >
        {!candidates ? (
          <p className="text-sm text-slate-400">
            Mark as common defect, then search related in-progress / delivered projects.
          </p>
        ) : (
          <div className="space-y-3">
            <p className="text-xs text-slate-400">
              Codes: {(candidates.codes || []).join(", ") || "-"} · Total{" "}
              {candidates.total || 0}
            </p>
            <div className="max-h-48 overflow-y-auto space-y-1">
              {allCandidates.map((p) => (
                <label
                  key={p.project_id}
                  className="flex items-center gap-2 text-sm text-slate-200"
                >
                  <input
                    type="checkbox"
                    checked={selectedProjects.includes(p.project_id)}
                    onChange={() => toggleProject(p.project_id)}
                  />
                  <span>
                    {p.project_code} {p.project_name} ({p.bucket}/{p.stage})
                  </span>
                </label>
              ))}
            </div>
            <button
              type="button"
              onClick={handleBatchExpand}
              className="px-3 py-1.5 text-xs rounded bg-emerald-600 hover:bg-emerald-500"
            >
              Batch Create Related ECNs
            </button>
          </div>
        )}
      </Section>
    </div>
  );
}

export default ECNAdvancedClosedLoopPanel;
