import { useEffect, useState } from "react";
import { api } from "../../services/api/client";
import { usePermission } from "../../hooks/usePermission";
import { inventoryAgingImpairmentApi as invApi } from "../../services/api/inventoryAgingImpairment";
import SlowMovingReuseAlertModal from "../../components/inventory/SlowMovingReuseAlertModal";
import SlowMovingReuseBanner from "../../components/inventory/SlowMovingReuseBanner";
import {
  Card,
  currentPeriod,
  errorText,
  money,
  prefix,
} from "./helpers";

export default function InventoryAgingImpairment() {
  const { hasPermission, isLoading } = usePermission();
  const [period, setPeriod] = useState(currentPeriod);
  const [summary, setSummary] = useState(null);
  const [worksheets, setWorksheets] = useState([]);
  const [staleItems, setStaleItems] = useState([]);
  const [selected, setSelected] = useState(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [reuseDash, setReuseDash] = useState(null);
  const [reuseModalOpen, setReuseModalOpen] = useState(false);
  const [reuseCandidates, setReuseCandidates] = useState([]);

  const canView = hasPermission("inventory:view");
  const canManage = hasPermission("inventory:update");

  useEffect(() => {
    if (isLoading || !canView) return undefined;
    let cancelled = false;
    const load = async () => {
      setErr("");
      try {
        const asOf = period + "-28";
        const [sumRes, wsRes, staleRes, dashRes] = await Promise.all([
          invApi.summary(asOf),
          invApi.listWorksheets({ period, page: 1, page_size: 20 }),
          invApi.listStaleItems({ period, page: 1, page_size: 50 }),
          invApi.reuseDashboard().catch(() => ({ data: null })),
        ]);
        if (cancelled) return;
        setSummary(sumRes.data);
        setWorksheets(wsRes.data?.items || []);
        setStaleItems(staleRes.data?.items || []);
        setReuseDash(dashRes.data);
      } catch (e) {
        if (!cancelled) setErr(errorText(e));
      }
    };
    load();
    return () => {
      cancelled = true;
    };
  }, [period, isLoading, canView]);

  if (isLoading) return <p className="p-6 text-slate-600">正在核对权限…</p>;
  if (!canView) {
    return (
      <p className="p-6 text-slate-600">
        当前账号缺少库存查看权限，无法打开存货库龄与跌价准备。
      </p>
    );
  }

  const reload = async () => {
    const asOf = period + "-28";
    const [sumRes, wsRes, staleRes, dashRes] = await Promise.all([
      invApi.summary(asOf),
      invApi.listWorksheets({ period, page: 1, page_size: 20 }),
      invApi.listStaleItems({ period, page: 1, page_size: 50 }),
      invApi.reuseDashboard().catch(() => ({ data: null })),
    ]);
    setSummary(sumRes.data);
    setWorksheets(wsRes.data?.items || []);
    setStaleItems(staleRes.data?.items || []);
    setReuseDash(dashRes.data);
  };

  const openReuseForStale = async (item) => {
    try {
      const res = await invApi.matchSlowMoving({
        items: [
          {
            material_id: item.material_id || undefined,
            material_code: item.material_code,
            quantity: item.quantity,
          },
        ],
      });
      const hit = res.data?.items?.[0];
      const rows = [...(hit?.exact || []), ...(hit?.alternatives || [])];
      if (!rows.length) {
        setMsg("未匹配到可用呆滞库存（可能已预留或数量为 0）");
        return;
      }
      setReuseCandidates(rows);
      setReuseModalOpen(true);
    } catch (e) {
      setErr(errorText(e));
    }
  };

  const createDraft = async () => {
    if (!canManage || busy) return;
    setBusy(true);
    setMsg("");
    setErr("");
    try {
      const res = await invApi.createWorksheet({
        period,
        as_of_date: period + "-28",
        note: "IPO 存货跌价准备测算底稿",
      });
      setSelected(res.data);
      setMsg(`已生成底稿 v${res.data.version}`);
      await reload();
    } catch (e) {
      setErr(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  const confirmDraft = async (id) => {
    if (!canManage || busy) return;
    setBusy(true);
    setErr("");
    try {
      const res = await invApi.confirmWorksheet(id, {});
      setSelected(res.data);
      setMsg(`底稿 #${id} 已确认锁定`);
      await reload();
    } catch (e) {
      setErr(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  const openWorksheet = async (id) => {
    try {
      const res = await invApi.getWorksheet(id);
      setSelected(res.data);
    } catch (e) {
      setErr(errorText(e));
    }
  };

  const exportCsv = async (id) => {
    try {
      const res = await api.get(invApi.exportCsvUrl(id), {
        responseType: "blob",
      });
      const url = URL.createObjectURL(res.data);
      const a = document.createElement("a");
      a.href = url;
      a.download = `inventory_aging_impairment_${id}.csv`;
      a.click();
      URL.revokeObjectURL(url);
      setMsg(`已导出底稿 #${id} CSV`);
    } catch (e) {
      setErr(errorText(e));
    }
  };

  const markStaleDone = async (id) => {
    if (!canManage || busy) return;
    setBusy(true);
    try {
      await invApi.updateStaleItem(id, { status: "DONE" });
      await reload();
      setMsg(`呆滞料 #${id} 已标记完成`);
    } catch (e) {
      setErr(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6 p-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">
            存货库龄与跌价准备
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            库龄分层、呆滞料识别、NRV/按龄段计提测算与 IPO 核查 CSV 导出
          </p>
        </div>
        <label className="text-sm text-slate-600">
          会计期间
          <input
            type="month"
            className="ml-2 rounded border border-slate-300 px-2 py-1"
            value={period}
            onChange={(e) => {
              setPeriod(e.target.value);
              setSelected(null);
            }}
          />
        </label>
      </div>

      {err ? (
        <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
          {err}
        </div>
      ) : null}
      {msg ? (
        <div className="rounded border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-700">
          {msg}
        </div>
      ) : null}

      <SlowMovingReuseBanner
        candidates={reuseCandidates}
        onOpen={() => setReuseModalOpen(true)}
      />

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card title="账面原值" value={money(summary?.total_book_cost)} />
        <Card title="跌价准备" value={money(summary?.total_provision)} />
        <Card title="存货净额" value={money(summary?.total_net)} />
        <Card
          title="呆滞料笔数"
          value={summary?.stale_count ?? "—"}
          hint={`明细 ${summary?.line_count ?? 0} 行`}
        />
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card
          title="呆滞复用率"
          value={
            reuseDash?.reuse_rate_pct != null
              ? `${reuseDash.reuse_rate_pct}%`
              : "—"
          }
          hint={`复用 ${reuseDash?.reuse_count ?? 0} / 跳过 ${reuseDash?.skip_count ?? 0}`}
        />
        <Card
          title="累计节支"
          value={money(reuseDash?.total_saved_amount)}
        />
        <Card
          title="跳过原因数"
          value={
            (reuseDash?.skip_reason_distribution || []).filter((r) => r.count)
              .length
          }
          hint={(reuseDash?.skip_reason_distribution || [])
            .filter((r) => r.count)
            .map((r) => `${r.label}:${r.count}`)
            .join(" · ") || "暂无"}
        />
        <Card title="降本闭环" value="优先领用" hint="BOM/采购选料强提示" />
      </div>

      <section className="rounded-lg border border-slate-200 bg-white p-4">
        <h2 className="mb-3 text-lg font-medium">库龄分层汇总</h2>
        <div className="overflow-x-auto">
          <table className="min-w-full text-left text-sm">
            <thead className="border-b text-slate-500">
              <tr>
                <th className="py-2 pr-4">账龄段</th>
                <th className="py-2 pr-4">笔数</th>
                <th className="py-2 pr-4">原值</th>
                <th className="py-2 pr-4">跌价准备</th>
                <th className="py-2">净额</th>
              </tr>
            </thead>
            <tbody>
              {(summary?.buckets || []).map((b) => (
                <tr key={b.aging_bucket} className="border-b border-slate-100">
                  <td className="py-2 pr-4">{b.label}</td>
                  <td className="py-2 pr-4">{b.count}</td>
                  <td className="py-2 pr-4">{money(b.book_cost)}</td>
                  <td className="py-2 pr-4">{money(b.provision)}</td>
                  <td className="py-2">{money(b.net_amount)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="rounded-lg border border-slate-200 bg-white p-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-lg font-medium">跌价测算底稿</h2>
          <button
            type="button"
            disabled={!canManage || busy}
            onClick={createDraft}
            className="rounded bg-slate-900 px-3 py-1.5 text-sm text-white disabled:opacity-50"
          >
            生成测算底稿
          </button>
        </div>
        <div className="overflow-x-auto">
          <table className="min-w-full text-left text-sm">
            <thead className="border-b text-slate-500">
              <tr>
                <th className="py-2 pr-4">版本</th>
                <th className="py-2 pr-4">状态</th>
                <th className="py-2 pr-4">原值</th>
                <th className="py-2 pr-4">跌价准备</th>
                <th className="py-2 pr-4">净额</th>
                <th className="py-2">操作</th>
              </tr>
            </thead>
            <tbody>
              {worksheets.map((ws) => (
                <tr key={ws.id} className="border-b border-slate-100">
                  <td className="py-2 pr-4">v{ws.version}</td>
                  <td className="py-2 pr-4">{ws.status}</td>
                  <td className="py-2 pr-4">{money(ws.total_book_cost)}</td>
                  <td className="py-2 pr-4">{money(ws.total_provision)}</td>
                  <td className="py-2 pr-4">{money(ws.total_net)}</td>
                  <td className="py-2 space-x-2">
                    <button
                      type="button"
                      className="text-slate-700 underline"
                      onClick={() => openWorksheet(ws.id)}
                    >
                      查看
                    </button>
                    {ws.status === "DRAFT" && canManage ? (
                      <button
                        type="button"
                        className="text-emerald-700 underline"
                        onClick={() => confirmDraft(ws.id)}
                      >
                        确认锁定
                      </button>
                    ) : null}
                    <button
                      type="button"
                      className="text-slate-700 underline"
                      onClick={() => exportCsv(ws.id)}
                    >
                      导出CSV
                    </button>
                  </td>
                </tr>
              ))}
              {!worksheets.length ? (
                <tr>
                  <td colSpan={6} className="py-4 text-slate-400">
                    本期间尚无底稿
                  </td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </div>
        {selected?.lines ? (
          <div className="mt-4 overflow-x-auto">
            <h3 className="mb-2 text-sm font-medium text-slate-700">
              底稿明细 v{selected.version}（{selected.status}）
            </h3>
            <table className="min-w-full text-left text-xs">
              <thead className="border-b text-slate-500">
                <tr>
                  <th className="py-1 pr-2">物料</th>
                  <th className="py-1 pr-2">类别</th>
                  <th className="py-1 pr-2">库龄段</th>
                  <th className="py-1 pr-2">原值</th>
                  <th className="py-1 pr-2">比例</th>
                  <th className="py-1 pr-2">跌价准备</th>
                  <th className="py-1">净额</th>
                </tr>
              </thead>
              <tbody>
                {selected.lines.map((ln) => (
                  <tr key={ln.id} className="border-b border-slate-50">
                    <td className="py-1 pr-2">
                      {ln.material_code} {ln.material_name}
                    </td>
                    <td className="py-1 pr-2">{ln.inventory_class_label}</td>
                    <td className="py-1 pr-2">{ln.aging_bucket_label}</td>
                    <td className="py-1 pr-2">{money(ln.book_cost)}</td>
                    <td className="py-1 pr-2">
                      {(Number(ln.rate) * 100).toFixed(2)}%
                    </td>
                    <td className="py-1 pr-2">{money(ln.provision)}</td>
                    <td className="py-1">{money(ln.net_amount)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </section>

      <section className="rounded-lg border border-slate-200 bg-white p-4">
        <h2 className="mb-3 text-lg font-medium">呆滞料清单与处置追踪</h2>
        <div className="overflow-x-auto">
          <table className="min-w-full text-left text-sm">
            <thead className="border-b text-slate-500">
              <tr>
                <th className="py-2 pr-4">物料</th>
                <th className="py-2 pr-4">库龄</th>
                <th className="py-2 pr-4">原因</th>
                <th className="py-2 pr-4">处置建议</th>
                <th className="py-2 pr-4">原值</th>
                <th className="py-2 pr-4">状态</th>
                <th className="py-2">操作</th>
              </tr>
            </thead>
            <tbody>
              {staleItems.map((item) => (
                <tr key={item.id} className="border-b border-slate-100">
                  <td className="py-2 pr-4">
                    {item.material_code} {item.material_name}
                  </td>
                  <td className="py-2 pr-4">
                    {item.aging_days}天 / {item.aging_bucket_label}
                  </td>
                  <td className="py-2 pr-4">{item.stale_reason_label}</td>
                  <td className="py-2 pr-4">{item.disposal_advice_label}</td>
                  <td className="py-2 pr-4">{money(item.book_cost)}</td>
                  <td className="py-2 pr-4">{item.status}</td>
                  <td className="py-2 space-x-2">
                    <button
                      type="button"
                      className="text-amber-800 underline"
                      onClick={() => openReuseForStale(item)}
                    >
                      优先领用
                    </button>
                    {canManage && item.status !== "DONE" ? (
                      <button
                        type="button"
                        className="text-emerald-700 underline"
                        onClick={() => markStaleDone(item.id)}
                      >
                        标记完成
                      </button>
                    ) : null}
                  </td>
                </tr>
              ))}
              {!staleItems.length ? (
                <tr>
                  <td colSpan={7} className="py-4 text-slate-400">
                    本期间无呆滞料，或尚未生成底稿
                  </td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </div>
        <p className="mt-2 text-xs text-slate-400">
          API 前缀 {prefix} · 权限 inventory:view / inventory:update
        </p>
      </section>

      <SlowMovingReuseAlertModal
        open={reuseModalOpen}
        onOpenChange={setReuseModalOpen}
        candidates={reuseCandidates}
        sourceType="bom"
        onReserved={async () => {
          setMsg("已预留呆滞料并计入降本台账");
          await reload();
        }}
        onSkipped={async () => {
          setMsg("已记录不复用原因");
          await reload();
        }}
      />
    </div>
  );
}
