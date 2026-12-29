import { Button, Card, CardContent, Input } from "../../components/ui";

export default function HoursTab({
  assets,
  hours,
  hourForm,
  setHourForm,
  onCreateHour,
}) {
  return (
    <div className="space-y-4">
      <Card>
        <CardContent className="space-y-3 pt-6">
          <h2 className="font-medium">登记共用设备机时</h2>
          <form className="grid gap-3 md:grid-cols-3" onSubmit={onCreateHour}>
            <select
              className="h-10 rounded-md border px-3 text-sm"
              value={hourForm.asset_id}
              onChange={(e) =>
                setHourForm((s) => ({ ...s, asset_id: e.target.value }))
              }
              required
            >
              <option value="">选择设备</option>
              {assets.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.asset_no} · {a.name}
                </option>
              ))}
            </select>
            <Input
              type="month"
              value={hourForm.period}
              onChange={(e) =>
                setHourForm((s) => ({ ...s, period: e.target.value }))
              }
            />
            <select
              className="h-10 rounded-md border px-3 text-sm"
              value={hourForm.target_type}
              onChange={(e) =>
                setHourForm((s) => ({ ...s, target_type: e.target.value }))
              }
            >
              <option value="RD_PROJECT">研发课题</option>
              <option value="PRODUCTION_PROJECT">生产项目</option>
            </select>
            <Input
              placeholder="对象编码"
              value={hourForm.target_code}
              onChange={(e) =>
                setHourForm((s) => ({ ...s, target_code: e.target.value }))
              }
              required
            />
            <Input
              placeholder="对象名称"
              value={hourForm.target_name}
              onChange={(e) =>
                setHourForm((s) => ({ ...s, target_name: e.target.value }))
              }
            />
            <Input
              placeholder="机时(小时)"
              value={hourForm.hours}
              onChange={(e) =>
                setHourForm((s) => ({ ...s, hours: e.target.value }))
              }
              required
            />
            <Button type="submit">登记</Button>
          </form>
        </CardContent>
      </Card>

      <div className="overflow-x-auto rounded-md border">
        <table className="min-w-full text-sm">
          <thead className="bg-muted/40 text-left">
            <tr>
              <th className="px-3 py-2">月份</th>
              <th className="px-3 py-2">设备ID</th>
              <th className="px-3 py-2">对象</th>
              <th className="px-3 py-2">类型</th>
              <th className="px-3 py-2">机时</th>
            </tr>
          </thead>
          <tbody>
            {hours.map((h) => (
              <tr key={h.id} className="border-t">
                <td className="px-3 py-2">{h.period}</td>
                <td className="px-3 py-2">{h.asset_id}</td>
                <td className="px-3 py-2">
                  {h.target_code}
                  {h.target_name ? ` · ${h.target_name}` : ""}
                </td>
                <td className="px-3 py-2">{h.target_type}</td>
                <td className="px-3 py-2">{h.hours}</td>
              </tr>
            ))}
            {!hours.length && (
              <tr>
                <td className="px-3 py-6 text-muted-foreground" colSpan={5}>
                  当月暂无机时
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
