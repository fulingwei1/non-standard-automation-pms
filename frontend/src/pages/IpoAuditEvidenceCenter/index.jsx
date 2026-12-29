import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FileSearch,
  Loader2,
  RefreshCw,
  ShieldAlert,
  XCircle,
} from "lucide-react";
import { PageHeader } from "../../components/layout";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Input } from "../../components/ui";
import { useIpoAuditEvidence } from "./hooks/useIpoAuditEvidence";

const RISK_STYLES = {
  low: "bg-emerald-100 text-emerald-800",
  medium: "bg-amber-100 text-amber-800",
  high: "bg-orange-100 text-orange-800",
  critical: "bg-rose-100 text-rose-800",
};

const STATUS_META = {
  complete: { label: "Complete", className: "bg-emerald-100 text-emerald-800", Icon: CheckCircle2 },
  missing: { label: "Missing", className: "bg-rose-100 text-rose-800", Icon: XCircle },
  abnormal: { label: "Abnormal", className: "bg-amber-100 text-amber-800", Icon: AlertTriangle },
};

function RiskBadge({ level }) {
  const key = level || "critical";
  return (
    <span className={`inline-flex rounded px-2 py-0.5 text-xs font-medium ${RISK_STYLES[key] || RISK_STYLES.critical}`}>
      {key}
    </span>
  );
}

function NodeStatusBadge({ status }) {
  const meta = STATUS_META[status] || STATUS_META.missing;
  const Icon = meta.Icon;
  return (
    <span className={`inline-flex items-center gap-1 rounded px-2 py-0.5 text-xs font-medium ${meta.className}`}>
      <Icon className="h-3.5 w-3.5" />
      {meta.label}
    </span>
  );
}

export default function IpoAuditEvidenceCenter() {
  const {
    keyword,
    setKeyword,
    period,
    setPeriod,
    riskLevel,
    setRiskLevel,
    overview,
    selectedProjectId,
    healthcheck,
    timeline,
    loading,
    detailLoading,
    exporting,
    error,
    loadOverview,
    selectProject,
    exportProject,
    exportBatch,
  } = useIpoAuditEvidence();

  const summary = overview?.summary;
  const items = overview?.items || [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="IPO Audit Evidence Center"
        description="BJSE IPO readiness scan, gap drill-down, timeline trace, and one-click evidence ZIP export."
        icon={FileSearch}
        actions={
          <div className="flex gap-2">
            <Button variant="outline" onClick={loadOverview} disabled={loading}>
              <RefreshCw className={`mr-2 h-4 w-4 ${loading ? "animate-spin" : ""}`} />
              Refresh
            </Button>
            <Button onClick={exportBatch} disabled={exporting}>
              {exporting ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <Download className="mr-2 h-4 w-4" />}
              Export Batch ZIP
            </Button>
          </div>
        }
      />

      {error ? (
        <div className="flex items-center gap-2 rounded border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          <ShieldAlert className="h-4 w-4" />
          {error}
        </div>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Filters</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-3 md:grid-cols-4">
          <Input
            placeholder="Keyword (code / name / customer)"
            value={keyword}
            onChange={(e) => setKeyword(e.target.value)}
          />
          <Input
            placeholder="Accounting period YYYY-MM"
            value={period}
            onChange={(e) => setPeriod(e.target.value)}
          />
          <select
            className="h-10 rounded-md border border-input bg-background px-3 text-sm"
            value={riskLevel}
            onChange={(e) => setRiskLevel(e.target.value)}
            aria-label="Risk level filter"
          >
            <option value="">All risk levels</option>
            <option value="low">low</option>
            <option value="medium">medium</option>
            <option value="high">high</option>
            <option value="critical">critical</option>
          </select>
          <Button variant="secondary" onClick={loadOverview} disabled={loading}>
            Apply
          </Button>
        </CardContent>
      </Card>

      <div className="grid gap-4 md:grid-cols-4">
        <Card>
          <CardContent className="pt-6">
            <div className="text-sm text-muted-foreground">Projects</div>
            <div className="mt-1 text-2xl font-semibold">{summary?.project_count ?? 0}</div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="pt-6">
            <div className="text-sm text-muted-foreground">Avg readiness</div>
            <div className="mt-1 text-2xl font-semibold">{summary?.avg_readiness_score ?? 0}</div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="pt-6">
            <div className="text-sm text-muted-foreground">Low / Medium</div>
            <div className="mt-1 text-2xl font-semibold">
              {(summary?.risk_counts?.low ?? 0)} / {(summary?.risk_counts?.medium ?? 0)}
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="pt-6">
            <div className="text-sm text-muted-foreground">High / Critical</div>
            <div className="mt-1 text-2xl font-semibold">
              {(summary?.risk_counts?.high ?? 0)} / {(summary?.risk_counts?.critical ?? 0)}
            </div>
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-6 lg:grid-cols-5">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle className="text-base">Readiness overview</CardTitle>
          </CardHeader>
          <CardContent>
            {loading ? (
              <div className="flex items-center gap-2 text-sm text-muted-foreground">
                <Loader2 className="h-4 w-4 animate-spin" />
                Loading...
              </div>
            ) : items.length === 0 ? (
              <p className="text-sm text-muted-foreground">No projects found.</p>
            ) : (
              <ul className="divide-y">
                {items.map((item) => (
                  <li key={item.project_id}>
                    <button
                      type="button"
                      className={`flex w-full items-start justify-between gap-3 px-1 py-3 text-left hover:bg-muted/40 ${
                        selectedProjectId === item.project_id ? "bg-muted/60" : ""
                      }`}
                      onClick={() => selectProject(item.project_id)}
                    >
                      <div>
                        <div className="font-medium">{item.project_code}</div>
                        <div className="text-sm text-muted-foreground">{item.project_name}</div>
                        <div className="mt-1 text-xs text-muted-foreground">
                          gaps: {item.gap_count ?? 0}
                        </div>
                      </div>
                      <div className="text-right">
                        <div className="text-lg font-semibold">{item.readiness_score}</div>
                        <RiskBadge level={item.risk_level} />
                      </div>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>

        <Card className="lg:col-span-3">
          <CardHeader className="flex flex-row items-center justify-between space-y-0">
            <CardTitle className="text-base">
              {healthcheck
                ? `${healthcheck.project_code} — node gaps & timeline`
                : "Select a project"}
            </CardTitle>
            {healthcheck ? (
              <Button
                size="sm"
                onClick={() => exportProject(healthcheck.project_id)}
                disabled={exporting}
              >
                {exporting ? (
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                ) : (
                  <Download className="mr-2 h-4 w-4" />
                )}
                Download ZIP
              </Button>
            ) : null}
          </CardHeader>
          <CardContent className="space-y-6">
            {detailLoading ? (
              <div className="flex items-center gap-2 text-sm text-muted-foreground">
                <Loader2 className="h-4 w-4 animate-spin" />
                Loading detail...
              </div>
            ) : !healthcheck ? (
              <p className="text-sm text-muted-foreground">
                Choose a project on the left to drill into the 8 evidence nodes and full-chain timeline.
              </p>
            ) : (
              <>
                <div className="flex flex-wrap items-center gap-3">
                  <Badge variant="outline">Score {healthcheck.readiness_score}</Badge>
                  <RiskBadge level={healthcheck.risk_level} />
                  <span className="text-sm text-muted-foreground">
                    complete {healthcheck.node_counts?.complete ?? 0} / missing{" "}
                    {healthcheck.node_counts?.missing ?? 0} / abnormal{" "}
                    {healthcheck.node_counts?.abnormal ?? 0}
                  </span>
                </div>

                <div className="space-y-3">
                  <h3 className="text-sm font-semibold">Eight evidence nodes</h3>
                  {(healthcheck.nodes || []).map((node) => (
                    <div key={node.key} className="rounded border p-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="font-medium">{node.name}</div>
                        <NodeStatusBadge status={node.status} />
                      </div>
                      <div className="mt-1 text-xs text-muted-foreground">
                        evidence: {node.evidence_count ?? 0} · score: {node.score ?? 0}
                      </div>
                      {(node.gaps || []).length > 0 ? (
                        <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-rose-700">
                          {node.gaps.map((gap) => (
                            <li key={gap}>{gap}</li>
                          ))}
                        </ul>
                      ) : null}
                    </div>
                  ))}
                </div>

                <div className="space-y-3">
                  <h3 className="text-sm font-semibold">Full-chain timeline</h3>
                  {(timeline?.events || []).length === 0 ? (
                    <p className="text-sm text-muted-foreground">No timeline events.</p>
                  ) : (
                    <ol className="space-y-3 border-l pl-4">
                      {timeline.events.map((ev, idx) => (
                        <li key={`${ev.node_key}-${ev.ref_no}-${idx}`} className="relative">
                          <span className="absolute -left-[1.3rem] top-1 h-2.5 w-2.5 rounded-full bg-slate-400" />
                          <div className="text-xs text-muted-foreground">{ev.event_at || "—"}</div>
                          <div className="text-sm font-medium">
                            [{ev.node_name}] {ev.summary || ev.ref_no}
                          </div>
                        </li>
                      ))}
                    </ol>
                  )}
                </div>
              </>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
