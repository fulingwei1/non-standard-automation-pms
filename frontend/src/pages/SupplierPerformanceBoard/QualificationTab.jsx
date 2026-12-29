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
import { QUALIFICATION_FIELD_LABELS } from "./helpers";

function QualificationTable({ items }) {
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>供应商</TableHead>
          <TableHead>项目</TableHead>
          <TableHead>到期日</TableHead>
          <TableHead>状态</TableHead>
          <TableHead>合作状态</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {items.map((item) => (
          <TableRow key={`${item.vendor_id}-${item.field}`}>
            <TableCell>
              <div className="font-medium text-white">{item.vendor_name || "-"}</div>
              <div className="text-xs text-slate-500">{item.vendor_code || ""}</div>
            </TableCell>
            <TableCell>{QUALIFICATION_FIELD_LABELS[item.field] || item.field}</TableCell>
            <TableCell>{item.expiry || "-"}</TableCell>
            <TableCell>
              <Badge variant={item.status === "EXPIRED" ? "danger" : "warning"}>
                {item.status === "EXPIRED" ? "已过期" : "即将到期"}
              </Badge>
            </TableCell>
            <TableCell>{item.cooperation_status || "-"}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

export default function QualificationTab({ data }) {
  const items = data?.items || [];

  return (
    <Card hover={false}>
      <CardHeader>
        <CardTitle>
          资质到期提醒
          <span className="ml-2 text-sm font-normal text-slate-400">
            预警天数 {data?.warn_days ?? "-"} · 共 {data?.count ?? items.length} 条
          </span>
        </CardTitle>
      </CardHeader>
      <CardContent>
        {items.length === 0 ? (
          <p className="py-6 text-center text-sm text-slate-400">暂无到期或即将到期的资质</p>
        ) : (
          <QualificationTable items={items} />
        )}
      </CardContent>
    </Card>
  );
}
