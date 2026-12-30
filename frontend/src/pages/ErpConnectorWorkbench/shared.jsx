import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "../../components/ui";

export function SummaryCards({ summary }) {
  const items = [
    { label: "已配置 ERP 连接器", value: summary?.connector_count ?? 0 },
    { label: "近 30 天清洗批次", value: summary?.batch_count_30d ?? 0 },
    { label: "通过率", value: `${summary?.pass_rate_pct ?? 0}%` },
    { label: "待处理脏数据", value: summary?.pending_error_count ?? 0 },
  ];
  return (
    <div className="grid gap-4 md:grid-cols-4">
      {items.map((item) => (
        <Card key={item.label} hover={false}>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm text-slate-400">{item.label}</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-semibold text-white">{item.value}</div>
          </CardContent>
        </Card>
      ))}
    </div>
  );
}

export function SimpleTable({ columns, rows, empty, onRowClick }) {
  if (!rows?.length) {
    return <p className="text-sm text-slate-400 py-6">{empty || "暂无数据"}</p>;
  }
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-white/10 text-left text-slate-400">
            {columns.map((c) => (
              <th key={c.key} className="py-2 pr-3 font-medium">
                {c.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, idx) => (
            <tr
              key={row.id || idx}
              className="border-b border-white/5 hover:bg-white/5 cursor-pointer"
              onClick={() => onRowClick?.(row)}
            >
              {columns.map((c) => (
                <td key={c.key} className="py-2 pr-3 text-slate-200">
                  {c.render ? c.render(row) : row[c.key]}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
