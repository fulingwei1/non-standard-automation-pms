import { useEffect, useState } from "react";
import { itgcGroupConsolidationApi } from "../api/itgcGroupConsolidation";
import { usePermission } from "../hooks/usePermission";

type TabKey =
  | "changes"
  | "backup"
  | "privileged"
  | "controls"
  | "inventory"
  | "fx"
  | "elim"
  | "checklist";

const TABS: { key: TabKey; label: string }[] = [
  { key: "changes", label: "程序变更" },
  { key: "backup", label: "备份演练" },
  { key: "privileged", label: "特权操作" },
  { key: "controls", label: "IT-01~15" },
  { key: "inventory", label: "存货业财" },
  { key: "fx", label: "外币银行" },
  { key: "elim", label: "合并抵消" },
  { key: "checklist", label: "EQ签审" },
];

const currentPeriod = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
};

const errText = (e: unknown) => {
  const anyErr = e as { response?: { data?: { detail?: string; message?: string } } };
  const v = anyErr?.response?.data?.detail || anyErr?.response?.data?.message;
  return typeof v === "string" ? v : "Request failed";
};

function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export default function ItgcGroupConsolidationPage() {
  const { hasPermission, isLoading } = usePermission();
  const canRead = hasPermission("finance:report:read");
  const [tab, setTab] = useState<TabKey>("changes");
  const [period, setPeriod] = useState(currentPeriod);
  const [items, setItems] = useState<unknown[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const refresh = async () => {
    setError("");
    setBusy(true);
    try {
      if (tab === "changes") {
        const res = await itgcGroupConsolidationApi.listChanges({ page: 1, page_size: 50 });
        setItems(res.data.items || []);
      } else if (tab === "backup") {
        const res = await itgcGroupConsolidationApi.listBackupDrills({
          page: 1,
          page_size: 50,
          alert_only: false,
        });
        setItems(res.data.items || []);
      } else if (tab === "privileged") {
        const res = await itgcGroupConsolidationApi.listPrivilegedOps({
          page: 1,
          page_size: 50,
        });
        setItems(res.data.items || []);
      } else if (tab === "controls") {
        const month = Number(period.slice(5, 7) || "1");
        const quarter = `${period.slice(0, 4)}-Q${Math.ceil(month / 3)}`;
        const res = await itgcGroupConsolidationApi.listControls(quarter);
        setItems(res.data.items || []);
      } else if (tab === "inventory") {
        const res = await itgcGroupConsolidationApi.listInventoryRecons({
          period,
          page: 1,
          page_size: 50,
        });
        setItems(res.data.items || []);
      } else if (tab === "fx") {
        const res = await itgcGroupConsolidationApi.listFxBankRecons({
          period,
          page: 1,
          page_size: 50,
        });
        setItems(res.data.items || []);
      } else if (tab === "elim") {
        const res = await itgcGroupConsolidationApi.listEliminations({
          period,
          page: 1,
          page_size: 50,
        });
        setItems(res.data.items || []);
      } else {
        const res = await itgcGroupConsolidationApi.getChecklist(period);
        setItems(res.data.items || []);
      }
    } catch (e) {
      setError(errText(e));
      setItems([]);
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    if (isLoading || !canRead) return;
    refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tab, period, isLoading, canRead]);

  const onExport = async (format: "json" | "csv") => {
    setError("");
    try {
      if (format === "csv") {
        const res = await itgcGroupConsolidationApi.exportCsv(period);
        downloadBlob(res.data, `itgc_gc_${period}.csv`);
      } else {
        const res = await itgcGroupConsolidationApi.exportJson(period);
        const blob = new Blob([JSON.stringify(res.data, null, 2)], {
          type: "application/json",
        });
        downloadBlob(blob, `itgc_gc_${period}.json`);
      }
    } catch (e) {
      setError(errText(e));
    }
  };

  if (isLoading) return <p className="p-6 text-sm text-slate-600">Checking permissions…</p>;
  if (!canRead) {
    return (
      <div className="p-6">
        <h1 className="text-xl font-semibold">ITGC & Group Consolidation</h1>
        <p className="mt-2 text-sm text-slate-600">
          Missing permission finance:report:read.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-4 p-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">
            ITGC & Group Consolidation Workpapers
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            ZG-047 / ZG-089 / ZG-099~113 / ZG-130~137 audit ledgers
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <label className="text-sm text-slate-600">
            Period
            <input
              className="ml-2 rounded border border-slate-300 px-2 py-1 text-sm"
              value={period}
              onChange={(e) => setPeriod(e.target.value)}
              placeholder="YYYY-MM"
            />
          </label>
          <button
            type="button"
            className="rounded bg-slate-900 px-3 py-1.5 text-sm text-white"
            onClick={() => onExport("json")}
          >
            Export JSON
          </button>
          <button
            type="button"
            className="rounded border border-slate-300 px-3 py-1.5 text-sm"
            onClick={() => onExport("csv")}
          >
            Export CSV
          </button>
        </div>
      </div>

      <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-2">
        {TABS.map((t) => (
          <button
            key={t.key}
            type="button"
            className={
              "rounded px-3 py-1.5 text-sm " +
              (tab === t.key
                ? "bg-slate-900 text-white"
                : "bg-slate-100 text-slate-700 hover:bg-slate-200")
            }
            onClick={() => setTab(t.key)}
          >
            {t.label}
          </button>
        ))}
      </div>

      {error ? (
        <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
          {error}
        </div>
      ) : null}
      {busy ? <p className="text-sm text-slate-500">Loading…</p> : null}

      <div className="overflow-x-auto rounded border border-slate-200">
        <table className="min-w-full text-left text-sm">
          <thead className="bg-slate-50 text-slate-600">
            <tr>
              <th className="px-3 py-2 font-medium">ID / Code</th>
              <th className="px-3 py-2 font-medium">Summary</th>
              <th className="px-3 py-2 font-medium">Status</th>
              <th className="px-3 py-2 font-medium">Amount / Alert</th>
            </tr>
          </thead>
          <tbody>
            {items.length === 0 ? (
              <tr>
                <td className="px-3 py-4 text-slate-500" colSpan={4}>
                  No records
                </td>
              </tr>
            ) : (
              items.map((raw, idx) => {
                const row = raw as Record<string, unknown>;
                const id =
                  row.id ||
                  row.change_no ||
                  row.control_code ||
                  row.item_code ||
                  row.elim_no ||
                  idx;
                const summary =
                  row.title ||
                  row.backup_object ||
                  row.operation_summary ||
                  row.control_name ||
                  row.item_name ||
                  row.entity_name ||
                  row.description ||
                  "-";
                const status =
                  row.status ||
                  row.alert_status ||
                  row.adjust_status ||
                  row.effectiveness ||
                  "-";
                const amount =
                  row.difference_amount ??
                  row.fx_gain_loss_adj ??
                  row.debit_amount ??
                  row.alert_status ??
                  row.remediation_status ??
                  "";
                return (
                  <tr key={String(id)} className="border-t border-slate-100">
                    <td className="px-3 py-2">{String(id)}</td>
                    <td className="px-3 py-2">{String(summary)}</td>
                    <td className="px-3 py-2">{String(status)}</td>
                    <td className="px-3 py-2">{String(amount)}</td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
