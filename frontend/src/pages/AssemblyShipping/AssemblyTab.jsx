import { useCallback, useEffect, useState } from "react";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { Badge } from "../../components/ui/badge";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "../../components/ui/select";
import { assemblyShippingApi } from "../../services/api/assemblyShipping";
import { ASSEMBLY_STAGES, BLOCKER_TYPES, stageIndex } from "./constants";

function StageBar({ stage, blocked }) {
  const current = stageIndex(stage);
  return (
    <div className="flex flex-wrap gap-1">
      {ASSEMBLY_STAGES.map((s, idx) => {
        const done = idx <= current;
        return (
          <span
            key={s.value}
            className={`rounded px-2 py-0.5 text-xs ${
              blocked && idx === current
                ? "bg-red-100 text-red-800"
                : done
                  ? "bg-emerald-100 text-emerald-800"
                  : "bg-slate-100 text-slate-500"
            }`}
          >
            {s.label}
          </span>
        );
      })}
    </div>
  );
}

export default function AssemblyTab({ projectId, canWrite }) {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [tasks, setTasks] = useState([]);
  const [summary, setSummary] = useState(null);
  const [newProjectId, setNewProjectId] = useState(projectId || "");
  const [stationName, setStationName] = useState("");
  const [blockerForm, setBlockerForm] = useState(null);

  const reload = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const params = {};
      if (projectId) params.project_id = projectId;
      const [listRes, sumRes] = await Promise.all([
        assemblyShippingApi.listTasks(params),
        assemblyShippingApi.assemblySummary(params),
      ]);
      setTasks(listRes?.data?.items || []);
      setSummary(sumRes?.data || null);
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || "加载失败");
    } finally {
      setLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    reload();
  }, [reload]);

  const handleCreate = async () => {
    if (!newProjectId) return;
    try {
      await assemblyShippingApi.createTask({
        project_id: Number(newProjectId),
        station_name: stationName || undefined,
      });
      setStationName("");
      await reload();
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || "创建失败");
    }
  };

  const handleAdvance = async (taskId) => {
    try {
      await assemblyShippingApi.advanceTask(taskId);
      await reload();
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || "推进失败");
    }
  };

  const handleReportBlocker = async () => {
    if (!blockerForm?.taskId || !blockerForm.title) return;
    try {
      await assemblyShippingApi.reportBlocker(blockerForm.taskId, {
        blocker_type: blockerForm.blocker_type || "MATERIAL_SHORTAGE",
        title: blockerForm.title,
        station_name: blockerForm.station_name || undefined,
        linked_ref: blockerForm.linked_ref || undefined,
      });
      setBlockerForm(null);
      await reload();
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || "上报阻塞失败");
    }
  };

  const handleResolve = async (blockerId) => {
    try {
      await assemblyShippingApi.resolveBlocker(blockerId, {
        resolution_note: "已排查解除",
      });
      await reload();
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || "解除失败");
    }
  };

  if (loading) {
    return <div className="text-sm text-muted-foreground">Loading assembly tasks…</div>;
  }

  return (
    <div className="space-y-4">
      {error ? (
        <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
          {error}
        </div>
      ) : null}

      {summary ? (
        <div className="grid gap-3 sm:grid-cols-4">
          <div className="rounded border p-3">
            <div className="text-xs text-muted-foreground">In-progress</div>
            <div className="text-2xl font-semibold">{summary.in_progress_machines}</div>
          </div>
          <div className="rounded border p-3">
            <div className="text-xs text-muted-foreground">Blocked</div>
            <div className="text-2xl font-semibold text-red-600">{summary.blocked_count}</div>
          </div>
          <div className="rounded border p-3">
            <div className="text-xs text-muted-foreground">Completion</div>
            <div className="text-2xl font-semibold">
              {Math.round((summary.completion_rate || 0) * 100)}%
            </div>
          </div>
          <div className="rounded border p-3">
            <div className="text-xs text-muted-foreground">Predicted FAT ready</div>
            <div className="text-sm font-medium">
              {summary.earliest_predicted_fat_ready || "—"}
            </div>
          </div>
        </div>
      ) : null}

      {canWrite ? (
        <div className="flex flex-wrap items-end gap-2 rounded border p-3">
          <div>
            <label className="text-xs text-muted-foreground">Project ID</label>
            <Input
              value={newProjectId}
              onChange={(e) => setNewProjectId(e.target.value)}
              placeholder="project id"
              className="w-36"
            />
          </div>
          <div>
            <label className="text-xs text-muted-foreground">Station</label>
            <Input
              value={stationName}
              onChange={(e) => setStationName(e.target.value)}
              placeholder="station name"
              className="w-40"
            />
          </div>
          <Button type="button" onClick={handleCreate}>
            Create task
          </Button>
        </div>
      ) : null}

      <div className="space-y-3">
        {tasks.map((task) => (
          <div
            key={task.id}
            className={`rounded border p-4 ${
              task.status === "BLOCKED" ? "border-red-300 bg-red-50/40" : ""
            }`}
          >
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <div className="font-medium">
                {task.task_no}
                <span className="ml-2 text-sm text-muted-foreground">
                  Project #{task.project_id}
                  {task.machine_id ? ` / Machine #${task.machine_id}` : ""}
                  {task.station_name ? ` @ ${task.station_name}` : ""}
                </span>
              </div>
              <div className="flex items-center gap-2">
                <Badge variant={task.status === "BLOCKED" ? "destructive" : "secondary"}>
                  {task.status}
                </Badge>
                <span className="text-sm">{task.progress_pct}%</span>
              </div>
            </div>
            <StageBar stage={task.stage} blocked={task.status === "BLOCKED"} />
            {task.predicted_fat_ready_date ? (
              <div className="mt-2 text-xs text-muted-foreground">
                Predicted FAT ready: {task.predicted_fat_ready_date}
              </div>
            ) : null}
            {(task.blockers || []).filter((b) => b.status === "OPEN").length > 0 ? (
              <div className="mt-3 space-y-1">
                {(task.blockers || [])
                  .filter((b) => b.status === "OPEN")
                  .map((b) => (
                    <div
                      key={b.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded bg-red-100/70 px-2 py-1 text-sm"
                    >
                      <span>
                        [{b.blocker_type}] {b.title}
                        {b.linked_ref ? ` → ${b.linked_ref}` : ""}
                      </span>
                      {canWrite ? (
                        <Button size="sm" variant="outline" onClick={() => handleResolve(b.id)}>
                          Resolve
                        </Button>
                      ) : null}
                    </div>
                  ))}
              </div>
            ) : null}
            {canWrite && task.status !== "COMPLETED" ? (
              <div className="mt-3 flex flex-wrap gap-2">
                <Button
                  size="sm"
                  disabled={task.status === "BLOCKED" || task.stage === "FAT_READY"}
                  onClick={() => handleAdvance(task.id)}
                >
                  Advance stage
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() =>
                    setBlockerForm({
                      taskId: task.id,
                      blocker_type: "MATERIAL_SHORTAGE",
                      title: "",
                      station_name: task.station_name || "",
                      linked_ref: "",
                    })
                  }
                >
                  Report blocker
                </Button>
              </div>
            ) : null}
          </div>
        ))}
        {tasks.length === 0 ? (
          <div className="text-sm text-muted-foreground">No assembly tasks yet.</div>
        ) : null}
      </div>

      {blockerForm ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-md space-y-3 rounded-lg bg-white p-4 shadow-lg">
            <h3 className="font-medium">Report blocker</h3>
            <Select
              value={blockerForm.blocker_type}
              onValueChange={(v) => setBlockerForm({ ...blockerForm, blocker_type: v })}
            >
              <SelectTrigger>
                <SelectValue placeholder="Type" />
              </SelectTrigger>
              <SelectContent>
                {BLOCKER_TYPES.map((t) => (
                  <SelectItem key={t.value} value={t.value}>
                    {t.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <Input
              placeholder="Title"
              value={blockerForm.title}
              onChange={(e) => setBlockerForm({ ...blockerForm, title: e.target.value })}
            />
            <Input
              placeholder="Linked issue / merge ref"
              value={blockerForm.linked_ref}
              onChange={(e) =>
                setBlockerForm({ ...blockerForm, linked_ref: e.target.value })
              }
            />
            <div className="flex justify-end gap-2">
              <Button variant="outline" onClick={() => setBlockerForm(null)}>
                Cancel
              </Button>
              <Button onClick={handleReportBlocker}>Submit</Button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
