import { Button, Input, Label } from "../../components/ui";

const EXPENSE_TYPES = [
  { value: "TRAVEL", label: "Travel" },
  { value: "ENTERTAINMENT", label: "Entertainment" },
  { value: "EXHIBITION", label: "Exhibition" },
  { value: "AFTERSALES_SUBSIDY", label: "Aftersales subsidy" },
  { value: "INTERMEDIARY", label: "Intermediary / tech service" },
];

export default function ClaimForm({ form, setForm, onSubmit }) {
  const set = (key, value) => setForm((prev) => ({ ...prev, [key]: value }));

  return (
    <div className="grid gap-3 md:grid-cols-3">
      <div>
        <Label>Expense type</Label>
        <select
          className="h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
          value={form.expense_type}
          onChange={(e) => set("expense_type", e.target.value)}
          aria-label="Expense type"
        >
          {EXPENSE_TYPES.map((t) => (
            <option key={t.value} value={t.value}>
              {t.label}
            </option>
          ))}
        </select>
      </div>
      <div>
        <Label>Expense date</Label>
        <Input
          type="date"
          value={form.expense_date}
          onChange={(e) => set("expense_date", e.target.value)}
        />
      </div>
      <div>
        <Label>Amount</Label>
        <Input
          type="number"
          step="0.01"
          value={form.amount}
          onChange={(e) => set("amount", e.target.value)}
          placeholder="0.00"
        />
      </div>
      <div>
        <Label>Project ID</Label>
        <Input
          value={form.project_id}
          onChange={(e) => set("project_id", e.target.value)}
          placeholder="Required if no customer"
        />
      </div>
      <div>
        <Label>Customer ID</Label>
        <Input
          value={form.customer_id}
          onChange={(e) => set("customer_id", e.target.value)}
          placeholder="Required if no project"
        />
      </div>
      <div>
        <Label>Invoice no</Label>
        <Input
          value={form.invoice_no}
          onChange={(e) => set("invoice_no", e.target.value)}
        />
      </div>
      <div>
        <Label>Attendee count</Label>
        <Input
          type="number"
          value={form.attendee_count}
          onChange={(e) => set("attendee_count", e.target.value)}
        />
      </div>
      <div className="md:col-span-2">
        <Label>Purpose</Label>
        <Input
          value={form.purpose}
          onChange={(e) => set("purpose", e.target.value)}
        />
      </div>
      <label className="flex items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={form.has_travel_itinerary}
          onChange={(e) => set("has_travel_itinerary", e.target.checked)}
        />
        Travel itinerary
      </label>
      <label className="flex items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={form.has_travel_approval}
          onChange={(e) => set("has_travel_approval", e.target.checked)}
        />
        Travel approval
      </label>
      <label className="flex items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={form.has_intermediary_contract}
          onChange={(e) => set("has_intermediary_contract", e.target.checked)}
        />
        Intermediary contract
      </label>
      <label className="flex items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={form.has_service_delivery_evidence}
          onChange={(e) => set("has_service_delivery_evidence", e.target.checked)}
        />
        Service delivery evidence
      </label>
      <div className="md:col-span-3">
        <Button type="button" onClick={onSubmit}>
          Create claim
        </Button>
      </div>
    </div>
  );
}
