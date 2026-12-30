const CATEGORIES = [
  { value: "", label: "全部四类" },
  { value: "OVER_BOM", label: "超BOM领料" },
  { value: "ORPHAN_ISSUE", label: "挂账领料" },
  { value: "POST_CLOSE_ISSUE", label: "结项后领料" },
  { value: "CROSS_PROJECT", label: "跨项目调拨" },
];

export default function ConsumptionTab({ data, category, onFilter }) {
  const items = data?.items || [];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        {CATEGORIES.map((cat) => (
          <button
            key={cat.value || "all"}
            type="button"
            onClick={() => onFilter(cat.value)}
            className={`rounded-md border px-3 py-1.5 text-sm ${
              category === cat.value
                ? "border-slate-800 bg-slate-800 text-white"
                : "border-slate-300 bg-white text-slate-700"
            }`}
          >
            {cat.label}
          </button>
        ))}
      </div>

      <div className="overflow-x-auto rounded-lg border border-slate-200">
        <table className="min-w-full text-sm">
          <thead className="bg-slate-50 text-left text-slate-600">
            <tr>
              <th className="px-3 py-2">类别</th>
              <th className="px-3 py-2">标题</th>
              <th className="px-3 py-2">项目</th>
              <th className="px-3 py-2">物料</th>
              <th className="px-3 py-2">数量</th>
              <th className="px-3 py-2">金额</th>
              <th className="px-3 py-2">明细</th>
            </tr>
          </thead>
          <tbody>
            {items.length === 0 ? (
              <tr>
                <td className="px-3 py-4 text-slate-500" colSpan={7}>
                  暂无异常耗用红灯
                </td>
              </tr>
            ) : null}
            {items.map((row) => (
              <tr key={row.id} className="border-t border-slate-100">
                <td className="px-3 py-2">
                  <span className="font-medium text-red-600">{row.category}</span>
                </td>
                <td className="px-3 py-2">{row.title}</td>
                <td className="px-3 py-2">{row.project_code || "-"}</td>
                <td className="px-3 py-2">
                  {row.material_code || row.material_id || "-"}
                </td>
                <td className="px-3 py-2 tabular-nums">{row.qty || "-"}</td>
                <td className="px-3 py-2 tabular-nums">{row.amount}</td>
                <td className="max-w-xs truncate px-3 py-2 text-slate-500">
                  {row.detail || "-"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
