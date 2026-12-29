import {
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "../../components/ui";
import { formatCurrency } from "../../lib/utils";
import { formatPct } from "./helpers";

function RelatedTable({ items }) {
  if (!items.length) {
    return <p className="py-6 text-center text-sm text-slate-400">本期无关联方采购</p>;
  }
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>供应商</TableHead>
          <TableHead>关联类型</TableHead>
          <TableHead>金额</TableHead>
          <TableHead>说明</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {items.map((row) => (
          <TableRow key={row.vendor_id}>
            <TableCell>
              <div className="font-medium text-white">{row.vendor_name || "-"}</div>
              <div className="text-xs text-slate-500">{row.vendor_code || ""}</div>
            </TableCell>
            <TableCell>{row.related_party_type || "-"}</TableCell>
            <TableCell>{formatCurrency(row.amount || 0)}</TableCell>
            <TableCell>{row.related_party_note || "-"}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

function AnomalyTable({ items }) {
  if (!items.length) {
    return <p className="py-6 text-center text-sm text-slate-400">未发现跨供应商单价异常</p>;
  }
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>物料</TableHead>
          <TableHead>最低价</TableHead>
          <TableHead>最高价</TableHead>
          <TableHead>价差倍数</TableHead>
          <TableHead>供应商数</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {items.map((row) => (
          <TableRow key={row.material_key}>
            <TableCell>{row.material_key}</TableCell>
            <TableCell>{formatCurrency(row.min_price || 0)}</TableCell>
            <TableCell>{formatCurrency(row.max_price || 0)}</TableCell>
            <TableCell>{row.ratio ?? "-"}</TableCell>
            <TableCell>{row.supplier_count ?? 0}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

export default function RelatedPartyTab({ related, anomalies, exporting, onExport }) {
  const relatedItems = related?.items || [];
  const anomalyItems = anomalies?.items || [];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="text-sm text-slate-300">
          关联方 {related?.related_party_count ?? 0} 家 · 金额{" "}
          {formatCurrency(related?.related_party_amount || 0)} · 占比{" "}
          {formatPct(related?.share_pct)}
        </div>
        <Button variant="secondary" onClick={onExport} disabled={exporting}>
          {exporting ? "导出中..." : "导出 IPO 尽调 CSV"}
        </Button>
      </div>
      <Card hover={false}>
        <CardHeader>
          <CardTitle>关联方核查</CardTitle>
        </CardHeader>
        <CardContent>
          <RelatedTable items={relatedItems} />
        </CardContent>
      </Card>
      <Card hover={false}>
        <CardHeader>
          <CardTitle>
            单价异常
            <span className="ml-2 text-sm font-normal text-slate-400">
              阈值 {anomalies?.anomaly_ratio ?? "-"} · 共 {anomalies?.count ?? anomalyItems.length} 条
            </span>
          </CardTitle>
        </CardHeader>
        <CardContent>
          <AnomalyTable items={anomalyItems} />
        </CardContent>
      </Card>
    </div>
  );
}
