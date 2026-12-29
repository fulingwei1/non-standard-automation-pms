import { useEffect, useMemo, useState } from "react";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  CardDescription,
} from "../../components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "../../components/ui/table";
import { projectApi, outsourcingApi } from "../../services/api";
import { outsourcingClosedLoopApi } from "../../services/api/procurement";
import { errorText, labelOf, unwrapList, wipBalance } from "./helpers";

const toNameMap = (rows, nameKeys) => {
  const map = {};
  (rows || []).forEach((row) => {
    map[row.id] = nameKeys.map((key) => row[key]).filter(Boolean).join(" ") || `#${row.id}`;
  });
  return map;
};

export default function WipLedgerTab() {
  const [loading, setLoading] = useState(true);
  const [rows, setRows] = useState([]);
  const [projectMap, setProjectMap] = useState({});
  const [vendorMap, setVendorMap] = useState({});
  const [error, setError] = useState("");

  useEffect(() => {
    const load = async () => {
      try {
        setLoading(true);
        const [ledgerRes, projectRes, vendorRes] = await Promise.all([
          outsourcingClosedLoopApi.issues.wipLedger({ page: 1, page_size: 200 }),
          projectApi.list({ page_size: 200 }),
          outsourcingApi.vendors.list({ page_size: 200 }),
        ]);
        setRows(unwrapList(ledgerRes));
        setProjectMap(toNameMap(unwrapList(projectRes), ["project_code", "project_name"]));
        setVendorMap(toNameMap(unwrapList(vendorRes), ["vendor_name"]));
      } catch (err) {
        console.error("Failed to load WIP ledger:", err);
        setError(errorText(err));
      } finally {
        setLoading(false);
      }
    };
    load();
  }, []);

  const visibleRows = useMemo(
    () => (rows || []).filter((row) => wipBalance(row) > 0),
    [rows],
  );

  return (
    <Card>
      <CardHeader>
        <CardTitle>在制发料台账</CardTitle>
        <CardDescription>
          仅显示余额大于 0 的在制物料，并标注项目归属以防串料
        </CardDescription>
      </CardHeader>
      <CardContent>
        {error && (
          <div role="alert" className="text-sm text-red-400 mb-3">
            {error}
          </div>
        )}
        {loading ? (
          <div className="text-center py-8 text-slate-400">加载中...</div>
        ) : visibleRows.length === 0 ? (
          <div className="text-center py-8 text-slate-400">暂无在制发料</div>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>项目归属</TableHead>
                <TableHead>发料单号</TableHead>
                <TableHead>外协商</TableHead>
                <TableHead>图纸号</TableHead>
                <TableHead>件号</TableHead>
                <TableHead>发料数量</TableHead>
                <TableHead>已回数量</TableHead>
                <TableHead>在制余额</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {visibleRows.map((row, index) => (
                <TableRow key={row.issue_item_id || row.id || `${row.project_id}-${index}`}>
                  <TableCell>
                    {row.project_code || ""}{" "}
                    {row.project_name || labelOf(projectMap, row.project_id)}
                  </TableCell>
                  <TableCell className="font-mono text-sm">
                    {row.issue_no || `#${row.issue_id || "-"}`}
                  </TableCell>
                  <TableCell>
                    {row.vendor_name || labelOf(vendorMap, row.vendor_id)}
                  </TableCell>
                  <TableCell>{row.drawing_no || "-"}</TableCell>
                  <TableCell>{row.part_no || "-"}</TableCell>
                  <TableCell>{row.quantity ?? row.issued_qty ?? "-"}</TableCell>
                  <TableCell>{row.returned_qty ?? "-"}</TableCell>
                  <TableCell>{wipBalance(row)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </CardContent>
    </Card>
  );
}
