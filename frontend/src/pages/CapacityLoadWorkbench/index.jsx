/**
 * Engineer capacity load & conflict-prevention workbench.
 * Heatmap / conflicts / what-if / staffing request drawer.
 */
import { useEffect, useState } from "react";
import { PageHeader } from "../../components/layout";
import { Button } from "../../components/ui/button";
import { Badge } from "../../components/ui/badge";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "../../components/ui/card";
import { Input } from "../../components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "../../components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "../../components/ui/table";
import { usePermission } from "../../hooks/usePermission";
import { capacityLoadApi } from "../../services/api/capacityLoad";
import { cn } from "../../lib/utils";

const tabs = [
  { id: "heatmap", label: "Discipline Heatmap" },
  { id: "conflicts", label: "Conflict Alerts" },
  { id: "whatif", label: "What-If Simulator" },
  { id: "staffing", label: "Transfer / Outsource" },
];

const levelClass = {
  GREEN: "bg-emerald-500/20 text-emerald-700",
  YELLOW: "bg-amber-500/20 text-amber-700",
  RED: "bg-rose-500/20 text-rose-700",
};

function errText(e) {
  const v = e?.response?.data?.detail || e?.response?.data?.message;
  return typeof v === "string" ? v : "Request failed";
}

function mondayIso(d = new Date()) {
  const date = new Date(d);
  const day = date.getDay();
  const diff = day === 0 ? -6 : 1 - day;
  date.setDate(date.getDate() + diff);
  return date.toISOString().slice(0, 10);
}

function addDaysIso(iso, days) {
  const date = new Date(`${iso}T00:00:00`);
  date.setDate(date.getDate() + days);
  return date.toISOString().slice(0, 10);
}

function defaultSimForm() {
  const start = mondayIso();
  return {
    discipline: "ELECTRICAL",
    hours_per_week: "20",
    start_week: start,
    end_week: addDaysIso(start, 21),
  };
}

function defaultStaffingForm() {
  const start = mondayIso();
  return {
    request_type: "INTERNAL_TRANSFER",
    discipline: "ELECTRICAL",
    engineer_id: "",
    from_project_id: "",
    to_project_id: "",
    week_start: start,
    week_end: addDaysIso(start, 7),
    hours_per_week: "16",
    estimated_cost: "",
    vendor_name: "",
    reason: "",
    conflict_id: "",
  };
}

export default function CapacityLoadWorkbench() {
  const { hasPermission, isLoading } = usePermission();
  const canRead = hasPermission("capacity_load:read");
  const canWrite = hasPermission("capacity_load:write");
  const canRequest = hasPermission("capacity_load:request");
  const canApprove = hasPermission("capacity_load:approve");

  const [tab, setTab] = useState("heatmap");
  const [weeks, setWeeks] = useState("8");
  const [discipline, setDiscipline] = useState("ALL");
  const [disciplines, setDisciplines] = useState([]);
  const [heatmap, setHeatmap] = useState(null);
  const [conflicts, setConflicts] = useState([]);
  const [whatIf, setWhatIf] = useState(null);
  const [staffing, setStaffing] = useState([]);
  const [message, setMessage] = useState("");
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [simForm, setSimForm] = useState(defaultSimForm);
  const [form, setForm] = useState(defaultStaffingForm);

  const loadHeatmap = async () => {
    const res = await capacityLoadApi.getHeatmap({
      weeks: Number(weeks),
      discipline: discipline === "ALL" ? undefined : discipline,
    });
    setHeatmap(res.data || res);
  };

  const loadConflicts = async () => {
    const res = await capacityLoadApi.listConflicts({});
    setConflicts(res.data?.items || res.items || []);
  };

  const loadStaffing = async () => {
    const res = await capacityLoadApi.listStaffing({ page: 1, page_size: 50 });
    setStaffing(res.data?.items || res.items || []);
  };

  const refresh = async () => {
    if (!canRead) return;
    try {
      const meta = await capacityLoadApi.getDisciplines();
      setDisciplines(meta.data?.items || meta.items || []);
      await Promise.all([loadHeatmap(), loadConflicts(), loadStaffing()]);
      setMessage("");
    } catch (e) {
      setMessage(errText(e));
    }
  };

  useEffect(() => {
    if (!isLoading && canRead) {
      refresh();
    }
  }, [isLoading, canRead, weeks, discipline]);

  const runDetect = async () => {
    try {
      await capacityLoadApi.detectConflicts({
        weeks: Number(weeks),
        discipline: discipline === "ALL" ? undefined : discipline,
      });
      await loadConflicts();
      setMessage("Conflict detection refreshed");
      setTab("conflicts");
    } catch (e) {
      setMessage(errText(e));
    }
  };

  const runWhatIf = async () => {
    try {
      const res = await capacityLoadApi.runWhatIf({
        start_week: simForm.start_week,
        end_week: simForm.end_week,
        weeks: Number(weeks),
        discipline_hours: [
          {
            discipline: simForm.discipline,
            hours_per_week: Number(simForm.hours_per_week),
          },
        ],
      });
      setWhatIf(res.data || res);
      setTab("whatif");
    } catch (e) {
      setMessage(errText(e));
    }
  };

  const submitStaffing = async () => {
    try {
      await capacityLoadApi.createStaffing({
        request_type: form.request_type,
        discipline: form.discipline,
        engineer_id: form.engineer_id ? Number(form.engineer_id) : undefined,
        from_project_id: form.from_project_id
          ? Number(form.from_project_id)
          : undefined,
        to_project_id: Number(form.to_project_id),
        week_start: form.week_start,
        week_end: form.week_end,
        hours_per_week: Number(form.hours_per_week),
        estimated_cost: form.estimated_cost
          ? Number(form.estimated_cost)
          : undefined,
        vendor_name: form.vendor_name || undefined,
        reason: form.reason,
        conflict_id: form.conflict_id ? Number(form.conflict_id) : undefined,
        idempotency_key: `ui-${Date.now()}-${Math.random().toString(16).slice(2)}`,
      });
      setDrawerOpen(false);
      await Promise.all([loadStaffing(), loadHeatmap(), loadConflicts()]);
      setMessage("Staffing request submitted");
    } catch (e) {
      setMessage(errText(e));
    }
  };

  const approve = async (id, approved) => {
    try {
      await capacityLoadApi.approveStaffing(id, { approved, auto_execute: true });
      await Promise.all([loadStaffing(), loadHeatmap(), loadConflicts()]);
      setMessage(approved ? "Approved and applied" : "Rejected");
    } catch (e) {
      setMessage(errText(e));
    }
  };

  if (isLoading) {
    return <div className="p-6 text-sm text-muted-foreground">Loading...</div>;
  }
  if (!canRead) {
    return (
      <div className="p-6 text-sm text-muted-foreground">
        Missing permission: capacity_load:read
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Engineer Capacity Load Workbench"
        description="Multi-discipline weekly load, schedule conflicts, what-if intake, and transfer/outsource loop"
      />

      {message ? (
        <div className="rounded-md border border-border bg-muted/40 px-3 py-2 text-sm">
          {message}
        </div>
      ) : null}

      <div className="flex flex-wrap items-center gap-3">
        <Select value={weeks} onValueChange={setWeeks}>
          <SelectTrigger className="w-32">
            <SelectValue placeholder="Weeks" />
          </SelectTrigger>
          <SelectContent>
            {[4, 6, 8, 10, 12].map((n) => (
              <SelectItem key={n} value={String(n)}>
                {n} weeks
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Select value={discipline} onValueChange={setDiscipline}>
          <SelectTrigger className="w-44">
            <SelectValue placeholder="Discipline" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="ALL">All disciplines</SelectItem>
            {disciplines.map((d) => (
              <SelectItem key={d.code} value={d.code}>
                {d.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        {canWrite ? (
          <Button variant="outline" onClick={runDetect}>
            Detect Conflicts
          </Button>
        ) : null}
        {canRequest ? (
          <Button onClick={() => setDrawerOpen(true)}>New Transfer / Outsource</Button>
        ) : null}
      </div>

      <div className="flex gap-2 border-b border-border pb-2">
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            className={cn(
              "rounded-md px-3 py-1.5 text-sm",
              tab === t.id ? "bg-primary text-primary-foreground" : "hover:bg-muted",
            )}
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === "heatmap" ? (
        <Card>
          <CardHeader>
            <CardTitle>Discipline / Engineer Weekly Load</CardTitle>
          </CardHeader>
          <CardContent className="overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Engineer</TableHead>
                  <TableHead>Discipline</TableHead>
                  {(heatmap?.weeks || []).map((w) => (
                    <TableHead key={w}>{w}</TableHead>
                  ))}
                </TableRow>
              </TableHeader>
              <TableBody>
                {(heatmap?.engineers || []).map((eng) => (
                  <TableRow key={eng.engineer_id}>
                    <TableCell>{eng.engineer_name}</TableCell>
                    <TableCell>{eng.discipline_label || eng.discipline}</TableCell>
                    {(eng.weeks || []).map((cell) => (
                      <TableCell key={cell.week_start}>
                        <span
                          className={cn(
                            "inline-flex rounded px-2 py-0.5 text-xs font-medium",
                            levelClass[cell.load_level],
                          )}
                          title={`${cell.planned_hours}/${cell.available_hours}h`}
                        >
                          {Math.round(cell.load_rate * 100)}%
                        </span>
                      </TableCell>
                    ))}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            {(heatmap?.bottlenecks || []).length > 0 ? (
              <div className="mt-4 space-y-1 text-sm">
                <div className="font-medium">Tightest bottlenecks</div>
                {heatmap.bottlenecks.slice(0, 5).map((b) => (
                  <div key={`${b.discipline}-${b.week_start}`}>
                    {b.discipline_label} @ {b.week_start}:{" "}
                    {Math.round(b.load_rate * 100)}% (+{b.excess_hours}h)
                  </div>
                ))}
              </div>
            ) : null}
          </CardContent>
        </Card>
      ) : null}

      {tab === "conflicts" ? (
        <Card>
          <CardHeader>
            <CardTitle>Open Conflicts</CardTitle>
          </CardHeader>
          <CardContent>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>No.</TableHead>
                  <TableHead>Type</TableHead>
                  <TableHead>Engineer</TableHead>
                  <TableHead>Week</TableHead>
                  <TableHead>Excess</TableHead>
                  <TableHead>Projects</TableHead>
                  <TableHead />
                </TableRow>
              </TableHeader>
              <TableBody>
                {conflicts.map((c) => (
                  <TableRow key={c.id || c.conflict_no}>
                    <TableCell>{c.conflict_no || c.id}</TableCell>
                    <TableCell>
                      <Badge variant="outline">{c.conflict_type}</Badge>
                    </TableCell>
                    <TableCell>{c.engineer_id}</TableCell>
                    <TableCell>{c.week_start}</TableCell>
                    <TableCell>{c.excess_hours}</TableCell>
                    <TableCell>{(c.project_ids || []).join(", ")}</TableCell>
                    <TableCell>
                      {canRequest ? (
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => {
                            setForm((f) => ({
                              ...f,
                              engineer_id: String(c.engineer_id || ""),
                              discipline: c.discipline || f.discipline,
                              conflict_id: String(c.id || ""),
                              week_start: c.week_start || f.week_start,
                              week_end: c.week_start || f.week_end,
                            }));
                            setDrawerOpen(true);
                          }}
                        >
                          Mitigate
                        </Button>
                      ) : null}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      ) : null}

      {tab === "whatif" ? (
        <div className="grid gap-4 lg:grid-cols-[320px_1fr]">
          <Card>
            <CardHeader>
              <CardTitle>Simulate Intake</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              <Select
                value={simForm.discipline}
                onValueChange={(v) => setSimForm((s) => ({ ...s, discipline: v }))}
              >
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {disciplines.map((d) => (
                    <SelectItem key={d.code} value={d.code}>
                      {d.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <Input
                type="number"
                value={simForm.hours_per_week}
                onChange={(e) =>
                  setSimForm((s) => ({ ...s, hours_per_week: e.target.value }))
                }
                placeholder="Hours / week"
              />
              <Input
                type="date"
                value={simForm.start_week}
                onChange={(e) =>
                  setSimForm((s) => ({ ...s, start_week: e.target.value }))
                }
              />
              <Input
                type="date"
                value={simForm.end_week}
                onChange={(e) =>
                  setSimForm((s) => ({ ...s, end_week: e.target.value }))
                }
              />
              <Button onClick={runWhatIf}>Run Simulation</Button>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>
                Result{" "}
                {whatIf ? (
                  <Badge className="ml-2">
                    {whatIf.can_accept_without_breach ? "No breach" : "Breaches"}
                  </Badge>
                ) : null}
              </CardTitle>
            </CardHeader>
            <CardContent>
              {(whatIf?.breaches || []).length === 0 ? (
                <p className="text-sm text-muted-foreground">
                  {whatIf
                    ? "No discipline week exceeds 100% after intake."
                    : "Run a simulation to preview red-line breaches."}
                </p>
              ) : (
                <ul className="space-y-2 text-sm">
                  {whatIf.breaches.map((b) => (
                    <li key={`${b.discipline}-${b.week_start}`}>
                      {b.discipline_label} @ {b.week_start}:{" "}
                      {Math.round(b.load_rate_after * 100)}% (excess {b.excess_hours}h)
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
        </div>
      ) : null}

      {tab === "staffing" ? (
        <Card>
          <CardHeader>
            <CardTitle>Staffing Requests</CardTitle>
          </CardHeader>
          <CardContent>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>No.</TableHead>
                  <TableHead>Type</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Discipline</TableHead>
                  <TableHead>Hours/wk</TableHead>
                  <TableHead>Cost</TableHead>
                  <TableHead />
                </TableRow>
              </TableHeader>
              <TableBody>
                {staffing.map((r) => (
                  <TableRow key={r.id}>
                    <TableCell>{r.request_no}</TableCell>
                    <TableCell>{r.request_type}</TableCell>
                    <TableCell>{r.status}</TableCell>
                    <TableCell>{r.discipline}</TableCell>
                    <TableCell>{r.hours_per_week}</TableCell>
                    <TableCell>{r.estimated_cost ?? "-"}</TableCell>
                    <TableCell className="space-x-2">
                      {canApprove && r.status === "PENDING" ? (
                        <>
                          <Button size="sm" onClick={() => approve(r.id, true)}>
                            Approve
                          </Button>
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => approve(r.id, false)}
                          >
                            Reject
                          </Button>
                        </>
                      ) : null}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      ) : null}

      {drawerOpen ? (
        <div className="fixed inset-0 z-50 flex justify-end bg-black/30">
          <div className="h-full w-full max-w-md space-y-3 overflow-y-auto bg-background p-5 shadow-xl">
            <div className="flex items-center justify-between">
              <h3 className="text-lg font-semibold">Transfer / Outsource</h3>
              <Button variant="ghost" onClick={() => setDrawerOpen(false)}>
                Close
              </Button>
            </div>
            <Select
              value={form.request_type}
              onValueChange={(v) => setForm((f) => ({ ...f, request_type: v }))}
            >
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="INTERNAL_TRANSFER">INTERNAL_TRANSFER</SelectItem>
                <SelectItem value="EXTERNAL_OUTSOURCE">EXTERNAL_OUTSOURCE</SelectItem>
              </SelectContent>
            </Select>
            <Select
              value={form.discipline}
              onValueChange={(v) => setForm((f) => ({ ...f, discipline: v }))}
            >
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {disciplines.map((d) => (
                  <SelectItem key={d.code} value={d.code}>
                    {d.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <Input
              placeholder="Engineer ID"
              value={form.engineer_id}
              onChange={(e) => setForm((f) => ({ ...f, engineer_id: e.target.value }))}
            />
            <Input
              placeholder="From project ID"
              value={form.from_project_id}
              onChange={(e) =>
                setForm((f) => ({ ...f, from_project_id: e.target.value }))
              }
            />
            <Input
              placeholder="To project ID"
              value={form.to_project_id}
              onChange={(e) => setForm((f) => ({ ...f, to_project_id: e.target.value }))}
            />
            <Input
              type="date"
              value={form.week_start}
              onChange={(e) => setForm((f) => ({ ...f, week_start: e.target.value }))}
            />
            <Input
              type="date"
              value={form.week_end}
              onChange={(e) => setForm((f) => ({ ...f, week_end: e.target.value }))}
            />
            <Input
              type="number"
              placeholder="Hours / week"
              value={form.hours_per_week}
              onChange={(e) =>
                setForm((f) => ({ ...f, hours_per_week: e.target.value }))
              }
            />
            {form.request_type === "EXTERNAL_OUTSOURCE" ? (
              <>
                <Input
                  placeholder="Vendor name"
                  value={form.vendor_name}
                  onChange={(e) =>
                    setForm((f) => ({ ...f, vendor_name: e.target.value }))
                  }
                />
                <Input
                  type="number"
                  placeholder="Estimated cost"
                  value={form.estimated_cost}
                  onChange={(e) =>
                    setForm((f) => ({ ...f, estimated_cost: e.target.value }))
                  }
                />
              </>
            ) : null}
            <Input
              placeholder="Reason"
              value={form.reason}
              onChange={(e) => setForm((f) => ({ ...f, reason: e.target.value }))}
            />
            <Button className="w-full" onClick={submitStaffing} disabled={!canRequest}>
              Submit Request
            </Button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
