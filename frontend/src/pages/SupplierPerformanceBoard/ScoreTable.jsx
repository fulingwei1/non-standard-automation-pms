import {
  Badge,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "../../components/ui";
import { formatScore, gradeVariant } from "./helpers";

export default function ScoreTable({ rows, emptyText }) {
  if (!rows.length) {
    return <p className="py-6 text-center text-sm text-slate-400">{emptyText}</p>;
  }

  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>排名</TableHead>
          <TableHead>供应商</TableHead>
          <TableHead>综合分</TableHead>
          <TableHead>等级</TableHead>
          <TableHead>准时交付</TableHead>
          <TableHead>来料合格</TableHead>
          <TableHead>订单数</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((row) => (
          <TableRow key={row.vendor_id}>
            <TableCell>{row.rank_no ?? "-"}</TableCell>
            <TableCell>
              <div className="font-medium text-white">{row.vendor_name || "-"}</div>
              <div className="text-xs text-slate-500">{row.vendor_code || ""}</div>
            </TableCell>
            <TableCell>{formatScore(row.overall_score)}</TableCell>
            <TableCell>
              <Badge variant={gradeVariant(row.grade)}>{row.grade || "-"}</Badge>
            </TableCell>
            <TableCell>{formatScore(row.otd_rate)}</TableCell>
            <TableCell>{formatScore(row.iqc_pass_rate)}</TableCell>
            <TableCell>{row.total_orders ?? 0}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}
