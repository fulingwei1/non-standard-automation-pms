/**
 * 项目经理单屏工作台
 * 聚合：进度 / 物料齐套 / 风险 / 毛利 / 验收
 */
import { useCallback, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { RefreshCw } from "lucide-react";
import { PageHeader } from "../../../components/layout";
import {
  ApiIntegrationError,
  Button,
  LoadingSpinner,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
} from "../../../components/ui";
import { roleWorkbenchApi } from "../../../services/api/roleWorkbench";
import {
  EmptyHint,
  formatMoney,
  formatPct,
  HealthBadge,
  MetricCard,
  ShortcutLink,
  TrafficBadge,
  unwrapData,
} from "../shared";
import {
  AcceptanceTab,
  KitTab,
  MarginTab,
  PM_TABS,
  ProgressTab,
  RisksTab,
} from "./tabs";

export default function PmWorkbench() {
  const [searchParams, setSearchParams] = useSearchParams();
  const projectId = searchParams.get("projectId") || "";
  const activeTab = searchParams.get("tab") || "progress";

  const [projects, setProjects] = useState([]);
  const [summary, setSummary] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const loadProjects = useCallback(async () => {
    const res = await roleWorkbenchApi.listPmProjects();
    const data = unwrapData(res);
    const list = data?.items || data || [];
    setProjects(Array.isArray(list) ? list : []);
    return Array.isArray(list) ? list : [];
  }, []);

  const loadSummary = useCallback(async (id) => {
    if (!id) {
      setSummary(null);
      return;
    }
    const res = await roleWorkbenchApi.getPmSummary(id);
    setSummary(unwrapData(res));
  }, []);

  const reload = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const list = await loadProjects();
      const currentId = new URLSearchParams(window.location.search).get("projectId");
      let nextId = currentId || projectId;
      if (!nextId && list.length > 0) {
        nextId = String(list[0].id);
        const params = new URLSearchParams(window.location.search);
        params.set("projectId", nextId);
        setSearchParams(params, { replace: true });
      }
      if (nextId) {
        await loadSummary(nextId);
      } else {
        setSummary(null);
      }
    } catch (err) {
      console.error("Failed to load PM workbench:", err);
      setError(err);
    } finally {
      setLoading(false);
    }
  }, [loadProjects, loadSummary, projectId, setSearchParams]);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      if (cancelled) return;
      await reload();
    })();
    return () => {
      cancelled = true;
    };
  }, [reload]);

  const metrics = useMemo(() => {
    const progress = summary?.progress || {};
    const kit = summary?.kit || {};
    const margin = summary?.margin?.project || {};
    const acceptance = summary?.acceptance || {};
    return [
      {
        label: "进度",
        value: formatPct(progress.progress_pct),
        tone: progress.is_delayed ? "red" : "blue",
      },
      {
        label: "齐套",
        value: kit.traffic_light ? (
          <TrafficBadge light={kit.traffic_light} />
        ) : (
          formatPct(kit.kitting_rate)
        ),
        tone:
          String(kit.traffic_light).toUpperCase() === "RED" ? "red" : "default",
      },
      {
        label: "健康度",
        value: <HealthBadge health={progress.health} />,
        tone: progress.health === "H3" ? "red" : "default",
      },
      {
        label: "毛利风险",
        value: margin.risk_level ? (
          <TrafficBadge light={margin.risk_level} />
        ) : (
          "—"
        ),
      },
      {
        label: "终验",
        value: acceptance.final_status || "—",
        tone: acceptance.final_blocked ? "red" : "default",
      },
      {
        label: "合同额",
        value: formatMoney(summary?.project?.contract_amount),
      },
    ];
  }, [summary]);

  const handleProjectChange = (value) => {
    const params = new URLSearchParams(searchParams);
    params.set("projectId", value);
    setSearchParams(params, { replace: true });
  };

  const handleTabChange = (value) => {
    const params = new URLSearchParams(searchParams);
    params.set("tab", value);
    setSearchParams(params, { replace: true });
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="项目经理工作台"
        description="单屏聚合进度、齐套、风险、毛利与验收，支持按项目切换"
        actions={
          <Button variant="outline" size="sm" onClick={reload} disabled={loading}>
            <RefreshCw className={`mr-2 h-4 w-4 ${loading ? "animate-spin" : ""}`} />
            刷新
          </Button>
        }
      />

      <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
        <div className="w-full max-w-md">
          <Select value={projectId || undefined} onValueChange={handleProjectChange}>
            <SelectTrigger>
              <SelectValue placeholder="选择项目" />
            </SelectTrigger>
            <SelectContent>
              {projects.map((p) => (
                <SelectItem key={p.id} value={String(p.id)}>
                  {p.project_code} · {p.project_name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <div className="flex flex-wrap gap-2">
          {projectId ? (
            <>
              <ShortcutLink to={`/projects/${projectId}`}>项目详情</ShortcutLink>
              <ShortcutLink to={`/projects/${projectId}/workspace`}>
                工作区
              </ShortcutLink>
            </>
          ) : null}
        </div>
      </div>

      {error ? <ApiIntegrationError error={error} onRetry={reload} /> : null}
      {loading && !summary ? <LoadingSpinner /> : null}

      {!loading && !projectId && projects.length === 0 ? (
        <EmptyHint>暂无可见项目</EmptyHint>
      ) : null}

      {summary ? (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
            {metrics.map((m) => (
              <MetricCard key={m.label} label={m.label} value={m.value} tone={m.tone} />
            ))}
          </div>

          <Tabs value={activeTab} onValueChange={handleTabChange}>
            <TabsList className="grid w-full grid-cols-5">
              {PM_TABS.map((tab) => (
                <TabsTrigger key={tab.value} value={tab.value} className="gap-1">
                  <tab.icon className="h-3.5 w-3.5" />
                  {tab.label}
                </TabsTrigger>
              ))}
            </TabsList>
            <TabsContent value="progress">
              <ProgressTab summary={summary} />
            </TabsContent>
            <TabsContent value="kit">
              <KitTab summary={summary} />
            </TabsContent>
            <TabsContent value="risks">
              <RisksTab summary={summary} />
            </TabsContent>
            <TabsContent value="margin">
              <MarginTab summary={summary} />
            </TabsContent>
            <TabsContent value="acceptance">
              <AcceptanceTab summary={summary} />
            </TabsContent>
          </Tabs>
        </>
      ) : null}
    </div>
  );
}
