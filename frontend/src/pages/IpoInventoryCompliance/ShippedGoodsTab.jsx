export default function ShippedGoodsTab({ data, loading }) {
  const aging = data?.aging_summary || [];
  const items = data?.items || [];

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {aging.map((row) => (
          <div
            key={row.aging_bucket}
            className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2"
          >
            <div className="text-xs text-slate-500">{row.label}</div>
            <div className="mt-1 text-sm font-medium text-slate-800">
              {row.count} 项 / 红灯 {row.red_count}
            </div>
            <div className="text-xs text-slate-500">金额 {row.amount}</div>
          </div>
        ))}
      </div>

      <div className="overflow-x-auto rounded-lg border border-slate-200">
        <table className="min-w-full text-sm">
          <thead className="bg-slate-50 text-left text-slate-600">
            <tr>
              <th className="px-3 py-2">标题</th>
              <th className="px-3 py-2">项目</th>
              <th className="px-3 py-2">客户</th>
              <th className="px-3 py-2">库龄段</th>
              <th className="px-3 py-2">天数</th>
              <th className="px-3 py-2">金额</th>
              <th className="px-3 py-2">跌价提示</th>
              <th className="px-3 py-2">红灯</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr>
                <td className="px-3 py-4 text-slate-500" colSpan={8}>
                  加载中…
                </td>
              </tr>
            ) : null}
            {!loading && items.length === 0 ? (
              <tr>
                <td className="px-3 py-4 text-slate-500" colSpan={8}>
                  暂无发出商品超期未验收记录
                </td>
              </tr>
            ) : null}
            {items.map((row) => (
              <tr key={row.id} className="border-t border-slate-100">
                <td className="px-3 py-2">{row.title}</td>
                <td className="px-3 py-2">{row.project_code || "-"}</td>
                <td className="px-3 py-2">{row.customer_name || "-"}</td>
                <td className="px-3 py-2">
                  {row.aging_bucket_label || row.aging_bucket || "-"}
                </td>
                <td className="px-3 py-2 tabular-nums">{row.aging_days ?? "-"}</td>
                <td className="px-3 py-2 tabular-nums">{row.amount}</td>
                <td className="px-3 py-2 tabular-nums">
                  {row.impairment_hint || "-"}
                </td>
                <td className="px-3 py-2">
                  {row.is_red_flag ? (
                    <span className="font-medium text-red-600">红灯</span>
                  ) : (
                    "—"
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
