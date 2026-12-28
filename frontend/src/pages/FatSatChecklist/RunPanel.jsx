import { RESULT_OPTIONS, StatusBadge } from "./helpers";

export default function RunPanel({
  canCreate,
  canUpdate,
  busy,
  runs,
  templates,
  selectedRun,
  runForm,
  setRunForm,
  resultDrafts,
  setResultDrafts,
  onCreateRun,
  onSelectRun,
  onSaveResult,
}) {
  return (
    <section className="space-y-4">
      {canCreate ? (
        <form
          onSubmit={onCreateRun}
          className="grid gap-3 md:grid-cols-4 border border-slate-200 rounded p-3"
        >
          <input
            className="border rounded px-2 py-1.5 text-sm"
            placeholder="项目 ID"
            value={runForm.project_id}
            onChange={(e) =>
              setRunForm((prev) => ({ ...prev, project_id: e.target.value }))
            }
            required
          />
          <input
            className="border rounded px-2 py-1.5 text-sm"
            placeholder="机台 ID（可选）"
            value={runForm.machine_id}
            onChange={(e) =>
              setRunForm((prev) => ({ ...prev, machine_id: e.target.value }))
            }
          />
          <select
            className="border rounded px-2 py-1.5 text-sm"
            value={runForm.template_id}
            onChange={(e) =>
              setRunForm((prev) => ({ ...prev, template_id: e.target.value }))
            }
            required
          >
            <option value="">选择模板</option>
            {templates.map((item) => (
              <option key={item.id} value={item.id}>
                {item.checklist_type} · {item.template_name}
              </option>
            ))}
          </select>
          <button
            type="submit"
            disabled={busy}
            className="rounded bg-slate-800 text-white px-3 py-2 text-sm"
          >
            实例化执行单
          </button>
        </form>
      ) : null}

      <div className="grid gap-3 md:grid-cols-3">
        <div className="md:col-span-1 border border-slate-200 rounded max-h-[28rem] overflow-y-auto">
          {runs.map((run) => (
            <button
              key={run.id}
              type="button"
              className={`w-full text-left px-3 py-2 border-b text-sm ${
                selectedRun?.id === run.id ? "bg-slate-100" : "bg-white"
              }`}
              onClick={() => onSelectRun(run.id)}
            >
              <div className="font-medium">{run.run_no}</div>
              <div className="text-slate-500">
                {run.checklist_type} · <StatusBadge value={run.status} />
              </div>
            </button>
          ))}
        </div>
        <div className="md:col-span-2 border border-slate-200 rounded p-3 space-y-3">
          {!selectedRun ? (
            <p className="text-sm text-slate-500">选择执行单后可现场填写实测值</p>
          ) : (
            <>
              <div className="flex flex-wrap items-center gap-2 text-sm">
                <strong>{selectedRun.run_no}</strong>
                <StatusBadge value={selectedRun.status} />
                <span>
                  {selectedRun.checklist_type} / {selectedRun.equipment_type}
                </span>
              </div>
              {(selectedRun.results || []).map((result) => {
                const draft = resultDrafts[result.id] || {};
                return (
                  <div
                    key={result.id}
                    className="border border-slate-100 rounded p-2 space-y-2"
                  >
                    <div className="flex flex-wrap items-center gap-2 text-sm">
                      <span className="font-medium">
                        {result.item_code} {result.item_name}
                      </span>
                      {result.is_blocker ? (
                        <span className="text-xs text-red-700">阻塞项</span>
                      ) : null}
                      <StatusBadge value={result.result_status} />
                    </div>
                    <div className="grid gap-2 md:grid-cols-2">
                      <input
                        className="border rounded px-2 py-1.5 text-sm"
                        placeholder={`标准值 ${result.standard_value || "-"} / 实测值`}
                        value={draft.actual_value ?? result.actual_value ?? ""}
                        onChange={(e) =>
                          setResultDrafts((prev) => ({
                            ...prev,
                            [result.id]: {
                              ...prev[result.id],
                              actual_value: e.target.value,
                            },
                          }))
                        }
                      />
                      <select
                        className="border rounded px-2 py-1.5 text-sm"
                        value={
                          draft.result_status ||
                          (result.result_status === "PENDING"
                            ? "PASS"
                            : result.result_status)
                        }
                        onChange={(e) =>
                          setResultDrafts((prev) => ({
                            ...prev,
                            [result.id]: {
                              ...prev[result.id],
                              result_status: e.target.value,
                            },
                          }))
                        }
                      >
                        {RESULT_OPTIONS.map((opt) => (
                          <option key={opt.value} value={opt.value}>
                            {opt.label}
                          </option>
                        ))}
                      </select>
                      <input
                        className="border rounded px-2 py-1.5 text-sm md:col-span-2"
                        placeholder="照片/附件 URL"
                        value={draft.photo_urls ?? result.photo_urls ?? ""}
                        onChange={(e) =>
                          setResultDrafts((prev) => ({
                            ...prev,
                            [result.id]: {
                              ...prev[result.id],
                              photo_urls: e.target.value,
                            },
                          }))
                        }
                      />
                    </div>
                    {canUpdate ? (
                      <button
                        type="button"
                        disabled={busy}
                        className="rounded border border-slate-300 px-3 py-1.5 text-sm"
                        onClick={() => onSaveResult(result)}
                      >
                        保存本项
                      </button>
                    ) : null}
                  </div>
                );
              })}
            </>
          )}
        </div>
      </div>
    </section>
  );
}
