import { Badge, Button, Card, CardContent, Input } from "../../components/ui";
import { statusLabel, statusTone } from "./utils";

export default function AssetsTab({
  assets,
  assetForm,
  setAssetForm,
  certForm,
  setCertForm,
  onCreateAsset,
  onUploadCert,
  onPreUse,
}) {
  return (
    <div className="space-y-4">
      <Card>
        <CardContent className="space-y-3 pt-6">
          <h2 className="font-medium">新建台账</h2>
          <form className="grid gap-3 md:grid-cols-3" onSubmit={onCreateAsset}>
            <Input
              placeholder="资产编号"
              value={assetForm.asset_no}
              onChange={(e) =>
                setAssetForm((s) => ({ ...s, asset_no: e.target.value }))
              }
              required
            />
            <Input
              placeholder="名称"
              value={assetForm.name}
              onChange={(e) =>
                setAssetForm((s) => ({ ...s, name: e.target.value }))
              }
              required
            />
            <select
              className="h-10 rounded-md border px-3 text-sm"
              value={assetForm.ownership_type}
              onChange={(e) =>
                setAssetForm((s) => ({
                  ...s,
                  ownership_type: e.target.value,
                }))
              }
            >
              <option value="SHARED">研发生产共用</option>
              <option value="RD_ONLY">纯研发</option>
              <option value="PRODUCTION_ONLY">纯生产</option>
            </select>
            <Input
              placeholder="原值"
              value={assetForm.original_value}
              onChange={(e) =>
                setAssetForm((s) => ({
                  ...s,
                  original_value: e.target.value,
                }))
              }
            />
            <Input
              placeholder="残值率"
              value={assetForm.residual_rate}
              onChange={(e) =>
                setAssetForm((s) => ({
                  ...s,
                  residual_rate: e.target.value,
                }))
              }
            />
            <Input
              placeholder="折旧年限"
              value={assetForm.depreciation_years}
              onChange={(e) =>
                setAssetForm((s) => ({
                  ...s,
                  depreciation_years: e.target.value,
                }))
              }
            />
            <Input
              type="date"
              value={assetForm.calibration_valid_until}
              onChange={(e) =>
                setAssetForm((s) => ({
                  ...s,
                  calibration_valid_until: e.target.value,
                }))
              }
            />
            <Button type="submit">创建</Button>
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardContent className="space-y-3 pt-6">
          <h2 className="font-medium">上传校准证书复检</h2>
          <form className="grid gap-3 md:grid-cols-4" onSubmit={onUploadCert}>
            <select
              className="h-10 rounded-md border px-3 text-sm"
              value={certForm.asset_id}
              onChange={(e) =>
                setCertForm((s) => ({ ...s, asset_id: e.target.value }))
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
              placeholder="证书编号"
              value={certForm.certificate_no}
              onChange={(e) =>
                setCertForm((s) => ({
                  ...s,
                  certificate_no: e.target.value,
                }))
              }
              required
            />
            <Input
              type="date"
              value={certForm.calibrated_at}
              onChange={(e) =>
                setCertForm((s) => ({
                  ...s,
                  calibrated_at: e.target.value,
                }))
              }
              required
            />
            <Input
              type="date"
              value={certForm.valid_until}
              onChange={(e) =>
                setCertForm((s) => ({ ...s, valid_until: e.target.value }))
              }
            />
            <Button type="submit">上传并恢复</Button>
          </form>
        </CardContent>
      </Card>

      <div className="overflow-x-auto rounded-md border">
        <table className="min-w-full text-sm">
          <thead className="bg-muted/40 text-left">
            <tr>
              <th className="px-3 py-2">资产编号</th>
              <th className="px-3 py-2">名称</th>
              <th className="px-3 py-2">归属</th>
              <th className="px-3 py-2">有效期</th>
              <th className="px-3 py-2">状态</th>
              <th className="px-3 py-2">操作</th>
            </tr>
          </thead>
          <tbody>
            {assets.map((a) => (
              <tr key={a.id} className="border-t">
                <td className="px-3 py-2">{a.asset_no}</td>
                <td className="px-3 py-2">{a.name}</td>
                <td className="px-3 py-2">{a.ownership_type}</td>
                <td className="px-3 py-2">
                  {a.calibration_valid_until || "-"}
                </td>
                <td className="px-3 py-2">
                  <Badge className={statusTone[a.status] || ""}>
                    {statusLabel[a.status] || a.status}
                    {a.is_locked ? "·锁定" : ""}
                  </Badge>
                </td>
                <td className="px-3 py-2">
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => onPreUse(a.id)}
                  >
                    使用前校验
                  </Button>
                </td>
              </tr>
            ))}
            {!assets.length && (
              <tr>
                <td className="px-3 py-6 text-muted-foreground" colSpan={6}>
                  暂无台账
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
