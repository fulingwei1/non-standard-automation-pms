import { useCallback, useEffect, useState } from "react";
import { Button } from "../../components/ui/button";
import { Card, CardContent } from "../../components/ui";
import { Input } from "../../components/ui/input";
import { Label } from "../../components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "../../components/ui/select";
import { Textarea } from "../../components/ui/textarea";
import { outsourcingIqcApi } from "../../services/api/procurement";
import {
  DEFECT_LABELS,
  DISP_LABELS,
  errorText,
  unwrapList,
} from "./helpers";

const EMPTY_DISP = {
  disposition_type: "SUPPLIER_REWORK",
  deviation_note: "",
  rework_requirement: "",
  rework_due_date: "",
  rework_cost: "0",
  cost_amount: "0",
  cost_party: "SUPPLIER",
};

export default function IqcTab({ canCreate, canApprove }) {
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [active, setActive] = useState(null);
  const [form, setForm] = useState(EMPTY_DISP);
  const [sign, setSign] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await outsourcingIqcApi.inspections.list({
        page: 1,
        page_size: 50,
      });
      setRows(unwrapList(res));
    } catch (err) {
      setError(errorText(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const openDisposition = (row) => {
    setActive(row);
    setForm(EMPTY_DISP);
    setSign("");
    setMessage("");
    setError("");
  };

  const submitDisposition = async () => {
    if (!active) return;
    try {
      const payload = {
        disposition_type: form.disposition_type,
        deviation_note: form.deviation_note || null,
        rework_requirement: form.rework_requirement || null,
        rework_due_date: form.rework_due_date || null,
        rework_cost: Number(form.rework_cost || 0),
        cost_amount: Number(form.cost_amount || 0),
        cost_party: form.cost_party,
      };
      await outsourcingIqcApi.inspections.createDisposition(active.id, payload);
      setMessage("Disposition saved");
      setActive(null);
      await load();
    } catch (err) {
      setError(errorText(err));
    }
  };

  const approveConcession = async (dispId) => {
    try {
      await outsourcingIqcApi.dispositions.approveConcession(dispId, {
        engineering_sign: sign,
      });
      setMessage("Concession approved");
      setActive(null);
      await load();
    } catch (err) {
      setError(errorText(err));
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <Button type="button" variant="outline" onClick={load} disabled={loading}>
          Refresh
        </Button>
        {message ? <span className="text-sm text-emerald-600">{message}</span> : null}
        {error ? <span className="text-sm text-rose-600">{error}</span> : null}
      </div>

      <div className="overflow-x-auto rounded border border-slate-200">
        <table className="min-w-full text-sm">
          <thead className="bg-slate-50 text-left">
            <tr>
              <th className="px-3 py-2">Inspection</th>
              <th className="px-3 py-2">Drawing</th>
              <th className="px-3 py-2">Qty</th>
              <th className="px-3 py-2">Result</th>
              <th className="px-3 py-2">Defect</th>
              <th className="px-3 py-2">Disposition</th>
              <th className="px-3 py-2">Action</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id} className="border-t border-slate-100">
                <td className="px-3 py-2">{row.inspection_no}</td>
                <td className="px-3 py-2">
                  {row.drawing_no || "-"}
                  {row.drawing_version ? ` / ${row.drawing_version}` : ""}
                </td>
                <td className="px-3 py-2">
                  {row.qualified_qty}/{row.inspect_qty} (NG {row.rejected_qty})
                </td>
                <td className="px-3 py-2">{row.inspect_result}</td>
                <td className="px-3 py-2">
                  {DEFECT_LABELS[row.defect_category] || row.defect_category || "-"}
                </td>
                <td className="px-3 py-2">
                  {row.disposition
                    ? `${DISP_LABELS[row.disposition.disposition_type] || row.disposition.disposition_type} (${row.disposition.status})`
                    : "-"}
                </td>
                <td className="px-3 py-2">
                  {canCreate && Number(row.rejected_qty) > 0 && !row.disposition ? (
                    <Button type="button" size="sm" variant="outline" onClick={() => openDisposition(row)}>
                      Dispose
                    </Button>
                  ) : null}
                  {canApprove &&
                  row.disposition?.disposition_type === "CONCESSION" &&
                  row.disposition?.status === "PENDING" ? (
                    <Button
                      type="button"
                      size="sm"
                      className="ml-1"
                      onClick={() => openDisposition(row)}
                    >
                      Approve
                    </Button>
                  ) : null}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {!loading && rows.length === 0 ? (
          <p className="p-4 text-slate-500">No IQC inspections yet.</p>
        ) : null}
      </div>

      {active ? (
        <Card hover={false} className="border-slate-300">
          <CardContent className="space-y-3 py-4">
            <div className="font-medium">
              Disposition for {active.inspection_no}
            </div>
            {active.disposition?.disposition_type === "CONCESSION" &&
            active.disposition?.status === "PENDING" &&
            canApprove ? (
              <div className="space-y-2">
                <Label htmlFor="eng-sign">Engineering sign-off</Label>
                <Input
                  id="eng-sign"
                  value={sign}
                  onChange={(e) => setSign(e.target.value)}
                  placeholder="Approver signature"
                />
                <div className="flex gap-2">
                  <Button type="button" onClick={() => approveConcession(active.disposition.id)}>
                    Approve concession
                  </Button>
                  <Button type="button" variant="outline" onClick={() => setActive(null)}>
                    Cancel
                  </Button>
                </div>
              </div>
            ) : (
              <div className="grid gap-3 md:grid-cols-2">
                <div className="space-y-2">
                  <Label>Disposition type</Label>
                  <Select
                    value={form.disposition_type}
                    onValueChange={(v) =>
                      setForm((prev) => ({ ...prev, disposition_type: v }))
                    }
                  >
                    <SelectTrigger>
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {Object.entries(DISP_LABELS).map(([value, label]) => (
                        <SelectItem key={value} value={value}>
                          {label}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-2">
                  <Label>Cost party</Label>
                  <Select
                    value={form.cost_party}
                    onValueChange={(v) =>
                      setForm((prev) => ({ ...prev, cost_party: v }))
                    }
                  >
                    <SelectTrigger>
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="SUPPLIER">Supplier</SelectItem>
                      <SelectItem value="INTERNAL_DESIGN">Internal design</SelectItem>
                      <SelectItem value="SHARED">Shared</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
                {form.disposition_type === "CONCESSION" ? (
                  <div className="space-y-2 md:col-span-2">
                    <Label>Deviation note</Label>
                    <Textarea
                      value={form.deviation_note}
                      onChange={(e) =>
                        setForm((prev) => ({
                          ...prev,
                          deviation_note: e.target.value,
                        }))
                      }
                    />
                  </div>
                ) : null}
                {form.disposition_type === "SUPPLIER_REWORK" ? (
                  <>
                    <div className="space-y-2 md:col-span-2">
                      <Label>Rework requirement</Label>
                      <Textarea
                        value={form.rework_requirement}
                        onChange={(e) =>
                          setForm((prev) => ({
                            ...prev,
                            rework_requirement: e.target.value,
                          }))
                        }
                      />
                    </div>
                    <div className="space-y-2">
                      <Label>Rework due date</Label>
                      <Input
                        type="date"
                        value={form.rework_due_date}
                        onChange={(e) =>
                          setForm((prev) => ({
                            ...prev,
                            rework_due_date: e.target.value,
                          }))
                        }
                      />
                    </div>
                    <div className="space-y-2">
                      <Label>Rework cost</Label>
                      <Input
                        value={form.rework_cost}
                        onChange={(e) =>
                          setForm((prev) => ({
                            ...prev,
                            rework_cost: e.target.value,
                          }))
                        }
                      />
                    </div>
                  </>
                ) : null}
                <div className="space-y-2">
                  <Label>Cost amount</Label>
                  <Input
                    value={form.cost_amount}
                    onChange={(e) =>
                      setForm((prev) => ({
                        ...prev,
                        cost_amount: e.target.value,
                      }))
                    }
                  />
                </div>
                <div className="flex items-end gap-2 md:col-span-2">
                  <Button type="button" onClick={submitDisposition}>
                    Submit
                  </Button>
                  <Button type="button" variant="outline" onClick={() => setActive(null)}>
                    Cancel
                  </Button>
                </div>
              </div>
            )}
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
