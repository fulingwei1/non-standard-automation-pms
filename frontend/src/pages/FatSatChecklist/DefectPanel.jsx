import { StatusBadge } from "./helpers";

export default function DefectPanel({ canUpdate, busy, defects, onCloseDefect }) {
  return (
    <section className="overflow-x-auto border border-slate-200 rounded">
      <table className="min-w-full text-sm">
        <thead className="bg-slate-50 text-left">
          <tr>
            <th className="px-3 py-2">单号</th>
            <th className="px-3 py-2">标题</th>
            <th className="px-3 py-2">阻塞</th>
            <th className="px-3 py-2">状态</th>
            <th className="px-3 py-2">操作</th>
          </tr>
        </thead>
        <tbody>
          {defects.map((defect) => (
            <tr key={defect.id} className="border-t">
              <td className="px-3 py-2">{defect.defect_no}</td>
              <td className="px-3 py-2">{defect.title}</td>
              <td className="px-3 py-2">{defect.is_blocker ? "是" : "否"}</td>
              <td className="px-3 py-2">
                <StatusBadge value={defect.status} />
              </td>
              <td className="px-3 py-2">
                {canUpdate && defect.status !== "CLOSED" ? (
                  <button
                    type="button"
                    disabled={busy}
                    className="rounded border px-2 py-1"
                    onClick={() => onCloseDefect(defect.id)}
                  >
                    复检关闭
                  </button>
                ) : (
                  "-"
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
