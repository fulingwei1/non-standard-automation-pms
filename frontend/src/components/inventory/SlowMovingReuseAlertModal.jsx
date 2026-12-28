import { useMemo, useState } from "react";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "../ui/dialog";
import { inventoryAgingImpairmentApi as invApi } from "../../services/api/inventoryAgingImpairment";

const SKIP_REASONS = [
  { code: "SPEC_MISMATCH", label: "规格型号不符" },
  { code: "WARRANTY", label: "质保/有效期要求" },
  { code: "CUSTOMER_BRAND", label: "客户指定品牌" },
  { code: "QUALITY_RISK", label: "品质风险" },
  { code: "OTHER", label: "其他" },
];

const money = (v) =>
  "¥" +
  Number(v || 0).toLocaleString("zh-CN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });

const errorText = (e) => {
  const v = e.response?.data?.detail || e.response?.data?.message;
  return typeof v === "string" ? v : "操作失败，请重试";
};

const uuid = () =>
  crypto.randomUUID
    ? crypto.randomUUID()
    : "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
        const r = (Math.random() * 16) | 0;
        const v = c === "x" ? r : (r & 0x3) | 0x8;
        return v.toString(16);
      });

/**
 * BOM/采购选料命中呆滞料时的强提示弹窗。
 * - 一键优先领用/预留
 * - 仍需新购（必填不复用原因）
 */
export default function SlowMovingReuseAlertModal({
  open,
  onOpenChange,
  candidates = [],
  demandMaterial = null,
  sourceType = "purchase_request",
  sourceId = null,
  sourceRef = "",
  projectId = null,
  onReserved,
  onSkipped,
}) {
  const [selectedId, setSelectedId] = useState(null);
  const [mode, setMode] = useState("reuse"); // reuse | skip
  const [reasonCode, setReasonCode] = useState("SPEC_MISMATCH");
  const [reasonNote, setReasonNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  const list = useMemo(() => {
    const rows = Array.isArray(candidates) ? candidates : [];
    return rows;
  }, [candidates]);

  const selected =
    list.find((c) => c.stock_id === selectedId) || list[0] || null;

  const close = () => {
    if (busy) return;
    setErr("");
    setMode("reuse");
    setReasonNote("");
    onOpenChange?.(false);
  };

  const reserve = async () => {
    if (!selected || busy) return;
    setBusy(true);
    setErr("");
    try {
      const qty =
        selected.reusable_qty ||
        selected.available_qty ||
        demandMaterial?.quantity ||
        "1";
      const res = await invApi.reserveReuse({
        stock_id: selected.stock_id,
        quantity: String(qty),
        source_type: sourceType,
        source_id: sourceId,
        source_ref: sourceRef || "",
        project_id: projectId,
        note: "选料强提示一键优先领用",
        request_id: uuid(),
      });
      onReserved?.(res.data, selected);
      close();
    } catch (e) {
      setErr(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  const skip = async () => {
    if (!selected || busy) return;
    if (!reasonNote.trim()) {
      setErr("请填写不复用理由后再继续新购");
      return;
    }
    setBusy(true);
    setErr("");
    try {
      const res = await invApi.skipJustification({
        material_code:
          demandMaterial?.material_code || selected.material_code,
        material_id: demandMaterial?.material_id || selected.material_id,
        material_name:
          demandMaterial?.material_name || selected.material_name || "",
        reason_code: reasonCode,
        reason_note: reasonNote.trim(),
        source_type: sourceType,
        source_id: sourceId,
        source_ref: sourceRef || "",
        project_id: projectId,
        candidate_stock_id: selected.stock_id,
        candidate_qty: selected.available_qty || "0",
        candidate_saved_amount: selected.estimated_savings || "0",
        request_id: uuid(),
      });
      onSkipped?.(res.data, selected);
      close();
    } catch (e) {
      setErr(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={(v) => !busy && onOpenChange?.(v)}>
      <DialogContent className="max-w-2xl bg-white text-slate-900">
        <DialogHeader>
          <DialogTitle>仓库已有可用呆滞料 — 请优先领用</DialogTitle>
        </DialogHeader>

        <p className="text-sm text-slate-600">
          检测到可复用呆滞库存。一键预留将锁库并计入降本台账；若必须新购，须填写不复用原因供 IPO
          内控核查。
        </p>

        <div className="max-h-56 overflow-auto rounded border border-slate-200">
          <table className="min-w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-500">
              <tr>
                <th className="p-2">选择</th>
                <th className="p-2">物料</th>
                <th className="p-2">库龄</th>
                <th className="p-2">可用</th>
                <th className="p-2">库位</th>
                <th className="p-2">可省</th>
                <th className="p-2">建议</th>
              </tr>
            </thead>
            <tbody>
              {list.map((c) => (
                <tr
                  key={c.stock_id}
                  className={
                    (selected?.stock_id === c.stock_id
                      ? "bg-amber-50 "
                      : "") + "border-t border-slate-100"
                  }
                >
                  <td className="p-2">
                    <input
                      type="radio"
                      name="slow-moving-candidate"
                      checked={selected?.stock_id === c.stock_id}
                      onChange={() => setSelectedId(c.stock_id)}
                    />
                  </td>
                  <td className="p-2">
                    {c.material_code} {c.material_name}
                    {c.match_type === "SPEC_ALT" ? (
                      <span className="ml-1 text-amber-700">(规格替代)</span>
                    ) : null}
                  </td>
                  <td className="p-2">
                    {c.aging_days}天 / {c.aging_bucket_label}
                  </td>
                  <td className="p-2">{c.available_qty}</td>
                  <td className="p-2">
                    {c.location}
                    {c.batch_number ? ` / ${c.batch_number}` : ""}
                  </td>
                  <td className="p-2">{money(c.estimated_savings)}</td>
                  <td className="p-2">{c.suggested_action_label}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="flex gap-2 text-sm">
          <button
            type="button"
            className={
              "rounded px-3 py-1.5 " +
              (mode === "reuse"
                ? "bg-emerald-700 text-white"
                : "border border-slate-300")
            }
            onClick={() => setMode("reuse")}
          >
            一键优先领用/预留
          </button>
          <button
            type="button"
            className={
              "rounded px-3 py-1.5 " +
              (mode === "skip"
                ? "bg-slate-800 text-white"
                : "border border-slate-300")
            }
            onClick={() => setMode("skip")}
          >
            仍需新购（填原因）
          </button>
        </div>

        {mode === "skip" ? (
          <div className="space-y-2 rounded border border-slate-200 p-3">
            <label className="block text-sm">
              不复用原因码
              <select
                className="mt-1 w-full rounded border border-slate-300 px-2 py-1"
                value={reasonCode}
                onChange={(e) => setReasonCode(e.target.value)}
              >
                {SKIP_REASONS.map((r) => (
                  <option key={r.code} value={r.code}>
                    {r.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="block text-sm">
              说明（必填）
              <textarea
                className="mt-1 w-full rounded border border-slate-300 px-2 py-1"
                rows={3}
                value={reasonNote}
                onChange={(e) => setReasonNote(e.target.value)}
                placeholder="说明为何无法复用该呆滞料…"
              />
            </label>
          </div>
        ) : null}

        {err ? (
          <div className="rounded border border-red-200 bg-red-50 px-2 py-1 text-sm text-red-700">
            {err}
          </div>
        ) : null}

        <DialogFooter className="gap-2">
          <button
            type="button"
            className="rounded border border-slate-300 px-3 py-1.5 text-sm"
            disabled={busy}
            onClick={close}
          >
            取消
          </button>
          {mode === "reuse" ? (
            <button
              type="button"
              className="rounded bg-emerald-700 px-3 py-1.5 text-sm text-white disabled:opacity-50"
              disabled={busy || !selected}
              onClick={reserve}
            >
              确认预留并计入降本
            </button>
          ) : (
            <button
              type="button"
              className="rounded bg-slate-900 px-3 py-1.5 text-sm text-white disabled:opacity-50"
              disabled={busy || !reasonNote.trim()}
              onClick={skip}
            >
              提交原因并继续新购
            </button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
