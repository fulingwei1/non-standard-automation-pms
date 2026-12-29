import { useCallback, useEffect, useState } from "react";
import { Button } from "../../components/ui/button";
import { Card, CardContent } from "../../components/ui";
import { outsourcingIqcApi } from "../../services/api/procurement";
import {
  ALERT_LABELS,
  STAGE_LABELS,
  STAGE_ORDER,
  errorText,
  nextStage,
  unwrapList,
} from "./helpers";

export default function ProgressTab({ canCreate }) {
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await outsourcingIqcApi.tracks.list({ page: 1, page_size: 50 });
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

  const handleAdvance = async (row) => {
    const target = nextStage(row.current_stage);
    if (!target) return;
    setMessage("");
    try {
      const payload = { target_stage: target };
      if (row.alert_level === "RED") {
        payload.delay_reason = row.delay_reason || "Overdue advance";
      }
      await outsourcingIqcApi.tracks.advance(row.id, payload);
      setMessage(`Advanced ${row.track_no} to ${STAGE_LABELS[target]}`);
      await load();
    } catch (err) {
      setError(errorText(err));
    }
  };

  const handleRefreshAlerts = async () => {
    try {
      await outsourcingIqcApi.tracks.refreshAlerts();
      setMessage("Alert levels refreshed");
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
        {canCreate ? (
          <Button type="button" variant="outline" onClick={handleRefreshAlerts}>
            Refresh alerts
          </Button>
        ) : null}
        {message ? <span className="text-sm text-emerald-600">{message}</span> : null}
        {error ? <span className="text-sm text-rose-600">{error}</span> : null}
      </div>

      {loading ? <p className="text-slate-500">Loading…</p> : null}

      <div className="space-y-3">
        {rows.map((row) => {
          const stageIdx = STAGE_ORDER.indexOf(row.current_stage);
          const alertClass =
            row.alert_level === "RED"
              ? "border-rose-400 bg-rose-50/40"
              : row.alert_level === "YELLOW"
                ? "border-amber-400 bg-amber-50/40"
                : "border-slate-200";
          return (
            <Card key={row.id} hover={false} className={alertClass}>
              <CardContent className="space-y-3 py-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="font-medium">
                      {row.track_no} · {row.part_name || row.drawing_no || `Order #${row.order_id}`}
                    </div>
                    <div className="text-sm text-slate-500">
                      Promised {row.promised_date} · {ALERT_LABELS[row.alert_level] || row.alert_level}
                      {row.delay_reason ? ` · ${row.delay_reason}` : ""}
                    </div>
                  </div>
                  {canCreate && nextStage(row.current_stage) ? (
                    <Button type="button" size="sm" onClick={() => handleAdvance(row)}>
                      Advance to {STAGE_LABELS[nextStage(row.current_stage)]}
                    </Button>
                  ) : null}
                </div>
                <div className="flex flex-wrap gap-1">
                  {STAGE_ORDER.map((code, idx) => {
                    const done = idx <= stageIdx;
                    return (
                      <span
                        key={code}
                        className={`rounded px-2 py-1 text-xs ${
                          done
                            ? "bg-slate-800 text-white"
                            : "bg-slate-100 text-slate-500"
                        }`}
                      >
                        {STAGE_LABELS[code]}
                      </span>
                    );
                  })}
                </div>
              </CardContent>
            </Card>
          );
        })}
        {!loading && rows.length === 0 ? (
          <p className="text-slate-500">No machining tracks yet.</p>
        ) : null}
      </div>
    </div>
  );
}
