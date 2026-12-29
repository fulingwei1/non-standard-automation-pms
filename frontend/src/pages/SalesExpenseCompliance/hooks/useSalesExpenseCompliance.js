import { useCallback, useEffect, useState } from "react";
import { salesExpenseComplianceApi } from "../../../services/api/salesExpenseCompliance";

const emptyForm = () => ({
  expense_type: "TRAVEL",
  expense_date: new Date().toISOString().slice(0, 10),
  amount: "",
  attendee_count: "",
  project_id: "",
  customer_id: "",
  invoice_no: "",
  has_travel_itinerary: false,
  has_travel_approval: false,
  has_intermediary_contract: false,
  has_service_delivery_evidence: false,
  purpose: "",
  exception_reason: "",
});

function currentPeriod() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
}

function errText(error) {
  const detail = error?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (detail?.message) return detail.message;
  return error?.message || "Request failed";
}

export function useSalesExpenseCompliance() {
  const [period, setPeriod] = useState(currentPeriod);
  const [groupBy, setGroupBy] = useState("project");
  const [claims, setClaims] = useState([]);
  const [summary, setSummary] = useState(null);
  const [redlines, setRedlines] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [form, setForm] = useState(emptyForm);
  const [exceptionReason, setExceptionReason] = useState("");
  const [exporting, setExporting] = useState(false);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [claimsRes, summaryRes, redlineRes] = await Promise.all([
        salesExpenseComplianceApi.listClaims({ page: 1, page_size: 50 }),
        salesExpenseComplianceApi.getSummary({ period, group_by: groupBy }),
        salesExpenseComplianceApi.getRedlineQueue({ period, page: 1, page_size: 50 }),
      ]);
      setClaims(claimsRes.data?.items || claimsRes.data?.data?.items || []);
      setSummary(summaryRes.data || summaryRes.data?.data || null);
      setRedlines(redlineRes.data?.items || redlineRes.data?.data?.items || []);
    } catch (e) {
      setError(errText(e));
    } finally {
      setLoading(false);
    }
  }, [period, groupBy]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const createClaim = async () => {
    setError("");
    const payload = {
      ...form,
      amount: form.amount,
      attendee_count: form.attendee_count ? Number(form.attendee_count) : null,
      project_id: form.project_id ? Number(form.project_id) : null,
      customer_id: form.customer_id ? Number(form.customer_id) : null,
    };
    try {
      await salesExpenseComplianceApi.createClaim(payload);
      setForm(emptyForm());
      await loadAll();
    } catch (e) {
      setError(errText(e));
    }
  };

  const submitClaim = async (claimId) => {
    setError("");
    try {
      await salesExpenseComplianceApi.submitClaim(claimId, {
        exception_reason: exceptionReason || undefined,
      });
      setExceptionReason("");
      await loadAll();
    } catch (e) {
      setError(errText(e));
    }
  };

  const approveClaim = async (claimId, approved) => {
    setError("");
    try {
      await salesExpenseComplianceApi.approveClaim(claimId, {
        approved,
        approval_remark: approved ? "Approved" : "Rejected",
      });
      await loadAll();
    } catch (e) {
      setError(errText(e));
    }
  };

  const exportCsv = async () => {
    setExporting(true);
    setError("");
    try {
      const res = await salesExpenseComplianceApi.exportIpoCsv({ period });
      const blob = new Blob([res.data], { type: "text/csv;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `ipo_sales_expense_${period}.csv`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setError(errText(e));
    } finally {
      setExporting(false);
    }
  };

  return {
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
  };
}
