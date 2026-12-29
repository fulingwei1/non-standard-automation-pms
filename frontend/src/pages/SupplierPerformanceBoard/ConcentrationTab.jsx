import {
  Badge,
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

function AlertList({ alerts }) {
  if (!alerts.length) {
    return <p className="text-sm text-emerald-300">未触发集中度红线</p>;
  }
  return (
    <ul className="space-y-1 text-sm text-rose-300">
      {alerts.map((alert) => (
        <li key={alert}>{alert}</li>
      ))}
    </ul>
  );
}

function SummaryCards({ data }) {
  return (
    <div className="grid gap-4 md:grid-cols-3">
      <Card hover={false}>
        <CardContent className="pt-5">
          <p className="text-sm text-slate-400">采购总额</p>
          <p className="mt-1 text-xl text-white">{formatCurrency(data?.total_amount || 0)}</p>
        </CardContent>
      </Card>
      <Card hover={false}>
        <CardContent className="pt-5">
          <p className="text-sm text-slate-400">前五大占比</p>
          <p className="mt-1 text-xl text-white">{formatPct(data?.top5_share_pct)}</p>
          <p className="text-xs text-slate-500">红线 {formatPct(data?.top5_redline_pct)}</p>
        </CardContent>
      </Card>
      <Card hover={false}>
        <CardContent className="pt-5">
          <p className="text-sm text-slate-400">供应商数量</p>
          <p className="mt-1 text-xl text-white">{data?.vendor_count ?? 0}</p>
        </CardContent>
      </Card>
    </div>
  );
}

function VendorTable({ vendors }) {
  if (!vendors.length) {
    return <p className="py-6 text-center text-sm text-slate-400">本期暂无采购集中度数据</p>;
  }
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>排名</TableHead>
          <TableHead>供应商</TableHead>
          <TableHead>金额</TableHead>
          <TableHead>占比</TableHead>
          <TableHead>标记</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {vendors.map((row) => (
          <TableRow key={row.vendor_id}>
            <TableCell>{row.rank}</TableCell>
            <TableCell>
              <div className="font-medium text-white">{row.vendor_name || "-"}</div>
              <div className="text-xs text-slate-500">{row.vendor_code || ""}</div>
            </TableCell>
            <TableCell>{formatCurrency(row.amount || 0)}</TableCell>
            <TableCell>{formatPct(row.share_pct)}</TableCell>
            <TableCell className="space-x-1">
              {row.single_over_redline ? <Badge variant="danger">单家超红线</Badge> : null}
              {row.is_related_party ? <Badge variant="warning">关联方</Badge> : null}
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

export default function ConcentrationTab({ data }) {
  const vendors = data?.top_vendors || [];
  const alerts = data?.alerts || [];

  return (
    <div className="space-y-4">
      <SummaryCards data={data} />
      <Card hover={false}>
        <CardHeader>
          <CardTitle>集中度预警</CardTitle>
        </CardHeader>
        <CardContent>
          <AlertList alerts={alerts} />
        </CardContent>
      </Card>
      <Card hover={false}>
        <CardHeader>
          <CardTitle>前五大 / 头部供应商</CardTitle>
        </CardHeader>
        <CardContent>
          <VendorTable vendors={vendors} />
        </CardContent>
      </Card>
    </div>
  );
}
