import { Download, RefreshCw, ShieldAlert } from "lucide-react";
import { PageHeader } from "../../components/layout";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Input,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "../../components/ui";
import ClaimForm from "./ClaimForm";
import { useSalesExpenseCompliance } from "./hooks/useSalesExpenseCompliance";

const TYPE_LABELS = {
  TRAVEL: "Travel",
  ENTERTAINMENT: "Entertainment",
  EXHIBITION: "Exhibition",
  AFTERSALES_SUBSIDY: "Aftersales",
  INTERMEDIARY: "Intermediary",
};

export default function SalesExpenseCompliance() {
  const {
    period,
    setPeriod,
    groupBy,
    setGroupBy,
    claims,
    summary,
    redlines,
    loading,
    error,
    form,
    setForm,
    exceptionReason,
    setExceptionReason,
    exporting,
    loadAll,
    createClaim,
    submitClaim,
    approveClaim,
    exportCsv,
  } = useSalesExpenseCompliance();

  return (
    <div className="space-y-6">
      <PageHeader
        title="Sales Expense Compliance"
        description="Project/customer attribution, redline checks, escalated approval, and IPO workpaper CSV export."
        icon={ShieldAlert}
        actions={
          <div className="flex gap-2">
            <Button variant="outline" onClick={loadAll} disabled={loading}>
              <RefreshCw className={`mr-2 h-4 w-4 ${loading ? "animate-spin" : ""}`} />
              Refresh
            </Button>
            <Button onClick={exportCsv} disabled={exporting}>
              <Download className="mr-2 h-4 w-4" />
              Export IPO CSV
            </Button>
          </div>
        }
      />

      {error ? (
        <div className="rounded border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {error}
        </div>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Filters</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-3 md:grid-cols-3">
          <Input
            type="month"
            value={period}
            onChange={(e) => setPeriod(e.target.value)}
            aria-label="Accounting period"
          />
          <select
            className="h-10 rounded-md border border-input bg-background px-3 text-sm"
            value={groupBy}
            onChange={(e) => setGroupBy(e.target.value)}
            aria-label="Group by"
          >
            <option value="project">Group by project</option>
            <option value="customer">Group by customer</option>
          </select>
          <Input
            placeholder="Exception reason for redline submit"
            value={exceptionReason}
            onChange={(e) => setExceptionReason(e.target.value)}
          />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Summary</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-3 md:grid-cols-4 text-sm">
          <div>Period: {summary?.period || "-"}</div>
          <div>Total: {summary?.total_amount ?? "-"}</div>
          <div>Claims: {summary?.claim_count ?? 0}</div>
          <div>Redlines: {summary?.redline_count ?? 0}</div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">New expense claim</CardTitle>
        </CardHeader>
        <CardContent>
          <ClaimForm form={form} setForm={setForm} onSubmit={createClaim} />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Claims</CardTitle>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>No</TableHead>
                <TableHead>Type</TableHead>
                <TableHead>Amount</TableHead>
                <TableHead>Project/Customer</TableHead>
                <TableHead>Status</TableHead>
                <TableHead>Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {claims.map((c) => (
                <TableRow key={c.id}>
                  <TableCell>{c.claim_no}</TableCell>
                  <TableCell>{TYPE_LABELS[c.expense_type] || c.expense_type}</TableCell>
                  <TableCell>{c.amount}</TableCell>
                  <TableCell>
                    {c.project_code || "-"} / {c.customer_name || "-"}
                  </TableCell>
                  <TableCell>
                    <Badge variant={c.has_redline ? "destructive" : "secondary"}>
                      {c.status}
                    </Badge>
                  </TableCell>
                  <TableCell className="space-x-2">
                    {(c.status === "DRAFT" || c.status === "REJECTED") && (
                      <Button size="sm" variant="outline" onClick={() => submitClaim(c.id)}>
                        Submit
                      </Button>
                    )}
                    {(c.status === "SUBMITTED" || c.status === "ESCALATED") && (
                      <>
                        <Button size="sm" onClick={() => approveClaim(c.id, true)}>
                          Approve
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => approveClaim(c.id, false)}
                        >
                          Reject
                        </Button>
                      </>
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Redline alert queue</CardTitle>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>No</TableHead>
                <TableHead>Amount</TableHead>
                <TableHead>Status</TableHead>
                <TableHead>Exception</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {redlines.map((c) => (
                <TableRow key={c.id}>
                  <TableCell>{c.claim_no}</TableCell>
                  <TableCell>{c.amount}</TableCell>
                  <TableCell>{c.status}</TableCell>
                  <TableCell>{c.exception_reason || "-"}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}
