/**
 * 研发工程师极简工作台
 * 我的任务 / BOM·ECN 快捷入口 / 快捷工时 / 统一待办
 */
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Clock,
  Copy,
  FileText,
  Package,
  RefreshCw,
  Sparkles,
} from "lucide-react";
import { PageHeader } from "../../../components/layout";
import {
  ApiIntegrationError,
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Input,
  LoadingSpinner,
  toast,
} from "../../../components/ui";
import { taskCenterApi } from "../../../services/api/taskCenter";
import { roleWorkbenchApi } from "../../../services/api/roleWorkbench";
import { EmptyHint, MetricCard, ShortcutLink, unwrapData } from "../shared";

function TaskReportRow({ task, onReported }) {
  const [hours, setHours] = useState("8");
  const [saving, setSaving] = useState(false);

  const handleReport = async () => {
    const value = Number(hours);
    if (!value || value <= 0) {
      toast.error("请输入有效工时");
      return;
    }
    try {
      setSaving(true);
      await roleWorkbenchApi.reportHoursFromTask({
        task_id: task.id,
        hours: value,
        work_content: `报工：${task.title || task.task_code || task.id}`,
      });
      toast.success("已从任务卡片报工");
      onReported?.();
    } catch (err) {
      console.error(err);
      toast.error(err?.response?.data?.detail || "报工失败");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="flex flex-col gap-3 rounded-xl border border-white/10 p-3 md:flex-row md:items-center md:justify-between">
      <div className="min-w-0 flex-1">
        <div className="truncate font-medium text-slate-100">
          {task.title || task.task_code}
        </div>
        <div className="mt-1 flex flex-wrap gap-2 text-xs text-slate-500">
          <span>{task.project_code || task.project_name || "未关联项目"}</span>
          <Badge className="bg-slate-500/20 text-slate-300">{task.status}</Badge>
          {task.priority ? (
            <Badge className="bg-sky-500/20 text-sky-300">{task.priority}</Badge>
          ) : null}
        </div>
      </div>
      <div className="flex items-center gap-2">
        <Input
          type="number"
          min="0.5"
          step="0.5"
          value={hours}
          onChange={(e) => setHours(e.target.value)}
          className="w-24"
          aria-label="报工工时"
        />
        <Button size="sm" onClick={handleReport} disabled={saving}>
          <Clock className="mr-1 h-4 w-4" />
          报工
        </Button>
      </div>
    </div>
  );
}

function InboxSection({ title, items, emptyText }) {
  return (
    <Card hover={false}>
      <CardHeader>
        <CardTitle className="text-base">
          {title}
          <Badge className="ml-2 bg-slate-500/20 text-slate-300">
            {(items || []).length}
          </Badge>
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-2">
        {(items || []).length === 0 ? (
          <EmptyHint>{emptyText}</EmptyHint>
        ) : (
          (items || []).map((item) => (
            <Link
              key={item.id || item.path || item.link || item.title}
              to={item.path || item.link || "#"}
              className="block rounded-lg border border-white/5 px-3 py-2 transition hover:border-white/20 hover:bg-white/[0.03]"
            >
              <div className="font-medium text-slate-200">
                {item.title ||
                  item.name ||
                  item.review_name ||
                  item.review_no ||
                  item.ecn_title ||
                  item.ecn_no ||
                  item.material_name ||
                  item.material_code}
              </div>
              <div className="mt-1 text-xs text-slate-500">
                {item.subtitle ||
                  item.reason ||
                  item.conclusion ||
                  item.approval_status ||
                  item.status ||
                  item.project_code ||
                  item.material_code}
              </div>
            </Link>
          ))
        )}
      </CardContent>
    </Card>
  );
}

export default function EngineerWorkbench() {
  const [tasks, setTasks] = useState([]);
  const [inbox, setInbox] = useState(null);
  const [loading, setLoading] = useState(true);
  const [copying, setCopying] = useState(false);
  const [error, setError] = useState(null);

  const reload = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const [taskRes, inboxRes] = await Promise.all([
        taskCenterApi.getMyTasks({ page: 1, page_size: 20, status: "IN_PROGRESS" }),
        roleWorkbenchApi.getEngineerInbox({ limit: 10 }),
      ]);
      const taskData = unwrapData(taskRes);
      const taskItems =
        taskData?.items || taskData?.tasks || (Array.isArray(taskData) ? taskData : []);
      setTasks(taskItems);
      setInbox(unwrapData(inboxRes));
    } catch (err) {
      console.error("Failed to load engineer workbench:", err);
      setError(err);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    reload();
  }, [reload]);

  const handleCopyYesterday = async () => {
    try {
      setCopying(true);
      const res = await roleWorkbenchApi.copyYesterdayTimesheet();
      const data = unwrapData(res) || {};
      toast.success(
        `已复制昨日工时 ${data.copied ?? 0} 条` +
          (data.skipped ? `，跳过 ${data.skipped} 条重复` : ""),
      );
    } catch (err) {
      console.error(err);
      toast.error(err?.response?.data?.detail || "复制昨日工时失败");
    } finally {
      setCopying(false);
    }
  };

  const rejected = inbox?.rejected_technical_reviews || [];
  const pendingEcn = inbox?.pending_ecn_approvals || [];
  const reuse = inbox?.stagnant_reuse_suggestions || [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="研发工程师工作台"
        description="聚焦我的任务、BOM/ECN 入口、快捷报工与统一待办"
        actions={
          <div className="flex gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={handleCopyYesterday}
              disabled={copying}
            >
              <Copy className={`mr-2 h-4 w-4 ${copying ? "animate-pulse" : ""}`} />
              一键复制昨日工时
            </Button>
            <Button variant="outline" size="sm" onClick={reload} disabled={loading}>
              <RefreshCw className={`mr-2 h-4 w-4 ${loading ? "animate-spin" : ""}`} />
              刷新
            </Button>
          </div>
        }
      />

      {error ? <ApiIntegrationError error={error} onRetry={reload} /> : null}

      <div className="grid gap-3 md:grid-cols-4">
        <MetricCard label="进行中任务" value={tasks.length} tone="blue" />
        <MetricCard label="退回技术评审" value={rejected.length} tone={rejected.length ? "red" : "default"} />
        <MetricCard label="待处理 ECN" value={pendingEcn.length} tone={pendingEcn.length ? "yellow" : "default"} />
        <MetricCard label="呆滞料复用建议" value={reuse.length} />
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2" hover={false}>
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle className="text-base">我的任务 · 直接报工</CardTitle>
            <ShortcutLink to="/project/management-center?tab=tasks">任务中心</ShortcutLink>
          </CardHeader>
          <CardContent className="space-y-3">
            {loading ? <LoadingSpinner /> : null}
            {!loading && tasks.length === 0 ? (
              <EmptyHint>暂无进行中的任务</EmptyHint>
            ) : null}
            {tasks.map((task) => (
              <TaskReportRow key={task.id} task={task} onReported={reload} />
            ))}
          </CardContent>
        </Card>

        <Card hover={false}>
          <CardHeader>
            <CardTitle className="text-base">快捷入口</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <Button asChild className="w-full justify-start" variant="outline">
              <Link to="/bom">
                <Package className="mr-2 h-4 w-4" />
                BOM 管理
              </Link>
            </Button>
            <Button asChild className="w-full justify-start" variant="outline">
              <Link to="/change-management/ecn-center">
                <FileText className="mr-2 h-4 w-4" />
                ECN 中心
              </Link>
            </Button>
            <Button asChild className="w-full justify-start" variant="outline">
              <Link to="/timesheet">
                <Clock className="mr-2 h-4 w-4" />
                工时填报
              </Link>
            </Button>
            <Button asChild className="w-full justify-start" variant="outline">
              <Link to="/technical-reviews">
                <Sparkles className="mr-2 h-4 w-4" />
                技术评审
              </Link>
            </Button>
            <Button asChild className="w-full justify-start" variant="outline">
              <Link to="/design-review-bom-baseline">
                <Package className="mr-2 h-4 w-4" />
                设计评审 / BOM 基线
              </Link>
            </Button>
          </CardContent>
        </Card>
      </div>

      <div>
        <h2 className="mb-3 text-lg font-semibold text-slate-100">统一待办区</h2>
        <div className="grid gap-4 lg:grid-cols-3">
          <InboxSection
            title="被退回的技术评审"
            items={rejected}
            emptyText="没有被退回的技术评审"
          />
          <InboxSection
            title="待处理 ECN 审批"
            items={pendingEcn}
            emptyText="没有待处理的 ECN"
          />
          <InboxSection
            title="呆滞料复用建议"
            items={reuse}
            emptyText="暂无呆滞料复用建议"
          />
        </div>
      </div>
    </div>
  );
}
