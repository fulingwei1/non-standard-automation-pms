import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { Textarea } from "../../components/ui/textarea";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "../../components/ui/dialog";

export function CreateRfqDialog({
  open,
  onOpenChange,
  form,
  setForm,
  saving,
  onSubmit,
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Create RFQ</DialogTitle>
        </DialogHeader>
        <div className="space-y-3">
          <Input
            placeholder="Material code"
            value={form.material_code}
            onChange={(e) => setForm((p) => ({ ...p, material_code: e.target.value }))}
          />
          <Input
            placeholder="Material name"
            value={form.material_name}
            onChange={(e) => setForm((p) => ({ ...p, material_name: e.target.value }))}
          />
          <Input
            placeholder="Specification"
            value={form.specification}
            onChange={(e) => setForm((p) => ({ ...p, specification: e.target.value }))}
          />
          <Input
            placeholder="Quantity"
            value={form.quantity}
            onChange={(e) => setForm((p) => ({ ...p, quantity: e.target.value }))}
          />
          <Input
            placeholder="Estimated amount"
            value={form.estimated_amount}
            onChange={(e) =>
              setForm((p) => ({ ...p, estimated_amount: e.target.value }))
            }
          />
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button disabled={saving} onClick={onSubmit}>
            Create
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export function QuoteDialog({ open, onClose, form, setForm, saving, onSubmit }) {
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Add supplier quote</DialogTitle>
        </DialogHeader>
        <div className="space-y-3">
          <Input
            placeholder="Supplier name"
            value={form.supplier_name}
            onChange={(e) => setForm((p) => ({ ...p, supplier_name: e.target.value }))}
          />
          <Input
            placeholder="Untaxed unit price"
            value={form.unit_price_untaxed}
            onChange={(e) =>
              setForm((p) => ({ ...p, unit_price_untaxed: e.target.value }))
            }
          />
          <Input
            placeholder="Taxed unit price (optional)"
            value={form.unit_price_taxed}
            onChange={(e) =>
              setForm((p) => ({ ...p, unit_price_taxed: e.target.value }))
            }
          />
          <Input
            placeholder="Delivery days"
            value={form.delivery_days}
            onChange={(e) => setForm((p) => ({ ...p, delivery_days: e.target.value }))}
          />
          <Input
            placeholder="Payment terms"
            value={form.payment_terms}
            onChange={(e) => setForm((p) => ({ ...p, payment_terms: e.target.value }))}
          />
          <Input
            placeholder="Brand / model"
            value={form.brand_model}
            onChange={(e) => setForm((p) => ({ ...p, brand_model: e.target.value }))}
          />
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button disabled={saving} onClick={onSubmit}>
            Save
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export function SingleSourceDialog({
  open,
  onClose,
  reason,
  setReason,
  saving,
  onSubmit,
}) {
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Single-source / designated brand</DialogTitle>
        </DialogHeader>
        <Textarea
          placeholder="Reason required when fewer than 3 valid quotes"
          value={reason}
          onChange={(e) => setReason(e.target.value)}
        />
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button disabled={saving} onClick={onSubmit}>
            Submit approval
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export function AwardDialog({
  open,
  onClose,
  rfq,
  form,
  setForm,
  saving,
  onSubmit,
}) {
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Award RFQ</DialogTitle>
        </DialogHeader>
        <div className="space-y-3">
          <label className="block text-sm text-slate-600">Selected quote</label>
          <select
            className="w-full rounded-md border px-3 py-2 text-sm"
            value={form.quote_id}
            onChange={(e) => setForm((p) => ({ ...p, quote_id: e.target.value }))}
          >
            <option value="">Select...</option>
            {(rfq?.quotes || []).map((q) => (
              <option key={q.id} value={q.id}>
                {q.supplier_name} · {q.unit_price_untaxed}
              </option>
            ))}
          </select>
          <Textarea
            placeholder="Premium reason (required if above hist avg >10% or not lowest)"
            value={form.premium_reason}
            onChange={(e) =>
              setForm((p) => ({ ...p, premium_reason: e.target.value }))
            }
          />
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button disabled={saving} onClick={onSubmit}>
            Award
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
