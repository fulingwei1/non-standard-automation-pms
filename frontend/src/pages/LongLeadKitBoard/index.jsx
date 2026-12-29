/**
 * Long-lead material kit traffic-light board
 * Filters by red/yellow/green, project, buyer, delay days; export expedite CSV.
 */
import { useMemo, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { Download, RefreshCw } from "lucide-react";
import { PageHeader } from "../../components/layout";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "../../components/ui/select";
import { Badge } from "../../components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "../../components/ui/dialog";
import { Textarea } from "../../components/ui/textarea";
import { longLeadKitApi } from "../../services/api/longLeadKit";
import { TRAFFIC_LIGHTS, formatPct } from "./constants";
import { useLongLeadKitBoard } from "./hooks/useLongLeadKitBoard";

function LightBadge({ light }) {
  const meta = TRAFFIC_LIGHTS[light] || TRAFFIC_LIGHTS.GREEN;
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-xs font-medium ${meta.className}`}
    >
      <span className={`h-2 w-2 rounded-full ${meta.dot}`} />
      {meta.cn}
    </span>
  );
}

export default function LongLeadKitBoard() {
  const { projectId: routeProjectId } = useParams();
  const [searchParams] = useSearchParams();
  const initialProjectId =
    routeProjectId || searchParams.get("projectId") || "";
  const {
    loading,
    error,
    summary,
    projects,
    bottlenecks,
    filters,
    setFilters,
    reload,
  } = useLongLeadKitBoard({ project_id: initialProjectId });

  const [expediteItem, setExpediteItem] = useState(null);
  const [expediteForm, setExpediteForm] = useState({
    content: "",
    promised_date: "",
    channel: "电话",
    alternative: "",
  });
  const [saving, setSaving] = useState(false);

  const projectOptions = useMemo(() => {
    const map = new Map();
    projects.forEach((p) => {
      map.set(String(p.project_id), `${p.project_code || p.project_id} ${p.project_name || ""}`);
    });
    bottlenecks.forEach((b) => {
      if (!map.has(String(b.project_id))) {
        map.set(
          String(b.project_id),
          `${b.project_code || b.project_id} ${b.project_name || ""}`
        );
      }
    });
    return Array.from(map.entries());
  }, [projects, bottlenecks]);

  const handleExport = () => {
    const params = {};
    if (filters.traffic_light) params.traffic_light = filters.traffic_light;
    if (filters.project_id) params.project_id = filters.project_id;
    if (filters.buyer_id) params.buyer_id = filters.buyer_id;
    if (filters.min_delay_days !== "") params.min_delay_days = filters.min_delay_days;
    const url = longLeadKitApi.exportUrl(params);
    window.open(url, "_blank");
  };

  const openExpedite = (item) => {
    setExpediteItem(item);
    setExpediteForm({
      content: "",
      promised_date: item.promised_date || item.eta || "",
      channel: "电话",
      alternative: "",
    });
  };

  const submitExpedite = async () => {
    if (!expediteItem?.id && !expediteItem?.material_id) {
      return;
    }
    if (!expediteForm.content.trim()) return;
    try {
      setSaving(true);
      // Prefer persisted bottleneck id; if board-only row, refresh with persist then skip
      if (expediteItem.id) {
        await longLeadKitApi.createExpediteLog(expediteItem.id, {
          content: expediteForm.content,
          promised_date: expediteForm.promised_date || null,
          channel: expediteForm.channel,
          action_type: expediteForm.promised_date ? "PROMISE_UPDATE" : "FOLLOW_UP",
        });
        if (expediteForm.alternative.trim()) {
          await longLeadKitApi.createAlternative(expediteItem.id, {
            description: expediteForm.alternative,
            alternative_material_name: expediteForm.alternative,
          });
        }
      }
      setExpediteItem(null);
      reload();
    } catch (err) {
      console.error("Failed to save expedite log:", err);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="长交期物料齐套红绿灯"
        description="关键长交期件（伺服/PLC/视觉/精密导轨等）齐套率、红黄绿灯与卡脖子催料"
        actions={
          <div className="flex gap-2">
            <Button variant="outline" onClick={reload} disabled={loading}>
              <RefreshCw className={`mr-2 h-4 w-4 ${loading ? "animate-spin" : ""}`} />
              刷新
            </Button>
            <Button onClick={handleExport}>
              <Download className="mr-2 h-4 w-4" />
              导出催办表
            </Button>
          </div>
        }
      />

      <div className="grid gap-4 md:grid-cols-4">
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm text-slate-500">项目数</CardTitle>
          </CardHeader>
          <CardContent className="text-2xl font-semibold">
            {summary?.project_count ?? 0}
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm text-slate-500">红灯项目</CardTitle>
          </CardHeader>
          <CardContent className="text-2xl font-semibold text-red-600">
            {summary?.red_projects ?? 0}
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm text-slate-500">黄灯项目</CardTitle>
          </CardHeader>
          <CardContent className="text-2xl font-semibold text-amber-600">
            {summary?.yellow_projects ?? 0}
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm text-slate-500">卡脖子物料</CardTitle>
          </CardHeader>
          <CardContent className="text-2xl font-semibold">
            {summary?.bottleneck_count ?? 0}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardContent className="flex flex-wrap gap-3 pt-6">
          <Select
            value={filters.traffic_light || "all"}
            onValueChange={(v) =>
              setFilters((prev) => ({
                ...prev,
                traffic_light: v === "all" ? "" : v,
              }))
            }
          >
            <SelectTrigger className="w-[140px]">
              <SelectValue placeholder="红绿灯" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">全部灯色</SelectItem>
              <SelectItem value="RED">红灯</SelectItem>
              <SelectItem value="YELLOW">黄灯</SelectItem>
              <SelectItem value="GREEN">绿灯</SelectItem>
            </SelectContent>
          </Select>

          <Select
            value={filters.project_id || "all"}
            onValueChange={(v) =>
              setFilters((prev) => ({
                ...prev,
                project_id: v === "all" ? "" : v,
              }))
            }
          >
            <SelectTrigger className="w-[220px]">
              <SelectValue placeholder="项目" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">全部项目</SelectItem>
              {projectOptions.map(([id, label]) => (
                <SelectItem key={id} value={id}>
                  {label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>

          <Input
            className="w-[140px]"
            placeholder="采购员ID"
            value={filters.buyer_id}
            onChange={(e) =>
              setFilters((prev) => ({ ...prev, buyer_id: e.target.value }))
            }
          />
          <Input
            className="w-[140px]"
            type="number"
            min={0}
            placeholder="延误天数≥"
            value={filters.min_delay_days}
            onChange={(e) =>
              setFilters((prev) => ({ ...prev, min_delay_days: e.target.value }))
            }
          />
        </CardContent>
      </Card>

      {error ? (
        <div className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>项目红绿灯</CardTitle>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b text-left text-slate-500">
                <th className="py-2 pr-3">项目</th>
                <th className="py-2 pr-3">灯色</th>
                <th className="py-2 pr-3">整体齐套率</th>
                <th className="py-2 pr-3">长交期齐套率</th>
                <th className="py-2 pr-3">红/黄/绿</th>
                <th className="py-2 pr-3">装配需用日</th>
                <th className="py-2">操作</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr>
                  <td colSpan={7} className="py-8 text-center text-slate-400">
                    Loading...
                  </td>
                </tr>
              ) : projects.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-8 text-center text-slate-400">
                    No projects
                  </td>
                </tr>
              ) : (
                projects.map((p) => (
                  <tr key={p.project_id} className="border-b last:border-0">
                    <td className="py-2 pr-3">
                      <div className="font-medium">
                        {p.project_code || p.project_id}
                      </div>
                      <div className="text-xs text-slate-500">{p.project_name}</div>
                    </td>
                    <td className="py-2 pr-3">
                      <LightBadge light={p.traffic_light} />
                    </td>
                    <td className="py-2 pr-3">{formatPct(p.overall_kit_rate)}</td>
                    <td className="py-2 pr-3">{formatPct(p.long_lead_kit_rate)}</td>
                    <td className="py-2 pr-3">
                      <Badge variant="outline">
                        {p.red_count}/{p.yellow_count}/{p.green_count}
                      </Badge>
                    </td>
                    <td className="py-2 pr-3">{p.assembly_required_date || "-"}</td>
                    <td className="py-2">
                      <Link
                        className="text-sky-700 hover:underline"
                        to={`/long-lead-kit?projectId=${p.project_id}`}
                        onClick={() =>
                          setFilters((prev) => ({
                            ...prev,
                            project_id: String(p.project_id),
                          }))
                        }
                      >
                        查看缺料
                      </Link>
                      {" · "}
                      <Link
                        className="text-sky-700 hover:underline"
                        to={`/projects/${p.project_id}/material-progress`}
                      >
                        物料进度
                      </Link>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>卡脖子物料 TOP 缺料清单</CardTitle>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b text-left text-slate-500">
                <th className="py-2 pr-2">灯色</th>
                <th className="py-2 pr-2">项目</th>
                <th className="py-2 pr-2">物料</th>
                <th className="py-2 pr-2">缺口</th>
                <th className="py-2 pr-2">供应商</th>
                <th className="py-2 pr-2">ETA</th>
                <th className="py-2 pr-2">延误</th>
                <th className="py-2 pr-2">装配节点</th>
                <th className="py-2 pr-2">跟单人</th>
                <th className="py-2">催料</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr>
                  <td colSpan={10} className="py-8 text-center text-slate-400">
                    Loading...
                  </td>
                </tr>
              ) : bottlenecks.length === 0 ? (
                <tr>
                  <td colSpan={10} className="py-8 text-center text-slate-400">
                    No bottleneck items
                  </td>
                </tr>
              ) : (
                bottlenecks.map((item, idx) => (
                  <tr
                    key={`${item.project_id}-${item.material_id}-${idx}`}
                    className="border-b last:border-0"
                  >
                    <td className="py-2 pr-2">
                      <LightBadge light={item.traffic_light} />
                    </td>
                    <td className="py-2 pr-2">
                      {item.project_code || item.project_id}
                    </td>
                    <td className="py-2 pr-2">
                      <div className="font-medium">{item.material_code}</div>
                      <div className="text-xs text-slate-500">
                        {item.material_name}
                      </div>
                    </td>
                    <td className="py-2 pr-2">{item.shortage_qty}</td>
                    <td className="py-2 pr-2">{item.supplier_name || "-"}</td>
                    <td className="py-2 pr-2">{item.eta || "-"}</td>
                    <td className="py-2 pr-2 text-red-600">{item.delay_days || 0}</td>
                    <td className="py-2 pr-2">
                      {item.assembly_stage_code || "S5"}
                    </td>
                    <td className="py-2 pr-2">{item.buyer_name || "-"}</td>
                    <td className="py-2">
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={!item.id}
                        onClick={() => openExpedite(item)}
                      >
                        跟进
                      </Button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
          <p className="mt-3 text-xs text-slate-500">
            提示：点击「刷新」后若需催料，请先勾选筛选条件并使用带 persist 的瓶颈清单，或从导出后的跟进入口操作。看板默认实时计算；催料需持久化缺料项 ID。
          </p>
        </CardContent>
      </Card>

      <Dialog open={!!expediteItem} onOpenChange={(open) => !open && setExpediteItem(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>
              催料跟进 — {expediteItem?.material_code}
            </DialogTitle>
          </DialogHeader>
          <div className="space-y-3">
            <Textarea
              placeholder="跟进内容"
              value={expediteForm.content}
              onChange={(e) =>
                setExpediteForm((prev) => ({ ...prev, content: e.target.value }))
              }
            />
            <Input
              type="date"
              value={expediteForm.promised_date || ""}
              onChange={(e) =>
                setExpediteForm((prev) => ({
                  ...prev,
                  promised_date: e.target.value,
                }))
              }
            />
            <Input
              placeholder="跟进渠道（电话/微信/邮件）"
              value={expediteForm.channel}
              onChange={(e) =>
                setExpediteForm((prev) => ({ ...prev, channel: e.target.value }))
              }
            />
            <Textarea
              placeholder="替代料方案（可选）"
              value={expediteForm.alternative}
              onChange={(e) =>
                setExpediteForm((prev) => ({
                  ...prev,
                  alternative: e.target.value,
                }))
              }
            />
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setExpediteItem(null)}>
              取消
            </Button>
            <Button onClick={submitExpedite} disabled={saving}>
              保存
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
