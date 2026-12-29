/**
 * 设计评审门禁与 BOM 基线工作台
 * Tabs: 会签队列 / 基线版本 / Diff 对比
 */
import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { PageHeader } from "../../components/layout";
import ModuleReuseBoard from "../../components/project/ModuleReuseBoard";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { Badge } from "../../components/ui/badge";
import {
  designReviewGateApi,
  bomBaselineApi,
} from "../../services/api/designReviewBomBaseline";

const TABS = [
  { id: "queue", label: "设计评审会签队列" },
  { id: "baselines", label: "BOM 基线版本" },
  { id: "diff", label: "版本 Diff 对比" },
  { id: "reuse", label: "模块复用" },
];

const DISCIPLINE_LABEL = {
  MECHANICAL: "机械",
  ELECTRICAL: "电气",
  SOFTWARE: "软件",
};

const STATUS_VARIANT = {
  DRAFT: "secondary",
  PENDING: "outline",
  PASSED: "default",
  CONDITIONAL: "default",
  REJECTED: "destructive",
  ACTIVE: "default",
  SUPERSEDED: "secondary",
  VOID: "destructive",
};

function formatMoney(v) {
  const n = Number(v || 0);
  return n.toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

export default function DesignReviewBomBaseline() {
  const [searchParams] = useSearchParams();
  const initialProjectId = searchParams.get("project_id") || "";
  const [tab, setTab] = useState("queue");
  const [projectIdInput, setProjectIdInput] = useState(initialProjectId);
  const [projectId, setProjectId] = useState(
    initialProjectId ? Number(initialProjectId) : null,
  );
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [reviews, setReviews] = useState([]);
  const [baselines, setBaselines] = useState([]);
  const [assigneeOnly, setAssigneeOnly] = useState(true);
  const [fromId, setFromId] = useState("");
  const [toId, setToId] = useState("");
  const [diff, setDiff] = useState(null);
  const [freezeForm, setFreezeForm] = useState({
    bom_id: "",
    design_review_id: "",
    remark: "",
  });

  const loadQueue = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await designReviewGateApi.list({
        assignee_only: assigneeOnly,
        page: 1,
        page_size: 50,
      });
      setReviews(res.data?.items || res.data || []);
    } catch (e) {
      setError(e?.response?.data?.detail?.message || e.message || "加载会签队列失败");
      setReviews([]);
    } finally {
      setLoading(false);
    }
  }, [assigneeOnly]);

  const loadBaselines = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await bomBaselineApi.list({ page: 1, page_size: 50 });
      setBaselines(res.data?.items || res.data || []);
    } catch (e) {
      setError(e?.response?.data?.detail?.message || e.message || "加载基线失败");
      setBaselines([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (tab === "queue") loadQueue();
    if (tab === "baselines") loadBaselines();
  }, [tab, loadQueue, loadBaselines]);

  const handleSignoff = async (reviewId, discipline, conclusion) => {
    setError("");
    try {
      await designReviewGateApi.signoff(reviewId, discipline, {
        conclusion,
        comments: conclusion === "REJECT" ? "需整改" : "",
      });
      await loadQueue();
    } catch (e) {
      const detail = e?.response?.data?.detail;
      setError(detail?.message || detail || e.message || "会签失败");
    }
  };

  const handleFreeze = async () => {
    setError("");
    try {
      await bomBaselineApi.freeze({
        bom_id: Number(freezeForm.bom_id),
        design_review_id: Number(freezeForm.design_review_id),
        remark: freezeForm.remark || undefined,
      });
      setFreezeForm({ bom_id: "", design_review_id: "", remark: "" });
      setTab("baselines");
      await loadBaselines();
    } catch (e) {
      const detail = e?.response?.data?.detail;
      setError(
        typeof detail === "object"
          ? `${detail.error_code || ""}: ${detail.message || ""}`
          : detail || e.message || "冻结失败",
      );
    }
  };

  const handleDiff = async () => {
    setError("");
    setDiff(null);
    try {
      const res = await bomBaselineApi.diff(Number(fromId), Number(toId));
      setDiff(res.data || res);
    } catch (e) {
      const detail = e?.response?.data?.detail;
      setError(detail?.message || detail || e.message || "Diff 失败");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="设计评审门禁与 BOM 基线"
        description="机/电/软三方会签通过后方可冻结正式 BOM 基线；采购/生产须引用有效基线"
      />

      <div className="flex gap-2 border-b pb-2">
        {TABS.map((t) => (
          <Button
            key={t.id}
            variant={tab === t.id ? "default" : "ghost"}
            size="sm"
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </Button>
        ))}
      </div>

      {error ? (
        <div className="rounded-md border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-700">
          {typeof error === "string" ? error : JSON.stringify(error)}
        </div>
      ) : null}

      {tab === "queue" && (
        <div className="space-y-4">
          <div className="flex items-center gap-3">
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={assigneeOnly}
                onChange={(e) => setAssigneeOnly(e.target.checked)}
              />
              仅看待我会签
            </label>
            <Button size="sm" variant="outline" onClick={loadQueue} disabled={loading}>
              刷新
            </Button>
          </div>
          {loading ? (
            <p className="text-sm text-muted-foreground">加载中…</p>
          ) : reviews.length === 0 ? (
            <p className="text-sm text-muted-foreground">暂无待会签评审单</p>
          ) : (
            <div className="space-y-3">
              {reviews.map((r) => (
                <div key={r.id} className="rounded-lg border p-4 space-y-3">
                  <div className="flex flex-wrap items-center gap-2 justify-between">
                    <div>
                      <div className="font-medium">
                        {r.review_no} · {r.title}
                      </div>
                      <div className="text-xs text-muted-foreground">
                        项目 #{r.project_id}
                        {r.machine_id ? ` / 设备 #${r.machine_id}` : ""}
                        {r.can_freeze_bom ? " · 已可冻结基线" : ""}
                      </div>
                    </div>
                    <Badge variant={STATUS_VARIANT[r.status] || "outline"}>{r.status}</Badge>
                  </div>
                  <div className="grid gap-2 md:grid-cols-3">
                    {(r.signoffs || []).map((s) => (
                      <div key={s.id} className="rounded border p-2 text-sm space-y-2">
                        <div className="flex justify-between">
                          <span>{DISCIPLINE_LABEL[s.discipline] || s.discipline}</span>
                          <Badge variant={STATUS_VARIANT[s.conclusion] || "outline"}>
                            {s.conclusion}
                          </Badge>
                        </div>
                        {s.conclusion === "PENDING" && r.status === "PENDING" ? (
                          <div className="flex gap-1">
                            <Button
                              size="sm"
                              onClick={() => handleSignoff(r.id, s.discipline, "PASS")}
                            >
                              通过
                            </Button>
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() =>
                                handleSignoff(r.id, s.discipline, "CONDITIONAL")
                              }
                            >
                              有条件通过
                            </Button>
                            <Button
                              size="sm"
                              variant="destructive"
                              onClick={() => handleSignoff(r.id, s.discipline, "REJECT")}
                            >
                              驳回
                            </Button>
                          </div>
                        ) : null}
                        {s.comments ? (
                          <p className="text-xs text-muted-foreground">{s.comments}</p>
                        ) : null}
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {tab === "baselines" && (
        <div className="space-y-6">
          <div className="rounded-lg border p-4 space-y-3">
            <h3 className="font-medium">冻结发布基线</h3>
            <div className="grid gap-2 md:grid-cols-3">
              <Input
                placeholder="BOM ID"
                value={freezeForm.bom_id}
                onChange={(e) =>
                  setFreezeForm((f) => ({ ...f, bom_id: e.target.value }))
                }
              />
              <Input
                placeholder="设计评审门禁单 ID"
                value={freezeForm.design_review_id}
                onChange={(e) =>
                  setFreezeForm((f) => ({ ...f, design_review_id: e.target.value }))
                }
              />
              <Input
                placeholder="备注（可选）"
                value={freezeForm.remark}
                onChange={(e) =>
                  setFreezeForm((f) => ({ ...f, remark: e.target.value }))
                }
              />
            </div>
            <Button onClick={handleFreeze}>冻结基线</Button>
          </div>

          {loading ? (
            <p className="text-sm text-muted-foreground">加载中…</p>
          ) : (
            <div className="overflow-x-auto rounded-lg border">
              <table className="w-full text-sm">
                <thead className="bg-muted/50">
                  <tr>
                    <th className="px-3 py-2 text-left">版本</th>
                    <th className="px-3 py-2 text-left">编号</th>
                    <th className="px-3 py-2 text-left">BOM</th>
                    <th className="px-3 py-2 text-left">状态</th>
                    <th className="px-3 py-2 text-right">行数</th>
                    <th className="px-3 py-2 text-right">金额</th>
                    <th className="px-3 py-2 text-left">冻结时间</th>
                  </tr>
                </thead>
                <tbody>
                  {baselines.map((b) => (
                    <tr key={b.id} className="border-t">
                      <td className="px-3 py-2 font-medium">{b.version}</td>
                      <td className="px-3 py-2">{b.baseline_no}</td>
                      <td className="px-3 py-2">
                        {b.bom_no} ({b.bom_version || "-"})
                      </td>
                      <td className="px-3 py-2">
                        <Badge variant={STATUS_VARIANT[b.status] || "outline"}>
                          {b.status}
                        </Badge>
                      </td>
                      <td className="px-3 py-2 text-right">{b.total_items}</td>
                      <td className="px-3 py-2 text-right">
                        {formatMoney(b.total_amount)}
                      </td>
                      <td className="px-3 py-2">
                        {b.frozen_at ? String(b.frozen_at).replace("T", " ").slice(0, 19) : "-"}
                      </td>
                    </tr>
                  ))}
                  {baselines.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="px-3 py-6 text-center text-muted-foreground">
                        暂无基线
                      </td>
                    </tr>
                  ) : null}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {tab === "reuse" && (
        <div className="space-y-4">
          <div className="flex flex-wrap gap-2 items-end">
            <label className="text-sm">
              项目 ID
              <Input
                className="mt-1 w-40"
                value={projectIdInput}
                onChange={(e) => setProjectIdInput(e.target.value)}
                placeholder="如 12"
              />
            </label>
            <Button
              size="sm"
              onClick={() => {
                const n = Number(projectIdInput);
                setProjectId(Number.isFinite(n) && n > 0 ? n : null);
              }}
            >
              加载
            </Button>
          </div>
          <ModuleReuseBoard projectId={projectId} />
        </div>
      )}

      {tab === "diff" && (
        <div className="space-y-4">
          <div className="flex flex-wrap gap-2 items-end">
            <div>
              <label className="text-xs text-muted-foreground">源基线 ID</label>
              <Input value={fromId} onChange={(e) => setFromId(e.target.value)} />
            </div>
            <div>
              <label className="text-xs text-muted-foreground">目标基线 ID</label>
              <Input value={toId} onChange={(e) => setToId(e.target.value)} />
            </div>
            <Button onClick={handleDiff}>对比</Button>
          </div>
          {diff ? (
            <div className="space-y-3">
              <div className="flex flex-wrap gap-3 text-sm">
                <span>
                  {diff.from_version} → {diff.to_version}
                </span>
                <Badge variant="outline">新增 {diff.added_count}</Badge>
                <Badge variant="outline">删减 {diff.removed_count}</Badge>
                <Badge variant="outline">数量变更 {diff.qty_changed_count}</Badge>
                <Badge variant="outline">规格/品牌 {diff.spec_changed_count}</Badge>
                <span>成本差额 {formatMoney(diff.amount_delta)}</span>
              </div>
              <div className="overflow-x-auto rounded-lg border">
                <table className="w-full text-sm">
                  <thead className="bg-muted/50">
                    <tr>
                      <th className="px-3 py-2 text-left">类型</th>
                      <th className="px-3 py-2 text-left">物料</th>
                      <th className="px-3 py-2 text-right">数量差</th>
                      <th className="px-3 py-2 text-right">金额差</th>
                      <th className="px-3 py-2 text-left">规格/品牌</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(diff.items || []).map((row, idx) => (
                      <tr key={`${row.material_code}-${idx}`} className="border-t">
                        <td className="px-3 py-2">{row.change_type}</td>
                        <td className="px-3 py-2">
                          {row.material_code} {row.material_name}
                        </td>
                        <td className="px-3 py-2 text-right">
                          {row.qty_delta != null ? String(row.qty_delta) : "-"}
                        </td>
                        <td className="px-3 py-2 text-right">
                          {formatMoney(row.amount_delta)}
                        </td>
                        <td className="px-3 py-2">
                          {[
                            row.spec_changed ? "规格变更" : null,
                            row.brand_changed ? "品牌变更" : null,
                          ]
                            .filter(Boolean)
                            .join(" / ") || "-"}
                        </td>
                      </tr>
                    ))}
                    {(diff.items || []).length === 0 ? (
                      <tr>
                        <td
                          colSpan={5}
                          className="px-3 py-6 text-center text-muted-foreground"
                        >
                          两版本无差异
                        </td>
                      </tr>
                    ) : null}
                  </tbody>
                </table>
              </div>
            </div>
          ) : null}
        </div>
      )}
    </div>
  );
}
