import { StatusBadge } from "./helpers";

export default function ReleasePanel({
  canSign,
  busy,
  runs,
  selectedRun,
  signForm,
  setSignForm,
  onSelectRun,
  onSignInternal,
  onSignCustomer,
}) {
  return (
    <section className="space-y-3 border border-slate-200 rounded p-3">
      <p className="text-sm text-slate-600">
        先完成全部点检项并关闭强制阻塞缺陷，再进行内部与客户双签。双签完成后不可撤销。
      </p>
      <div className="flex flex-wrap gap-2">
        {runs.map((run) => (
          <button
            key={run.id}
            type="button"
            className={`px-3 py-1.5 text-sm rounded border ${
              selectedRun?.id === run.id ? "bg-slate-800 text-white" : "bg-white"
            }`}
            onClick={() => onSelectRun(run.id)}
          >
            {run.run_no}
          </button>
        ))}
      </div>
      {selectedRun ? (
        <div className="space-y-2">
          <div className="text-sm">
            当前：{selectedRun.run_no} <StatusBadge value={selectedRun.status} />
          </div>
          <input
            className="border rounded px-2 py-1.5 text-sm w-full"
            placeholder="签字说明"
            value={signForm.signature_note}
            onChange={(e) =>
              setSignForm((prev) => ({
                ...prev,
                signature_note: e.target.value,
              }))
            }
          />
          <input
            className="border rounded px-2 py-1.5 text-sm w-full"
            placeholder="客户代表姓名"
            value={signForm.customer_signer_name}
            onChange={(e) =>
              setSignForm((prev) => ({
                ...prev,
                customer_signer_name: e.target.value,
              }))
            }
          />
          {canSign ? (
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={busy}
                className="rounded bg-slate-800 text-white px-3 py-2 text-sm"
                onClick={onSignInternal}
              >
                内部质检签字
              </button>
              <button
                type="button"
                disabled={busy}
                className="rounded border border-slate-300 px-3 py-2 text-sm"
                onClick={onSignCustomer}
              >
                客户代表签字放行
              </button>
            </div>
          ) : null}
        </div>
      ) : (
        <p className="text-sm text-slate-500">请选择执行单</p>
      )}
    </section>
  );
}
