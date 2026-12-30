import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "../../components/ui";
import { SimpleTable } from "./shared";

export default function BatchesTab({
  canSync,
  busy,
  batches,
  selectedBatch,
  errors,
  onSelectBatch,
  onExportErrors,
  onRerun,
}) {
  return (
    <div className="space-y-4">
      <Card hover={false}>
        <CardHeader>
          <CardTitle className="text-base">批次台账</CardTitle>
        </CardHeader>
        <CardContent>
          <SimpleTable
            columns={[
              { key: "batch_no", label: "批次号" },
              { key: "connector_type", label: "来源" },
              { key: "document_type", label: "单据" },
              {
                key: "status",
                label: "状态",
                render: (r) => <Badge>{r.status}</Badge>,
              },
              {
                key: "counts",
                label: "通过/拦截",
                render: (r) => `${r.cleaned_count}/${r.error_count}`,
              },
              {
                key: "pass_rate_pct",
                label: "通过率",
                render: (r) => `${r.pass_rate_pct ?? 0}%`,
              },
            ]}
            rows={batches}
            empty="暂无批次"
            onRowClick={onSelectBatch}
          />
        </CardContent>
      </Card>

      {selectedBatch && (
        <Card hover={false}>
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle className="text-base">
              脏数据明细 · {selectedBatch.batch_no}
            </CardTitle>
            <div className="flex gap-2">
              <Button size="sm" onClick={onExportErrors}>
                导出 CSV
              </Button>
              {canSync && (
                <Button size="sm" onClick={onRerun} disabled={busy}>
                  修正后重跑
                </Button>
              )}
            </div>
          </CardHeader>
          <CardContent>
            <SimpleTable
              columns={[
                { key: "row_no", label: "行号" },
                { key: "document_no", label: "单号" },
                { key: "error_code", label: "错误码" },
                { key: "error_message", label: "原因" },
                { key: "field_name", label: "字段" },
              ]}
              rows={errors}
              empty="本批次无脏数据"
            />
          </CardContent>
        </Card>
      )}
    </div>
  );
}
