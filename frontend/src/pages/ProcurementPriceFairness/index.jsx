/**
 * Procurement price fairness workbench
 * RFQ ledger, three-way / single-source approvals, history deviation alerts, IPO CSV.
 */
import { useState } from "react";
import { Download, RefreshCw } from "lucide-react";
import { PageHeader } from "../../components/layout";
import { Button } from "../../components/ui/button";
import { Badge } from "../../components/ui/badge";
import { procurementPriceFairnessApi } from "../../services/api/procurementPriceFairness";
import {
  APPROVAL_TYPE,
  formatMoney,
  formatRatio,
  statusMeta,
} from "./constants";
import { useProcurementPriceFairness } from "./hooks/useProcurementPriceFairness";
import {
  AwardDialog,
  CreateRfqDialog,
  QuoteDialog,
  SingleSourceDialog,
} from "./RfqDialogs";

export default function ProcurementPriceFairness() {
  const {
    loading,
    error,
    config,
    rfqs,
    approvals,
    alerts,
    history,
    tab,
    setTab,
    reload,
  } = useProcurementPriceFairness();

  const [createOpen, setCreateOpen] = useState(false);
  const [quoteOpen, setQuoteOpen] = useState(null);
  const [awardOpen, setAwardOpen] = useState(null);
  const [singleOpen, setSingleOpen] = useState(null);
  const [saving, setSaving] = useState(false);
  const [createForm, setCreateForm] = useState({
    material_code: "",
    material_name: "",
    specification: "",
    quantity: "1",
    estimated_amount: "10000",
  });
  const [quoteForm, setQuoteForm] = useState({
    supplier_name: "",
    unit_price_untaxed: "",
    unit_price_taxed: "",
    delivery_days: "",
    payment_terms: "",
    brand_model: "",
  });
  const [awardForm, setAwardForm] = useState({ quote_id: "", premium_reason: "" });
  const [singleReason, setSingleReason] = useState("");

  const threshold = config?.comparison_threshold_amount ?? 10000;
  const deviationPct = Number(config?.deviation_ratio_threshold ?? 0.1) * 100;

  const handleExport = () => {
    window.open(procurementPriceFairnessApi.exportUrl(), "_blank");
  };

  const submitCreate = async () => {
    if (!createForm.material_code.trim() || !createForm.material_name.trim()) return;
    try {
      setSaving(true);
      await procurementPriceFairnessApi.createRfq({
        material_code: createForm.material_code.trim(),
        material_name: createForm.material_name.trim(),
        specification: createForm.specification.trim() || null,
        quantity: Number(createForm.quantity) || 1,
        estimated_amount: Number(createForm.estimated_amount) || 0,
      });
      setCreateOpen(false);
      await reload();
    } catch (err) {
      console.error(err);
      alert(err?.response?.data?.detail || err?.message || "Create failed");
    } finally {
      setSaving(false);
    }
  };

  const submitQuote = async () => {
    if (!quoteOpen?.id || !quoteForm.supplier_name.trim()) return;
    try {
      setSaving(true);
      await procurementPriceFairnessApi.addQuote(quoteOpen.id, {
        supplier_name: quoteForm.supplier_name.trim(),
        unit_price_untaxed: Number(quoteForm.unit_price_untaxed) || 0,
        unit_price_taxed: quoteForm.unit_price_taxed
          ? Number(quoteForm.unit_price_taxed)
          : null,
        delivery_days: quoteForm.delivery_days
          ? Number(quoteForm.delivery_days)
          : null,
        payment_terms: quoteForm.payment_terms || null,
        brand_model: quoteForm.brand_model || null,
      });
      setQuoteOpen(null);
      await reload();
    } catch (err) {
      console.error(err);
      alert(err?.response?.data?.detail || err?.message || "Add quote failed");
    } finally {
      setSaving(false);
    }
  };

  const submitSingle = async () => {
    if (!singleOpen?.id || !singleReason.trim()) return;
    try {
      setSaving(true);
      await procurementPriceFairnessApi.submitSingleSource(singleOpen.id, {
        reason: singleReason.trim(),
      });
      setSingleOpen(null);
      setSingleReason("");
      await reload();
    } catch (err) {
      console.error(err);
      alert(err?.response?.data?.detail || err?.message || "Submit failed");
    } finally {
      setSaving(false);
    }
  };

  const submitAward = async () => {
    if (!awardOpen?.id || !awardForm.quote_id) return;
    try {
      setSaving(true);
      const res = await procurementPriceFairnessApi.award(awardOpen.id, {
        quote_id: Number(awardForm.quote_id),
        premium_reason: awardForm.premium_reason || null,
      });
      const data = res?.formatted ?? res?.data?.data ?? res?.data ?? res;
      if (data?.pending_premium_approval) {
        alert("Premium deviation submitted for escalated approval");
      }
      setAwardOpen(null);
      await reload();
    } catch (err) {
      console.error(err);
      const detail = err?.response?.data?.detail;
      alert(
        typeof detail === "object"
          ? detail.message || JSON.stringify(detail)
          : detail || err?.message || "Award failed"
      );
    } finally {
      setSaving(false);
    }
  };

  const decide = async (id, approve) => {
    try {
      setSaving(true);
      await procurementPriceFairnessApi.decideApproval(id, {
        approve,
        decision_note: approve ? "Approved" : "Rejected",
      });
      await reload();
    } catch (err) {
      console.error(err);
      alert(err?.response?.data?.detail || err?.message || "Decision failed");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="采购比价与价格公允性"
        description={`金额 ≥ ${formatMoney(threshold)} 强制三方比价；相对历史均价偏离 > ${deviationPct}% 或非最低价中标须溢价说明与升级审批。`}
        actions={
          <div className="flex gap-2">
            <Button variant="outline" onClick={reload} disabled={loading}>
              <RefreshCw className="mr-1 h-4 w-4" />
              Refresh
            </Button>
            <Button variant="outline" onClick={handleExport}>
              <Download className="mr-1 h-4 w-4" />
              IPO CSV
            </Button>
            <Button onClick={() => setCreateOpen(true)}>New RFQ</Button>
          </div>
        }
      />

      {error ? (
        <div className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      ) : null}

      <div className="flex gap-2 border-b pb-2">
        {[
          ["rfqs", `询比价单 (${rfqs.length})`],
          ["approvals", `特批队列 (${approvals.length})`],
          ["alerts", `偏离预警 (${alerts.length})`],
          ["history", `历史价格库 (${history.length})`],
        ].map(([key, label]) => (
          <button
            key={key}
            type="button"
            className={`rounded-md px-3 py-1.5 text-sm ${
              tab === key
                ? "bg-slate-900 text-white"
                : "bg-slate-100 text-slate-700 hover:bg-slate-200"
            }`}
            onClick={() => setTab(key)}
          >
            {label}
          </button>
        ))}
      </div>

      {loading ? <div className="text-sm text-slate-500">Loading...</div> : null}

      {tab === "rfqs" && !loading ? (
        <div className="overflow-x-auto rounded-md border">
          <table className="min-w-full text-sm">
            <thead className="bg-slate-50 text-left text-slate-600">
              <tr>
                <th className="px-3 py-2">RFQ</th>
                <th className="px-3 py-2">Material</th>
                <th className="px-3 py-2">Amount</th>
                <th className="px-3 py-2">Quotes</th>
                <th className="px-3 py-2">Status</th>
                <th className="px-3 py-2">Actions</th>
              </tr>
            </thead>
            <tbody>
              {rfqs.map((rfq) => {
                const meta = statusMeta(rfq.status);
                return (
                  <tr key={rfq.id} className="border-t">
                    <td className="px-3 py-2 font-mono text-xs">{rfq.rfq_no}</td>
                    <td className="px-3 py-2">
                      <div className="font-medium">{rfq.material_code}</div>
                      <div className="text-slate-500">{rfq.material_name}</div>
                    </td>
                    <td className="px-3 py-2">{formatMoney(rfq.estimated_amount)}</td>
                    <td className="px-3 py-2">{rfq.valid_quote_count ?? 0}</td>
                    <td className="px-3 py-2">
                      <Badge className={`border ${meta.className}`}>{meta.cn}</Badge>
                    </td>
                    <td className="px-3 py-2">
                      <div className="flex flex-wrap gap-1">
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => {
                            setQuoteForm({
                              supplier_name: "",
                              unit_price_untaxed: "",
                              unit_price_taxed: "",
                              delivery_days: "",
                              payment_terms: "",
                              brand_model: "",
                            });
                            setQuoteOpen(rfq);
                          }}
                        >
                          Add quote
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => {
                            setSingleReason("");
                            setSingleOpen(rfq);
                          }}
                        >
                          Single source
                        </Button>
                        <Button
                          size="sm"
                          onClick={() => {
                            setAwardForm({
                              quote_id: String(rfq.quotes?.[0]?.id || ""),
                              premium_reason: "",
                            });
                            setAwardOpen(rfq);
                          }}
                        >
                          Award
                        </Button>
                      </div>
                    </td>
                  </tr>
                );
              })}
              {rfqs.length === 0 ? (
                <tr>
                  <td className="px-3 py-6 text-slate-500" colSpan={6}>
                    No RFQs yet
                  </td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </div>
      ) : null}

      {tab === "approvals" && !loading ? (
        <div className="space-y-3">
          {approvals.map((a) => (
            <div
              key={a.id}
              className="flex flex-wrap items-start justify-between gap-3 rounded-md border px-4 py-3"
            >
              <div>
                <div className="font-medium">
                  {APPROVAL_TYPE[a.approval_type] || a.approval_type} · RFQ #{a.rfq_id}
                </div>
                <div className="mt-1 whitespace-pre-wrap text-sm text-slate-600">
                  {a.reason}
                </div>
              </div>
              <div className="flex gap-2">
                <Button size="sm" disabled={saving} onClick={() => decide(a.id, true)}>
                  Approve
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={saving}
                  onClick={() => decide(a.id, false)}
                >
                  Reject
                </Button>
              </div>
            </div>
          ))}
          {approvals.length === 0 ? (
            <div className="text-sm text-slate-500">No pending approvals</div>
          ) : null}
        </div>
      ) : null}

      {tab === "alerts" && !loading ? (
        <div className="overflow-x-auto rounded-md border">
          <table className="min-w-full text-sm">
            <thead className="bg-slate-50 text-left text-slate-600">
              <tr>
                <th className="px-3 py-2">RFQ</th>
                <th className="px-3 py-2">Material</th>
                <th className="px-3 py-2">Probe / Hist avg</th>
                <th className="px-3 py-2">Deviation</th>
                <th className="px-3 py-2">Premium</th>
              </tr>
            </thead>
            <tbody>
              {alerts.map((a) => (
                <tr key={`${a.rfq_id}-${a.material_code}`} className="border-t">
                  <td className="px-3 py-2 font-mono text-xs">{a.rfq_no}</td>
                  <td className="px-3 py-2">
                    {a.material_code} {a.material_name}
                  </td>
                  <td className="px-3 py-2">
                    {formatMoney(a.probe_unit_price)} /{" "}
                    {formatMoney(a.historical_avg_price)}
                  </td>
                  <td className="px-3 py-2 text-orange-700">
                    {formatRatio(a.deviation_ratio)}
                  </td>
                  <td className="px-3 py-2">{a.premium_reason || "-"}</td>
                </tr>
              ))}
              {alerts.length === 0 ? (
                <tr>
                  <td className="px-3 py-6 text-slate-500" colSpan={5}>
                    No deviation alerts
                  </td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </div>
      ) : null}

      {tab === "history" && !loading ? (
        <div className="overflow-x-auto rounded-md border">
          <table className="min-w-full text-sm">
            <thead className="bg-slate-50 text-left text-slate-600">
              <tr>
                <th className="px-3 py-2">Material</th>
                <th className="px-3 py-2">Spec</th>
                <th className="px-3 py-2">Min</th>
                <th className="px-3 py-2">Weighted avg</th>
                <th className="px-3 py-2">Latest</th>
                <th className="px-3 py-2">Deals</th>
              </tr>
            </thead>
            <tbody>
              {history.map((h) => (
                <tr key={h.id} className="border-t">
                  <td className="px-3 py-2">
                    <div className="font-medium">{h.material_code}</div>
                    <div className="text-slate-500">{h.material_name}</div>
                  </td>
                  <td className="px-3 py-2">{h.specification || "-"}</td>
                  <td className="px-3 py-2">{formatMoney(h.min_unit_price)}</td>
                  <td className="px-3 py-2">{formatMoney(h.weighted_avg_price)}</td>
                  <td className="px-3 py-2">{formatMoney(h.latest_unit_price)}</td>
                  <td className="px-3 py-2">{h.deal_count}</td>
                </tr>
              ))}
              {history.length === 0 ? (
                <tr>
                  <td className="px-3 py-6 text-slate-500" colSpan={6}>
                    No history prices. Award RFQs or rebuild from POs.
                  </td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </div>
      ) : null}

      <CreateRfqDialog
        open={createOpen}
        onOpenChange={setCreateOpen}
        form={createForm}
        setForm={setCreateForm}
        saving={saving}
        onSubmit={submitCreate}
      />
      <QuoteDialog
        open={!!quoteOpen}
        onClose={() => setQuoteOpen(null)}
        form={quoteForm}
        setForm={setQuoteForm}
        saving={saving}
        onSubmit={submitQuote}
      />
      <SingleSourceDialog
        open={!!singleOpen}
        onClose={() => setSingleOpen(null)}
        reason={singleReason}
        setReason={setSingleReason}
        saving={saving}
        onSubmit={submitSingle}
      />
      <AwardDialog
        open={!!awardOpen}
        onClose={() => setAwardOpen(null)}
        rfq={awardOpen}
        form={awardForm}
        setForm={setAwardForm}
        saving={saving}
        onSubmit={submitAward}
      />
    </div>
  );
}
