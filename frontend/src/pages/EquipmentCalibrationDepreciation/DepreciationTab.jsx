import { Button } from "../../components/ui";
import { money } from "./utils";

export default function DepreciationTab({
  allocations,
  onGenerate,
  onExport,
}) {
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        <Button onClick={onGenerate}>生成月度分摊</Button>
        <Button variant="outline" onClick={onExport}>
          导出 IPO CSV
        </Button>
      </div>
      <div className="overflow-x-auto rounded-md border">
        <table className="min-w-full text-sm">
          <thead className="bg-muted/40 text-left">
            <tr>
              <th className="px-3 py-2">设备ID</th>
              <th className="px-3 py-2">月折旧</th>
              <th className="px-3 py-2">研发折旧费</th>
              <th className="px-3 py-2">制造费用-折旧</th>
              <th className="px-3 py-2">研发机时</th>
              <th className="px-3 py-2">生产机时</th>
              <th className="px-3 py-2">明细行</th>
            </tr>
          </thead>
          <tbody>
            {allocations.map((row) => (
              <tr key={row.id} className="border-t align-top">
                <td className="px-3 py-2">{row.asset_id}</td>
                <td className="px-3 py-2">{money(row.monthly_depreciation)}</td>
                <td className="px-3 py-2">{money(row.rd_amount)}</td>
                <td className="px-3 py-2">{money(row.production_amount)}</td>
                <td className="px-3 py-2">{row.rd_hours}</td>
                <td className="px-3 py-2">{row.production_hours}</td>
                <td className="px-3 py-2">
                  <ul className="space-y-1">
                    {(row.lines || []).map((line) => (
                      <li key={line.id}>
                        {line.expense_type} / {line.target_code}:{" "}
                        {money(line.amount)}
                      </li>
                    ))}
                  </ul>
                </td>
              </tr>
            ))}
            {!allocations.length && (
              <tr>
                <td className="px-3 py-6 text-muted-foreground" colSpan={7}>
                  尚未生成分摊底稿
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
