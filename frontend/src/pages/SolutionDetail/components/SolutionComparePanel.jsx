import { useEffect, useState } from "react";
import { GitCompare } from "lucide-react";
import { Card, CardHeader, CardTitle, CardContent } from "../../../components/ui/card";
import { Badge } from "../../../components/ui/badge";
import { Button } from "../../../components/ui/button";
import { cn, formatCurrency } from "../../../lib/utils";
import { presaleApi } from "../../../services/api/presales";

function Delta({ value, money = false }) {
  if (value == null || Number.isNaN(Number(value))) return <span>—</span>;
  const n = Number(value);
  const positive = n > 0;
  const text = money
    ? `${positive ? "+" : ""}${formatCurrency(n)}`
    : `${positive ? "+" : ""}${n.toFixed(2)}%`;
  return (
    <span className={cn(positive ? "text-amber-400" : n < 0 ? "text-emerald-400" : "text-slate-400")}>
      {text}
    </span>
  );
}

function StationBlock({ title, items, tone }) {
  if (!items?.length) return null;
  return (
    <div className="space-y-3">
      <h4 className="text-sm font-medium text-slate-300">
        {title} · {items.length}
      </h4>
      {items.map((station) => (
        <div
          key={station.station_group}
          className={cn(
            "rounded-lg border px-3 py-2 space-y-2",
            tone === "add" && "border-emerald-500/30 bg-emerald-500/5",
            tone === "remove" && "border-orange-500/30 bg-orange-500/5",
            tone === "change" && "border-amber-500/30 bg-amber-500/5",
          )}
        >
          <div className="flex items-center justify-between gap-2">
            <Badge variant="outline">{station.station_group}</Badge>
            <Delta value={station.cost_delta} money />
          </div>
          {station.added_items?.length > 0 && (
            <small className="block text-emerald-400">
              新增 {station.added_items.map((i) => i.item_name).join("、")}
            </small>
          )}
          {station.removed_items?.length > 0 && (
            <small className="block text-orange-400">
              删除 {station.removed_items.map((i) => i.item_name).join("、")}
            </small>
          )}
          {station.modified_items?.length > 0 && (
            <ul className="text-xs text-slate-400 space-y-1">
              {station.modified_items.map((m) => (
                <li key={m.item_name}>
                  变更 {m.item_name}{" "}
                  <Delta value={m.amount_delta} money />
                </li>
              ))}
            </ul>
          )}
          {station.items?.length > 0 && tone !== "change" && (
            <small className="block text-slate-500">
              {station.items.map((i) => i.item_name).join("、")}
            </small>
          )}
        </div>
      ))}
    </div>
  );
}

export function SolutionComparePanel({ solution }) {
  const [timeline, setTimeline] = useState([]);
  const [leftId, setLeftId] = useState("");
  const [rightId, setRightId] = useState(String(solution?.id || ""));
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!solution?.id) return;
    let cancelled = false;
    setLoading(true);
    setError("");
    presaleApi.solutions
      .compare(solution.id)
      .then((res) => {
        if (cancelled) return;
        const payload = res?.data?.data || res?.data || res;
        setData(payload);
        const versions = payload?.timeline || [];
        setTimeline(versions);
        setRightId(String(payload?.current_version?.id || solution.id));
        setLeftId(
          String(
            payload?.compare_version?.id ||
              solution.parentId ||
              solution.parent_id ||
              "",
          ),
        );
      })
      .catch((err) => {
        if (cancelled) return;
        const detail =
          err?.response?.data?.detail ||
          err?.response?.data?.message ||
          err?.message ||
          "加载对比失败";
        // 无父版本时接口返回 400，仍可手动选版本
        setError(typeof detail === "string" ? detail : "加载对比失败");
        if (solution.versionHistory?.length) {
          setTimeline(
            solution.versionHistory.map((v, i) => ({
              id: v.id || solution.id - i,
              version: v.version,
              name: v.changes || v.version,
            })),
          );
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [solution?.id]);

  async function runCompare() {
    if (!rightId || !leftId || leftId === rightId) {
      setError("请选择两个不同的版本");
      return;
    }
    setLoading(true);
    setError("");
    try {
      const res = await presaleApi.solutions.compare(rightId, leftId);
      const payload = res?.data?.data || res?.data || res;
      setData(payload);
      if (payload?.timeline?.length) setTimeline(payload.timeline);
    } catch (err) {
      setError(
        err?.response?.data?.detail ||
          err?.response?.data?.message ||
          err?.message ||
          "对比失败",
      );
    } finally {
      setLoading(false);
    }
  }

  const byStation = data?.diff?.by_station;
  const summary = byStation?.summary || data?.diff?.summary;

  return (
    <Card className="bg-surface-100/50 backdrop-blur-lg border border-white/5">
      <CardHeader>
        <CardTitle className="text-lg flex items-center gap-2">
          <GitCompare className="w-5 h-5 text-primary" />
          版本对比（工站 / 成本项）
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="flex flex-wrap items-end gap-3">
          <label className="text-sm text-slate-400">
            基准版本
            <select
              className="mt-1 block rounded-md border border-white/10 bg-slate-900 px-2 py-1.5 text-sm"
              value={leftId}
              onChange={(e) => setLeftId(e.target.value)}
            >
              <option value="">请选择</option>
              {timeline.map((v) => (
                <option key={`l-${v.id}`} value={v.id}>
                  {v.version} · {v.name || v.id}
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm text-slate-400">
            对比版本
            <select
              className="mt-1 block rounded-md border border-white/10 bg-slate-900 px-2 py-1.5 text-sm"
              value={rightId}
              onChange={(e) => setRightId(e.target.value)}
            >
              <option value="">请选择</option>
              {timeline.map((v) => (
                <option key={`r-${v.id}`} value={v.id}>
                  {v.version} · {v.name || v.id}
                </option>
              ))}
            </select>
          </label>
          <Button size="sm" disabled={loading} onClick={runCompare}>
            {loading ? "对比中…" : "开始对比"}
          </Button>
        </div>

        {error && (
          <p className="text-sm text-amber-400" role="alert">
            {error}
          </p>
        )}

        {summary && (
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <div className="rounded-lg border border-white/5 p-3">
              <div className="text-xs text-slate-500">成本变化</div>
              <div className="text-lg font-semibold">
                <Delta value={summary.cost_delta} money />
              </div>
            </div>
            <div className="rounded-lg border border-white/5 p-3">
              <div className="text-xs text-slate-500">售价变化</div>
              <div className="text-lg font-semibold">
                <Delta value={summary.price_delta} money />
              </div>
            </div>
            <div className="rounded-lg border border-white/5 p-3">
              <div className="text-xs text-slate-500">毛利率变化</div>
              <div className="text-lg font-semibold">
                <Delta value={summary.margin_pct_delta} />
              </div>
            </div>
            <div className="rounded-lg border border-white/5 p-3">
              <div className="text-xs text-slate-500">工站增/删/改</div>
              <div className="text-lg font-semibold text-slate-200">
                {summary.added_station_count || 0}/
                {summary.removed_station_count || 0}/
                {summary.changed_station_count || 0}
              </div>
            </div>
          </div>
        )}

        {byStation && (
          <div className="space-y-4">
            <StationBlock
              title="新增工站"
              items={byStation.added_stations}
              tone="add"
            />
            <StationBlock
              title="删减工站"
              items={byStation.removed_stations}
              tone="remove"
            />
            <StationBlock
              title="变更工站"
              items={byStation.changed_stations}
              tone="change"
            />
          </div>
        )}

        {data?.diff && (
          <div className="space-y-2">
            <h4 className="text-sm font-medium text-slate-300">成本项名称对比</h4>
            <p className="text-xs text-slate-500">
              新增 {data.diff.summary?.added_count || 0} · 删除{" "}
              {data.diff.summary?.removed_count || 0} · 修改{" "}
              {data.diff.summary?.modified_count || 0}
            </p>
            <ul className="text-sm space-y-1 text-slate-400">
              {(data.diff.added || []).slice(0, 8).map((row) => (
                <li key={`a-${row.item?.item_name}`} className="text-emerald-400">
                  + {row.item?.item_name}
                </li>
              ))}
              {(data.diff.removed || []).slice(0, 8).map((row) => (
                <li key={`r-${row.item?.item_name}`} className="text-orange-400">
                  − {row.item?.item_name}
                </li>
              ))}
              {(data.diff.modified || [])
                .filter((m) => String(m.field || "").startsWith("cost_item:"))
                .slice(0, 8)
                .map((row) => (
                  <li key={`m-${row.field}`} className="text-amber-400">
                    ~ {String(row.field).replace("cost_item:", "")}
                  </li>
                ))}
            </ul>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
