import { useCallback, useEffect, useState } from "react";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { Badge } from "../../components/ui/badge";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "../../components/ui/select";
import { assemblyShippingApi } from "../../services/api/assemblyShipping";
import { PACKING_CATEGORIES, SHIPMENT_STATUS_LABEL } from "./constants";

function GateLamp({ ok, label, message }) {
  return (
    <div className="flex items-start gap-2 rounded border px-3 py-2 text-sm">
      <span
        className={`mt-1 h-2.5 w-2.5 shrink-0 rounded-full ${
          ok ? "bg-emerald-500" : "bg-red-500"
        }`}
      />
      <div>
        <div className="font-medium">{label}</div>
        <div className="text-xs text-muted-foreground">{message || "—"}</div>
      </div>
    </div>
  );
}

export default function ShipmentTab({ projectId, canWrite, canOverride }) {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [rows, setRows] = useState([]);
  const [kpi, setKpi] = useState(null);
  const [newProjectId, setNewProjectId] = useState(projectId || "");
  const [selected, setSelected] = useState(null);
  const [gate, setGate] = useState(null);
  const [packForm, setPackForm] = useState({
    category: "MAIN_EQUIPMENT",
    item_name: "",
    box_no: "",
    quantity: "1",
  });
  const [shipForm, setShipForm] = useState({
    carrier_name: "",
    tracking_no: "",
  });
  const [signForm, setSignForm] = useState({ signed_by_name: "", damage_note: "" });
  const [overrideReason, setOverrideReason] = useState("");

  const reload = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const params = {};
      if (projectId) params.project_id = projectId;
      const [listRes, kpiRes] = await Promise.all([
        assemblyShippingApi.listShipments(params),
        assemblyShippingApi.shipmentKpi(params),
      ]);
      setRows(listRes?.data?.items || []);
      setKpi(kpiRes?.data || null);
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || "加载失败");
    } finally {
      setLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    reload();
  }, [reload]);

  const openDetail = async (row) => {
    setSelected(row);
    try {
      const res = await assemblyShippingApi.gatePreview(row.project_id, {
        shipment_id: row.id,
      });
      setGate(res?.data || null);
    } catch {
      setGate(null);
    }
  };

  const handleCreate = async () => {
    if (!newProjectId) return;
    try {
      await assemblyShippingApi.createShipment({
        project_id: Number(newProjectId),
        packing_items: [],
      });
      await reload();
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || "创建失败");
    }
  };

  const runAction = async (fn) => {
    try {
      await fn();
      const detail = selected
        ? (await assemblyShippingApi.getShipment(selected.id))?.data
        : null;
      if (detail) {
        setSelected(detail);
        const res = await assemblyShippingApi.gatePreview(detail.project_id, {
          shipment_id: detail.id,
        });
        setGate(res?.data || null);
      }
      await reload();
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || "操作失败");
    }
  };

  if (loading) {
    return <div className="text-sm text-muted-foreground">Loading shipments…</div>;
  }

  return (
    <div className="space-y-4">
      {error ? (
        <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
          {error}
        </div>
      ) : null}

      {kpi ? (
        <div className="grid gap-3 sm:grid-cols-4">
          <div className="rounded border p-3">
            <div className="text-xs text-muted-foreground">Pending ship</div>
            <div className="text-2xl font-semibold">{kpi.pending_ship}</div>
          </div>
          <div className="rounded border p-3">
            <div className="text-xs text-muted-foreground">In transit</div>
            <div className="text-2xl font-semibold">{kpi.in_transit}</div>
          </div>
          <div className="rounded border p-3">
            <div className="text-xs text-muted-foreground">Signed</div>
            <div className="text-2xl font-semibold">{kpi.signed}</div>
          </div>
          <div className="rounded border p-3">
            <div className="text-xs text-muted-foreground">Field ready</div>
            <div className="text-2xl font-semibold text-emerald-700">{kpi.field_ready}</div>
          </div>
        </div>
      ) : null}

      {canWrite ? (
        <div className="flex flex-wrap items-end gap-2 rounded border p-3">
          <Input
            className="w-36"
            value={newProjectId}
            onChange={(e) => setNewProjectId(e.target.value)}
            placeholder="project id"
          />
          <Button type="button" onClick={handleCreate}>
            Create shipment
          </Button>
        </div>
      ) : null}

      <div className="space-y-2">
        {rows.map((row) => (
          <button
            key={row.id}
            type="button"
            onClick={() => openDetail(row)}
            className={`w-full rounded border p-3 text-left hover:bg-slate-50 ${
              selected?.id === row.id ? "border-slate-800" : ""
            }`}
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-medium">
                {row.shipment_no}
                <span className="ml-2 text-sm text-muted-foreground">
                  Project #{row.project_id}
                </span>
              </span>
              <div className="flex items-center gap-2">
                <Badge variant="secondary">
                  {SHIPMENT_STATUS_LABEL[row.status] || row.status}
                </Badge>
                {row.field_ready ? (
                  <Badge className="bg-emerald-600">Field ready</Badge>
                ) : null}
              </div>
            </div>
            <div className="mt-1 flex gap-3 text-xs text-muted-foreground">
              <span>Tech: {row.tech_gate_passed ? "OK" : "BLOCK"}</span>
              <span>Finance: {row.finance_gate_passed ? "OK" : "BLOCK"}</span>
              {row.tracking_no ? <span>Tracking: {row.tracking_no}</span> : null}
            </div>
          </button>
        ))}
        {rows.length === 0 ? (
          <div className="text-sm text-muted-foreground">No shipment orders yet.</div>
        ) : null}
      </div>

      {selected ? (
        <div className="space-y-3 rounded border p-4">
          <div className="flex items-center justify-between">
            <h3 className="font-medium">{selected.shipment_no} detail</h3>
            <Button
              size="sm"
              variant="outline"
              onClick={async () => {
                const res = await assemblyShippingApi.exportPacking(selected.id, "markdown");
                const content = res?.data?.content || "";
                await navigator.clipboard?.writeText(content);
              }}
            >
              Export packing list
            </Button>
          </div>

          <div className="grid gap-2 sm:grid-cols-2">
            <GateLamp
              ok={selected.tech_gate_passed}
              label="Tech gate (FAT)"
              message={selected.tech_gate_message || gate?.tech?.message}
            />
            <GateLamp
              ok={selected.finance_gate_passed}
              label="Finance gate (delivery payment)"
              message={selected.finance_gate_message || gate?.finance?.message}
            />
          </div>

          <div className="space-y-1 text-sm">
            <div className="font-medium">Packing items</div>
            {(selected.packing_items || []).map((it) => (
              <div key={it.id} className="rounded bg-slate-50 px-2 py-1">
                [{it.category}] {it.box_no || "-"} {it.item_name} × {it.quantity}
              </div>
            ))}
            {(selected.packing_items || []).length === 0 ? (
              <div className="text-muted-foreground">No packing items</div>
            ) : null}
          </div>

          {canWrite && ["DRAFT", "GATE_PASSED", "PACKED"].includes(selected.status) ? (
            <div className="flex flex-wrap items-end gap-2 rounded border p-3">
              <Select
                value={packForm.category}
                onValueChange={(v) => setPackForm({ ...packForm, category: v })}
              >
                <SelectTrigger className="w-44">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {PACKING_CATEGORIES.map((c) => (
                    <SelectItem key={c.value} value={c.value}>
                      {c.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <Input
                className="w-40"
                placeholder="Item name"
                value={packForm.item_name}
                onChange={(e) => setPackForm({ ...packForm, item_name: e.target.value })}
              />
              <Input
                className="w-28"
                placeholder="Box no"
                value={packForm.box_no}
                onChange={(e) => setPackForm({ ...packForm, box_no: e.target.value })}
              />
              <Button
                size="sm"
                onClick={() =>
                  runAction(() =>
                    assemblyShippingApi.addPackingItem(selected.id, {
                      ...packForm,
                      quantity: Number(packForm.quantity || 1),
                    })
                  )
                }
              >
                Add packing item
              </Button>
            </div>
          ) : null}

          {canOverride && selected.status === "DRAFT" ? (
            <div className="flex flex-wrap items-end gap-2 rounded border border-amber-200 bg-amber-50 p-3">
              <Input
                className="min-w-[220px] flex-1"
                placeholder="Finance override reason"
                value={overrideReason}
                onChange={(e) => setOverrideReason(e.target.value)}
              />
              <Button
                size="sm"
                variant="outline"
                onClick={() =>
                  runAction(() =>
                    assemblyShippingApi.financeOverride(selected.id, {
                      reason: overrideReason,
                    })
                  )
                }
              >
                Approve finance override
              </Button>
            </div>
          ) : null}

          {canWrite ? (
            <div className="flex flex-wrap gap-2">
              {selected.status === "DRAFT" ? (
                <Button
                  size="sm"
                  onClick={() => runAction(() => assemblyShippingApi.passGate(selected.id))}
                >
                  Pass dual gate
                </Button>
              ) : null}
              {selected.status === "GATE_PASSED" ? (
                <Button
                  size="sm"
                  onClick={() => runAction(() => assemblyShippingApi.markPacked(selected.id))}
                >
                  Mark packed
                </Button>
              ) : null}
              {selected.status === "PACKED" ? (
                <div className="flex flex-wrap items-end gap-2">
                  <Input
                    className="w-36"
                    placeholder="Carrier"
                    value={shipForm.carrier_name}
                    onChange={(e) =>
                      setShipForm({ ...shipForm, carrier_name: e.target.value })
                    }
                  />
                  <Input
                    className="w-40"
                    placeholder="Tracking no"
                    value={shipForm.tracking_no}
                    onChange={(e) =>
                      setShipForm({ ...shipForm, tracking_no: e.target.value })
                    }
                  />
                  <Button
                    size="sm"
                    onClick={() =>
                      runAction(() => assemblyShippingApi.ship(selected.id, shipForm))
                    }
                  >
                    Confirm ship
                  </Button>
                </div>
              ) : null}
              {selected.status === "SHIPPED" ? (
                <Button
                  size="sm"
                  onClick={() => runAction(() => assemblyShippingApi.arrive(selected.id))}
                >
                  Mark arrived
                </Button>
              ) : null}
              {selected.status === "ARRIVED" ? (
                <div className="flex flex-wrap items-end gap-2">
                  <Input
                    className="w-40"
                    placeholder="Signer name"
                    value={signForm.signed_by_name}
                    onChange={(e) =>
                      setSignForm({ ...signForm, signed_by_name: e.target.value })
                    }
                  />
                  <Input
                    className="w-48"
                    placeholder="Damage / shortage note"
                    value={signForm.damage_note}
                    onChange={(e) =>
                      setSignForm({ ...signForm, damage_note: e.target.value })
                    }
                  />
                  <Button
                    size="sm"
                    onClick={() =>
                      runAction(() =>
                        assemblyShippingApi.sign(selected.id, {
                          ...signForm,
                          create_field_task: true,
                        })
                      )
                    }
                  >
                    Customer sign-off
                  </Button>
                </div>
              ) : null}
            </div>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
