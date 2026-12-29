import { useCallback, useEffect, useState } from "react";
import {
  Badge,
  Button,
  Card,
  CardContent,
  Input,
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
} from "../../components/ui";
import { warrantySparePartsApi } from "../../services/api/warrantySpareParts";
import {
  money,
  outstandingBalance,
  quoteStatusLabel,
  unwrapList,
  warrantyLabel,
  warrantyTone,
} from "./utils";

const emptyQuoteForm = {
  project_id: "",
  machine_id: "",
  customer_id: "",
  charge_boundary: "BILLABLE_OUT_OF_WARRANTY",
  title: "Paid after-sales quote",
  service_days: "1",
  service_day_price: "1500",
  service_day_cost: "800",
  travel_price: "500",
  travel_cost: "500",
  spare_name: "Nozzle kit",
  spare_qty: "2",
  spare_sale: "300",
  spare_cost: "120",
};

const emptyWearForm = {
  project_id: "",
  machine_id: "",
  part_code: "",
  part_name: "",
  part_category: "NOZZLE",
  replace_cycle_days: "90",
  unit_sale_price: "200",
  unit_cost: "80",
};

export default function WarrantySparePartsWorkbench() {
  const [tab, setTab] = useState("dashboard");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [dashboard, setDashboard] = useState(null);
  const [warranties, setWarranties] = useState([]);
  const [quotes, setQuotes] = useState([]);
  const [reminders, setReminders] = useState([]);
  const [selectedQuote, setSelectedQuote] = useState(null);
  const [syncProjectId, setSyncProjectId] = useState("");
  const [quoteForm, setQuoteForm] = useState(emptyQuoteForm);
  const [wearForm, setWearForm] = useState(emptyWearForm);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [dashRes, warRes, quoteRes, remRes] = await Promise.all([
        warrantySparePartsApi.dashboard({}),
        warrantySparePartsApi.listWarranties({ page: 1, page_size: 50 }),
        warrantySparePartsApi.listQuotes({ page: 1, page_size: 50 }),
        warrantySparePartsApi.listReminders({ status: "OPEN", page: 1, page_size: 50 }),
      ]);
      setDashboard(dashRes?.data || dashRes || null);
      setWarranties(unwrapList(warRes?.data || warRes));
      setQuotes(unwrapList(quoteRes?.data || quoteRes));
      setReminders(unwrapList(remRes?.data || remRes));
    } catch (e) {
      console.error(e);
      setError(e.response?.data?.detail || e.message || "Load failed");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const onSync = async () => {
    if (!syncProjectId) return;
    setError("");
    setMessage("");
    try {
      await warrantySparePartsApi.syncProjectWarranties(Number(syncProjectId), {});
      setMessage(`Synced warranties for project ${syncProjectId}`);
      await loadAll();
    } catch (e) {
      setError(e.response?.data?.detail || "Sync failed");
    }
  };

  const onCreateQuote = async (e) => {
    e.preventDefault();
    setError("");
    setMessage("");
    try {
      const lines = [
        {
          line_type: "SERVICE_DAY",
          item_name: "Service man-day",
          quantity: Number(quoteForm.service_days || 1),
          unit_sale_price: Number(quoteForm.service_day_price || 0),
          unit_cost: Number(quoteForm.service_day_cost || 0),
        },
        {
          line_type: "TRAVEL",
          item_name: "Travel",
          quantity: 1,
          unit_sale_price: Number(quoteForm.travel_price || 0),
          unit_cost: Number(quoteForm.travel_cost || 0),
        },
        {
          line_type: "SPARE_PART",
          item_name: quoteForm.spare_name || "Spare part",
          quantity: Number(quoteForm.spare_qty || 1),
          unit_sale_price: Number(quoteForm.spare_sale || 0),
          unit_cost: Number(quoteForm.spare_cost || 0),
        },
      ];
      await warrantySparePartsApi.createQuote({
        project_id: Number(quoteForm.project_id),
        machine_id: quoteForm.machine_id ? Number(quoteForm.machine_id) : null,
        customer_id: quoteForm.customer_id ? Number(quoteForm.customer_id) : null,
        charge_boundary: quoteForm.charge_boundary,
        title: quoteForm.title,
        lines,
      });
      setMessage("Quote created");
      setQuoteForm(emptyQuoteForm);
      await loadAll();
      setTab("quotes");
    } catch (err) {
      setError(err.response?.data?.detail || "Create quote failed");
    }
  };

  const runQuoteAction = async (action, id) => {
    setError("");
    setMessage("");
    try {
      let res;
      if (action === "send") res = await warrantySparePartsApi.sendQuote(id);
      if (action === "confirm") res = await warrantySparePartsApi.confirmQuote(id);
      if (action === "fulfill") res = await warrantySparePartsApi.fulfillQuote(id);
      if (action === "pay") {
        const quote = quotes.find((q) => q.id === id);
        const amount = outstandingBalance(quote);
        if (amount <= 0) {
          setError("No outstanding balance to collect");
          return;
        }
        res = await warrantySparePartsApi.recordPayment(id, { amount });
      }
      setSelectedQuote(res?.data || res || null);
      setMessage(`Quote ${action} ok`);
      await loadAll();
    } catch (err) {
      setError(err.response?.data?.detail || `Quote ${action} failed`);
    }
  };

  const onCreateWear = async (e) => {
    e.preventDefault();
    setError("");
    setMessage("");
    try {
      await warrantySparePartsApi.createWearPart({
        ...wearForm,
        project_id: Number(wearForm.project_id),
        machine_id: Number(wearForm.machine_id),
        replace_cycle_days: Number(wearForm.replace_cycle_days),
        unit_sale_price: Number(wearForm.unit_sale_price),
        unit_cost: Number(wearForm.unit_cost),
      });
      await warrantySparePartsApi.generateReminders({});
      setMessage("Wear part saved and reminders refreshed");
      setWearForm(emptyWearForm);
      await loadAll();
      setTab("wear");
    } catch (err) {
      setError(err.response?.data?.detail || "Create wear part failed");
    }
  };

  const finance = dashboard?.finance || {};
  const warranty = dashboard?.warranty || {};

  return (
    <div className="space-y-6 p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">Warranty & Spare Parts Profit Desk</h1>
          <p className="text-sm text-muted-foreground">
            Warranty boundary control, paid after-sales quotes, and wear-part repurchase.
          </p>
        </div>
        <Button variant="outline" onClick={loadAll} disabled={loading}>
          {loading ? "Loading..." : "Refresh"}
        </Button>
      </div>

      {error ? <div className="rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-700">{typeof error === "string" ? error : JSON.stringify(error)}</div> : null}
      {message ? <div className="rounded-md border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-700">{message}</div> : null}

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        <Card><CardContent className="pt-6"><div className="text-sm text-muted-foreground">In Warranty</div><div className="text-2xl font-semibold">{warranty.in_warranty ?? 0}</div></CardContent></Card>
        <Card><CardContent className="pt-6"><div className="text-sm text-muted-foreground">Expiring Soon</div><div className="text-2xl font-semibold">{warranty.expiring_soon ?? 0}</div></CardContent></Card>
        <Card><CardContent className="pt-6"><div className="text-sm text-muted-foreground">Free Warranty Expense</div><div className="text-2xl font-semibold">{money(finance.free_warranty_expense)}</div></CardContent></Card>
        <Card><CardContent className="pt-6"><div className="text-sm text-muted-foreground">Paid Net Gross</div><div className="text-2xl font-semibold">{money(finance.net_gross_profit)}</div></CardContent></Card>
      </div>

      <Tabs value={tab} onValueChange={setTab}>
        <TabsList>
          <TabsTrigger value="dashboard">Dashboard</TabsTrigger>
          <TabsTrigger value="warranties">Equipment Warranty</TabsTrigger>
          <TabsTrigger value="quotes">Paid Quotes</TabsTrigger>
          <TabsTrigger value="wear">Wear Parts</TabsTrigger>
        </TabsList>

        <TabsContent value="dashboard" className="space-y-4">
          <Card>
            <CardContent className="space-y-2 pt-6 text-sm">
              <div>Paid revenue: {money(finance.paid_after_sales_revenue)}</div>
              <div>Paid cost: {money(finance.paid_after_sales_cost)}</div>
              <div>After-sales expense (OOW): {money(finance.after_sales_expense)}</div>
              <div className="text-muted-foreground">{finance.accounting_note}</div>
              <div className="pt-2 font-medium">Top faults</div>
              <ul className="list-disc pl-5">
                {(dashboard?.top_faults || []).map((f) => (
                  <li key={f.problem_type}>{f.problem_type}: {f.count}</li>
                ))}
                {(dashboard?.top_faults || []).length === 0 ? <li>No ticket data</li> : null}
              </ul>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="warranties" className="space-y-4">
          <div className="flex flex-wrap gap-2">
            <Input
              className="max-w-xs"
              placeholder="Project ID"
              value={syncProjectId}
              onChange={(e) => setSyncProjectId(e.target.value)}
            />
            <Button onClick={onSync}>Sync project warranties</Button>
          </div>
          <div className="overflow-x-auto rounded-md border">
            <table className="min-w-full text-sm">
              <thead>
                <tr className="border-b bg-muted/40 text-left">
                  <th className="p-2">Machine</th>
                  <th className="p-2">Project</th>
                  <th className="p-2">Start</th>
                  <th className="p-2">End</th>
                  <th className="p-2">Status</th>
                  <th className="p-2">Days</th>
                </tr>
              </thead>
              <tbody>
                {warranties.map((w) => (
                  <tr key={w.id} className="border-b">
                    <td className="p-2">{w.machine_id}</td>
                    <td className="p-2">{w.project_id}</td>
                    <td className="p-2">{w.warranty_start}</td>
                    <td className="p-2">{w.warranty_end}</td>
                    <td className="p-2"><Badge variant={warrantyTone(w.status)}>{warrantyLabel(w.status)}</Badge></td>
                    <td className="p-2">{w.days_to_expiry ?? "-"}</td>
                  </tr>
                ))}
                {warranties.length === 0 ? (
                  <tr><td className="p-3 text-muted-foreground" colSpan={6}>No warranty ledgers yet</td></tr>
                ) : null}
              </tbody>
            </table>
          </div>
        </TabsContent>

        <TabsContent value="quotes" className="space-y-4">
          <Card>
            <CardContent className="pt-6">
              <form className="grid gap-3 md:grid-cols-3" onSubmit={onCreateQuote}>
                <Input placeholder="Project ID" value={quoteForm.project_id} onChange={(e) => setQuoteForm((s) => ({ ...s, project_id: e.target.value }))} required />
                <Input placeholder="Machine ID" value={quoteForm.machine_id} onChange={(e) => setQuoteForm((s) => ({ ...s, machine_id: e.target.value }))} />
                <select className="h-10 rounded-md border px-3 text-sm" value={quoteForm.charge_boundary} onChange={(e) => setQuoteForm((s) => ({ ...s, charge_boundary: e.target.value }))}>
                  <option value="BILLABLE_OUT_OF_WARRANTY">Out of warranty</option>
                  <option value="BILLABLE_MISUSE_OR_CONSUMABLE">Misuse / consumable</option>
                </select>
                <Input placeholder="Service days" value={quoteForm.service_days} onChange={(e) => setQuoteForm((s) => ({ ...s, service_days: e.target.value }))} />
                <Input placeholder="Day sale price" value={quoteForm.service_day_price} onChange={(e) => setQuoteForm((s) => ({ ...s, service_day_price: e.target.value }))} />
                <Input placeholder="Day cost" value={quoteForm.service_day_cost} onChange={(e) => setQuoteForm((s) => ({ ...s, service_day_cost: e.target.value }))} />
                <Input placeholder="Travel sale" value={quoteForm.travel_price} onChange={(e) => setQuoteForm((s) => ({ ...s, travel_price: e.target.value }))} />
                <Input placeholder="Spare name" value={quoteForm.spare_name} onChange={(e) => setQuoteForm((s) => ({ ...s, spare_name: e.target.value }))} />
                <Input placeholder="Spare qty" value={quoteForm.spare_qty} onChange={(e) => setQuoteForm((s) => ({ ...s, spare_qty: e.target.value }))} />
                <Input placeholder="Spare sale" value={quoteForm.spare_sale} onChange={(e) => setQuoteForm((s) => ({ ...s, spare_sale: e.target.value }))} />
                <Input placeholder="Spare cost" value={quoteForm.spare_cost} onChange={(e) => setQuoteForm((s) => ({ ...s, spare_cost: e.target.value }))} />
                <Button type="submit">Create paid quote</Button>
              </form>
            </CardContent>
          </Card>

          <div className="overflow-x-auto rounded-md border">
            <table className="min-w-full text-sm">
              <thead>
                <tr className="border-b bg-muted/40 text-left">
                  <th className="p-2">No</th>
                  <th className="p-2">Status</th>
                  <th className="p-2">Sale</th>
                  <th className="p-2">Cost</th>
                  <th className="p-2">Margin %</th>
                  <th className="p-2">Payment</th>
                  <th className="p-2">Actions</th>
                </tr>
              </thead>
              <tbody>
                {quotes.map((q) => (
                  <tr key={q.id} className="border-b">
                    <td className="p-2">{q.quote_no}</td>
                    <td className="p-2">{quoteStatusLabel(q.status)}</td>
                    <td className="p-2">{money(q.total_sale_amount)}</td>
                    <td className="p-2">{money(q.total_cost_amount)}</td>
                    <td className="p-2">{Number(q.gross_margin_pct || 0).toFixed(2)}</td>
                    <td className="p-2">{q.payment_status}</td>
                    <td className="p-2">
                      <div className="flex flex-wrap gap-1">
                        <Button size="sm" variant="outline" onClick={() => runQuoteAction("send", q.id)}>Send</Button>
                        <Button size="sm" variant="outline" onClick={() => runQuoteAction("confirm", q.id)}>Confirm</Button>
                        <Button size="sm" variant="outline" onClick={() => runQuoteAction("fulfill", q.id)}>Fulfill</Button>
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={outstandingBalance(q) <= 0 || q.status === "CANCELLED"}
                          onClick={() => runQuoteAction("pay", q.id)}
                        >
                          Pay
                        </Button>
                        <Button size="sm" variant="ghost" onClick={() => setSelectedQuote(q)}>Detail</Button>
                      </div>
                    </td>
                  </tr>
                ))}
                {quotes.length === 0 ? (
                  <tr><td className="p-3 text-muted-foreground" colSpan={7}>No paid quotes</td></tr>
                ) : null}
              </tbody>
            </table>
          </div>

          {selectedQuote ? (
            <Card>
              <CardContent className="space-y-2 pt-6 text-sm">
                <div className="font-medium">{selectedQuote.quote_no} · {quoteStatusLabel(selectedQuote.status)}</div>
                <div>Gross profit: {money(selectedQuote.gross_profit)} ({Number(selectedQuote.gross_margin_pct || 0).toFixed(2)}%)</div>
                <div>Boundary: {selectedQuote.charge_boundary}</div>
                <ul className="list-disc pl-5">
                  {(selectedQuote.lines || []).map((line) => (
                    <li key={line.id || `${line.line_type}-${line.item_name}`}>
                      {line.line_type}: {line.item_name} × {line.quantity} = {money(line.sale_amount)}
                    </li>
                  ))}
                </ul>
              </CardContent>
            </Card>
          ) : null}
        </TabsContent>

        <TabsContent value="wear" className="space-y-4">
          <Card>
            <CardContent className="pt-6">
              <form className="grid gap-3 md:grid-cols-3" onSubmit={onCreateWear}>
                <Input placeholder="Project ID" value={wearForm.project_id} onChange={(e) => setWearForm((s) => ({ ...s, project_id: e.target.value }))} required />
                <Input placeholder="Machine ID" value={wearForm.machine_id} onChange={(e) => setWearForm((s) => ({ ...s, machine_id: e.target.value }))} required />
                <Input placeholder="Part code" value={wearForm.part_code} onChange={(e) => setWearForm((s) => ({ ...s, part_code: e.target.value }))} required />
                <Input placeholder="Part name" value={wearForm.part_name} onChange={(e) => setWearForm((s) => ({ ...s, part_name: e.target.value }))} required />
                <Input placeholder="Category" value={wearForm.part_category} onChange={(e) => setWearForm((s) => ({ ...s, part_category: e.target.value }))} />
                <Input placeholder="Cycle days" value={wearForm.replace_cycle_days} onChange={(e) => setWearForm((s) => ({ ...s, replace_cycle_days: e.target.value }))} />
                <Button type="submit">Add wear part</Button>
              </form>
            </CardContent>
          </Card>
          <div className="overflow-x-auto rounded-md border">
            <table className="min-w-full text-sm">
              <thead>
                <tr className="border-b bg-muted/40 text-left">
                  <th className="p-2">Reminder</th>
                  <th className="p-2">Machine</th>
                  <th className="p-2">Due</th>
                  <th className="p-2">Remind</th>
                  <th className="p-2">Status</th>
                  <th className="p-2">Action</th>
                </tr>
              </thead>
              <tbody>
                {reminders.map((r) => (
                  <tr key={r.id} className="border-b">
                    <td className="p-2">{r.id}</td>
                    <td className="p-2">{r.machine_id}</td>
                    <td className="p-2">{r.due_date}</td>
                    <td className="p-2">{r.remind_date}</td>
                    <td className="p-2">{r.status}</td>
                    <td className="p-2">
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={async () => {
                          await warrantySparePartsApi.followReminder(r.id, { note: "Followed from desk" });
                          await loadAll();
                        }}
                      >
                        Follow
                      </Button>
                    </td>
                  </tr>
                ))}
                {reminders.length === 0 ? (
                  <tr><td className="p-3 text-muted-foreground" colSpan={6}>No open repurchase reminders</td></tr>
                ) : null}
              </tbody>
            </table>
          </div>
        </TabsContent>
      </Tabs>
    </div>
  );
}
