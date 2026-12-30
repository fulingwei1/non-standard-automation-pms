import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import api from "../services/api";
import { Button } from "../components/ui/button";

const CATEGORIES = ["机械", "电气", "视觉", "PLC", "上位机", "测试"];
const TABS = [
  { key: "overview", label: "概览与接口" },
  { key: "bom", label: "BOM 与价格" },
  { key: "assets", label: "图纸与代码" },
  { key: "labor", label: "工时与验收" },
  { key: "lessons", label: "失败经验" },
  { key: "versions", label: "版本" },
];

export default function ModuleLibrary() {
  const [mods, setMods] = useState([]);
  const [loading, setLoading] = useState(true);
  const [mining, setMining] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [category, setCategory] = useState("");
  const [selected, setSelected] = useState(null);
  const [tab, setTab] = useState("overview");
  const [versions, setVersions] = useState([]);
  const [cost, setCost] = useState(null);
  const [risks, setRisks] = useState(null);
  const [showCandidates, setShowCandidates] = useState(false);
  const [candidates, setCandidates] = useState([]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const params = {};
      if (keyword) params.keyword = keyword;
      if (category) params.category = category;
      const { data } = await api.get("/ai-modules", { params });
      setMods((data?.data || data)?.modules || []);
    } catch (_e) {
      setMods([]);
    } finally {
      setLoading(false);
    }
  }, [keyword, category]);

  useEffect(() => {
    load();
  }, [load]);

  const loadDetail = async (mod) => {
    setSelected(mod);
    setTab("overview");
    setCost(null);
    setRisks(null);
    try {
      const { data } = await api.get(`/ai-modules/${mod.id}`);
      setSelected((data?.data || data) || mod);
    } catch (_e) {
      /* keep list row */
    }
    try {
      const { data } = await api.get(`/ai-modules/${mod.id}/versions`);
      const items = (data?.data || data)?.items || [];
      setVersions(items);
      const vid = mod.current_version_id || items.find((v) => v.status === "RECOMMENDED")?.id || items[0]?.id;
      if (vid) {
        const [c, r] = await Promise.all([
          api.get(`/ai-modules/versions/${vid}/cost`).catch(() => null),
          api.get(`/ai-modules/versions/${vid}/risks`).catch(() => null),
        ]);
        setCost(c?.data?.data || c?.data || null);
        setRisks(r?.data?.data || r?.data || null);
      }
    } catch (_e) {
      setVersions([]);
    }
  };

  const mine = async () => {
    setMining(true);
    try {
      const { data } = await api.post("/ai-modules/extract", { top_n: 20, years: 5 });
      alert(data?.message || "挖掘完成");
      await load();
      setShowCandidates(true);
      await loadCandidates();
    } catch (_e) {
      alert("挖掘失败");
    } finally {
      setMining(false);
    }
  };

  const loadCandidates = async () => {
    try {
      const { data } = await api.get("/ai-modules/candidates");
      setCandidates((data?.data || data)?.items || []);
    } catch (_e) {
      setCandidates([]);
    }
  };

  const adopt = async (id) => {
    try {
      await api.post(`/ai-modules/candidates/${id}/adopt`, { version: "v1.0" });
      await loadCandidates();
      await load();
    } catch (_e) {
      alert("采纳失败");
    }
  };

  return (
    <div className="p-6 max-w-6xl mx-auto space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">标准模块库</h1>
          <p className="text-sm text-muted-foreground">
            标准模块库 2.0：版本化 BOM / 工时验收 / 失败经验与历史挖掘候选池
          </p>
        </div>
        <div className="flex gap-2">
          <Button asChild size="sm" variant="outline">
            <Link to="/engineering/module-analytics">复用与激励看板</Link>
          </Button>
          <Button
            size="sm"
            variant="outline"
            onClick={() => {
              setShowCandidates((v) => !v);
              if (!showCandidates) loadCandidates();
            }}
          >
            历史项目挖掘与候选池
          </Button>
          <Button size="sm" onClick={mine} disabled={mining}>
            {mining ? "AI 挖掘中…" : "AI 从BOM挖模块"}
          </Button>
        </div>
      </div>

      <div className="flex flex-wrap gap-2 items-center">
        <input
          className="border rounded px-2 py-1 text-sm"
          placeholder="关键词"
          value={keyword}
          onChange={(e) => setKeyword(e.target.value)}
        />
        <select
          className="border rounded px-2 py-1 text-sm"
          value={category}
          onChange={(e) => setCategory(e.target.value)}
        >
          <option value="">全部分类</option>
          {CATEGORIES.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
        <Button size="sm" variant="secondary" onClick={load}>
          筛选
        </Button>
      </div>

      {showCandidates && (
        <div className="rounded-lg border p-3 space-y-2">
          <div className="font-medium text-sm">候选池</div>
          {candidates.length === 0 && (
            <div className="text-xs text-muted-foreground">暂无候选，先执行 AI 挖掘。</div>
          )}
          {candidates.map((c) => (
            <div key={c.id} className="flex items-center justify-between text-sm border-b py-2">
              <div>
                <div>{c.candidate?.module_name || `候选 #${c.id}`}</div>
                <div className="text-xs text-muted-foreground">
                  支持项目 {c.support_count} · 相似度 {c.similarity} · {c.status}
                </div>
              </div>
              {c.status === "PENDING" && (
                <Button size="sm" onClick={() => adopt(c.id)}>
                  采纳为草稿
                </Button>
              )}
            </div>
          ))}
        </div>
      )}

      {loading && <div className="text-sm text-muted-foreground">加载中…</div>}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="space-y-2">
          {mods.map((m) => (
            <button
              type="button"
              key={m.id}
              className={`w-full text-left rounded-lg border p-3 ${selected?.id === m.id ? "border-primary" : ""}`}
              onClick={() => loadDetail(m)}
            >
              <div className="flex items-center justify-between">
                <span className="font-medium">{m.module_name}</span>
                <span className="text-xs rounded bg-muted px-2 py-0.5">{m.category}</span>
              </div>
              <div className="text-xs text-muted-foreground mt-1">{m.description}</div>
              <div className="text-sm mt-2">
                参考成本 ¥{m.ref_cost} · {m.components?.length || 0} 组件 · 出现{m.source_count}次
              </div>
            </button>
          ))}
          {!loading && mods.length === 0 && (
            <div className="text-sm text-muted-foreground">模块库为空，点右上角「AI 从BOM挖模块」生成。</div>
          )}
        </div>

        {selected && (
          <div className="rounded-lg border p-3 space-y-3">
            <div className="font-medium">{selected.module_name}</div>
            <div className="flex flex-wrap gap-1">
              {TABS.map((t) => (
                <button
                  type="button"
                  key={t.key}
                  className={`text-xs px-2 py-1 rounded border ${tab === t.key ? "bg-muted" : ""}`}
                  onClick={() => setTab(t.key)}
                >
                  {t.label}
                </button>
              ))}
            </div>
            {tab === "overview" && (
              <div className="text-sm space-y-1">
                <div>编码：{selected.module_code || "—"}</div>
                <div>分类：{selected.category || "—"}</div>
                <div>描述：{selected.description || "—"}</div>
                <div>当前版本 ID：{selected.current_version_id || "—"}</div>
                <div>替代模块：{selected.replacement_module_id || "—"}</div>
              </div>
            )}
            {tab === "bom" && (
              <div className="text-sm space-y-1">
                <div>价格状态：{cost?.price_status || "—"}</div>
                <div>合计：{cost?.total_amount == null ? "待询价" : `¥${cost.total_amount}`}</div>
                <div className="text-xs text-muted-foreground">{cost?.note}</div>
                {(cost?.lines || []).map((line) => (
                  <div key={line.line_no} className="text-xs border-t pt-1">
                    #{line.line_no} {line.material_code} × {line.quantity} → {line.price_status}
                    {line.unit_price != null ? ` ¥${line.unit_price}` : ""}
                  </div>
                ))}
                {!cost && <div className="text-xs text-muted-foreground">暂无版本成本快照</div>}
              </div>
            )}
            {tab === "assets" && (
              <div className="text-sm text-muted-foreground">暂无图纸/代码资产引用（仅引用不复制文件）。</div>
            )}
            {tab === "labor" && (
              <pre className="text-xs whitespace-pre-wrap bg-muted/40 p-2 rounded">
                {JSON.stringify(versions[0]?.labor_json || versions.find((v) => v.status === "RECOMMENDED") || "暂无工时/验收 JSON", null, 2)}
              </pre>
            )}
            {tab === "lessons" && (
              <div className="text-sm space-y-2">
                <div>累计返工/报废：¥{risks?.cumulative_rework_scrap_cost ?? 0}</div>
                {(risks?.high_risk_conditions || []).map((r) => (
                  <div key={r.link_id} className="border rounded p-2 text-xs">
                    <div>{r.symptom}</div>
                    <div className="text-muted-foreground">预防：{r.prevention || "—"}</div>
                  </div>
                ))}
                {!risks?.high_risk_conditions?.length && (
                  <div className="text-xs text-muted-foreground">暂无已审核高风险工况</div>
                )}
              </div>
            )}
            {tab === "versions" && (
              <div className="space-y-1">
                {versions.map((v) => (
                  <div key={v.id} className="text-sm flex justify-between border-b py-1">
                    <span>{v.version}</span>
                    <span className="text-xs">{v.status}</span>
                  </div>
                ))}
                {versions.length === 0 && (
                  <div className="text-xs text-muted-foreground">暂无版本，可从候选池采纳草稿</div>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
