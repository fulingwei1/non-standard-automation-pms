/**
 * IPO Internal Control Module 4
 * Distributor sell-through + spare-part / trade revenue control
 * ZG-069 / ZG-075 / ZG-076 / ZG-084
 */

import { useEffect, useState } from "react";
import { AlertTriangle, Download, RefreshCw } from "lucide-react";
import { PageHeader } from "../components/layout";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "../components/ui";
import { distributorTradeControlApi } from "../services/api/distributorTradeControl";

type ListPayload = {
  items?: Record<string, unknown>[];
  data?: { items?: Record<string, unknown>[] };
};

const extractItems = (response: unknown): Record<string, unknown>[] => {
  const payload = (response as { data?: ListPayload })?.data || (response as ListPayload);
  if (Array.isArray(payload?.items)) return payload.items;
  if (Array.isArray(payload?.data?.items)) return payload.data.items;
  return [];
};

const alertBadge = (level: unknown) => {
  if (level === "RED") {
    return <Badge variant="destructive">RED</Badge>;
  }
  return <Badge variant="secondary">OK</Badge>;
};

export default function DistributorTradeControlPage() {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [distributors, setDistributors] = useState<Record<string, unknown>[]>([]);
  const [sellthrough, setSellthrough] = useState<Record<string, unknown>[]>([]);
  const [spareParts, setSpareParts] = useState<Record<string, unknown>[]>([]);
  const [trades, setTrades] = useState<Record<string, unknown>[]>([]);

  const loadAll = async () => {
    setLoading(true);
    setError(null);
    try {
      const [dRes, sRes, spRes, tRes] = await Promise.all([
        distributorTradeControlApi.listDistributors({ page: 1, page_size: 50 }),
        distributorTradeControlApi.listSellthroughReports({ page: 1, page_size: 50 }),
        distributorTradeControlApi.listSparePartOrders({ page: 1, page_size: 50 }),
        distributorTradeControlApi.listTradeTransactions({ page: 1, page_size: 50 }),
      ]);
      setDistributors(extractItems(dRes));
      setSellthrough(extractItems(sRes));
      setSpareParts(extractItems(spRes));
      setTrades(extractItems(tRes));
    } catch (err) {
      console.error("Failed to load distributor/trade control data:", err);
      setError("Failed to load data. Please retry.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleExport = async (reportType: string) => {
    try {
      const res = await distributorTradeControlApi.exportAuditEvidence({
        report_type: reportType,
        format: "json",
      });
      const blob = new Blob([JSON.stringify(res.data, null, 2)], {
        type: "application/json",
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${reportType}.json`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      console.error("Export failed:", err);
      setError("Export failed.");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Distributor / Trade IPO Control"
        description="ZG-069 sell-through, ZG-075 spare-part gates, ZG-076/084 trade principal vs agent"
      />

      <div className="flex flex-wrap gap-2">
        <Button variant="outline" onClick={loadAll} disabled={loading}>
          <RefreshCw className="mr-2 h-4 w-4" />
          Refresh
        </Button>
        <Button
          variant="outline"
          onClick={() => handleExport("sellthrough_summary")}
        >
          <Download className="mr-2 h-4 w-4" />
          Sell-through Export
        </Button>
        <Button
          variant="outline"
          onClick={() => handleExport("spare_part_completeness")}
        >
          <Download className="mr-2 h-4 w-4" />
          Spare-part Export
        </Button>
        <Button
          variant="outline"
          onClick={() => handleExport("trade_method_worksheet")}
        >
          <Download className="mr-2 h-4 w-4" />
          Trade Method Export
        </Button>
      </div>

      {error && (
        <div className="flex items-center gap-2 text-sm text-red-600">
          <AlertTriangle className="h-4 w-4" />
          {error}
        </div>
      )}

      <Tabs defaultValue="distributors">
        <TabsList>
          <TabsTrigger value="distributors">Distributors</TabsTrigger>
          <TabsTrigger value="sellthrough">Sell-through</TabsTrigger>
          <TabsTrigger value="spare">Spare Parts</TabsTrigger>
          <TabsTrigger value="trade">Trade</TabsTrigger>
        </TabsList>

        <TabsContent value="distributors">
          <Card>
            <CardHeader>
              <CardTitle>Distributor Master (ZG-069)</CardTitle>
            </CardHeader>
            <CardContent>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Code</TableHead>
                    <TableHead>Name</TableHead>
                    <TableHead>Region</TableHead>
                    <TableHead>Mode</TableHead>
                    <TableHead>Rebate</TableHead>
                    <TableHead>Related Party</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {distributors.map((row) => (
                    <TableRow key={String(row.id)}>
                      <TableCell>{String(row.code ?? "")}</TableCell>
                      <TableCell>{String(row.name ?? "")}</TableCell>
                      <TableCell>{String(row.region ?? "-")}</TableCell>
                      <TableCell>{String(row.mode ?? "")}</TableCell>
                      <TableCell>{String(row.rebate_rate ?? "0")}</TableCell>
                      <TableCell>
                        {row.is_related_party ? "Yes" : "No"}
                      </TableCell>
                    </TableRow>
                  ))}
                  {!loading && distributors.length === 0 && (
                    <TableRow>
                      <TableCell colSpan={6}>No distributors yet.</TableCell>
                    </TableRow>
                  )}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="sellthrough">
          <Card>
            <CardHeader>
              <CardTitle>Terminal Sell-through Ledger</CardTitle>
            </CardHeader>
            <CardContent>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Distributor</TableHead>
                    <TableHead>Period</TableHead>
                    <TableHead>Ship</TableHead>
                    <TableHead>Terminal Sales</TableHead>
                    <TableHead>Rate</TableHead>
                    <TableHead>Alert</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {sellthrough.map((row) => (
                    <TableRow key={String(row.id)}>
                      <TableCell>{String(row.distributor_id ?? "")}</TableCell>
                      <TableCell>
                        {String(row.period_year)}-{String(row.period_month)}
                      </TableCell>
                      <TableCell>{String(row.ship_amount ?? "")}</TableCell>
                      <TableCell>
                        {String(row.terminal_sales_amount ?? "")}
                      </TableCell>
                      <TableCell>
                        {String(row.sellthrough_rate ?? "-")}
                      </TableCell>
                      <TableCell>{alertBadge(row.alert_level)}</TableCell>
                    </TableRow>
                  ))}
                  {!loading && sellthrough.length === 0 && (
                    <TableRow>
                      <TableCell colSpan={6}>No sell-through reports.</TableCell>
                    </TableRow>
                  )}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="spare">
          <Card>
            <CardHeader>
              <CardTitle>Spare-part Revenue Gate (ZG-075)</CardTitle>
            </CardHeader>
            <CardContent>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Order</TableHead>
                    <TableHead>Customer</TableHead>
                    <TableHead>Type</TableHead>
                    <TableHead>Amount</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead>Block Reason</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {spareParts.map((row) => (
                    <TableRow key={String(row.id)}>
                      <TableCell>{String(row.order_no ?? "")}</TableCell>
                      <TableCell>{String(row.customer_name ?? "")}</TableCell>
                      <TableCell>{String(row.sale_type ?? "")}</TableCell>
                      <TableCell>{String(row.amount ?? "")}</TableCell>
                      <TableCell>{String(row.revenue_status ?? "")}</TableCell>
                      <TableCell>{String(row.block_reason ?? "-")}</TableCell>
                    </TableRow>
                  ))}
                  {!loading && spareParts.length === 0 && (
                    <TableRow>
                      <TableCell colSpan={6}>No spare-part orders.</TableCell>
                    </TableRow>
                  )}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="trade">
          <Card>
            <CardHeader>
              <CardTitle>Trade Linkage & Gross/Net Method (ZG-076/084)</CardTitle>
            </CardHeader>
            <CardContent>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>SO</TableHead>
                    <TableHead>Customer</TableHead>
                    <TableHead>Margin</TableHead>
                    <TableHead>Recommended</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead>Alert</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {trades.map((row) => (
                    <TableRow key={String(row.id)}>
                      <TableCell>{String(row.sales_order_no ?? "")}</TableCell>
                      <TableCell>{String(row.customer_name ?? "")}</TableCell>
                      <TableCell>
                        {String(row.gross_margin_rate ?? "-")}
                      </TableCell>
                      <TableCell>
                        {String(row.recommended_method ?? "-")}
                      </TableCell>
                      <TableCell>{String(row.revenue_status ?? "")}</TableCell>
                      <TableCell>{alertBadge(row.alert_level)}</TableCell>
                    </TableRow>
                  ))}
                  {!loading && trades.length === 0 && (
                    <TableRow>
                      <TableCell colSpan={6}>No trade transactions.</TableCell>
                    </TableRow>
                  )}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  );
}
