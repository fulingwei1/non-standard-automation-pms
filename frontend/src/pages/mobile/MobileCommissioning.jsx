/**
 * Mobile Commissioning Workbench - 现场调试移动工作台（F13）
 */
import { useCallback, useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import {
  AlertCircle,
  ArrowLeft,
  BookOpen,
  CheckCircle2,
  ClipboardList,
  Clock3,
  PauseCircle,
  PenLine,
  RefreshCw,
  Wrench,
} from "lucide-react";
import { Button } from "../../components/ui/button";
import { Card, CardContent } from "../../components/ui/card";
import { cn } from "../../lib/utils";
import { acceptanceLossApi } from "../../services/api/acceptanceLoss";
import { fieldCommissioningApi } from "../../services/api/fieldCommissioning";
import {
  LIGHT_CLASS,
  LIGHT_LABEL,
  todayIsoDate,
  unwrapData,
  unwrapList,
} from "./mobileCommissioningHelpers";
import {
  CheckSignPanel,
  ExpensePanel,
  IssuePanel,
  KnowledgePanel,
  StandbyPanel,
  TaskListPanel,
} from "./MobileCommissioningPanels";

const TABS = [
  { id: "tasks", label: "任务", icon: ClipboardList },
  { id: "issue", label: "问题", icon: Wrench },
  { id: "expense", label: "工时", icon: Clock3 },
  { id: "standby", label: "窝工", icon: PauseCircle },
  { id: "check", label: "验收", icon: PenLine },
  { id: "knowledge", label: "知识", icon: BookOpen },
];

export default function MobileCommissioning() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [tab, setTab] = useState(searchParams.get("tab") || "tasks");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [tasks, setTasks] = useState([]);
  const [selectedTask, setSelectedTask] = useState(null);
  const [issueForm, setIssueForm] = useState({
    description: "",
    category: "MECHANICAL",
    severity: "medium",
    responsible_dept: "",
    photo_url: "",
    module_id: "",
    module_version_id: "",
    mark_non_module: false,
  });
  const [expenseForm, setExpenseForm] = useState({
    expense_date: todayIsoDate(),
    labor_hours: "",
    travel_transport: "",
    travel_lodging: "",
    travel_allowance: "",
  });
  const [signForm, setSignForm] = useState({
    signer_name: "",
    signature_image: "",
    site_photo_urls: "",
  });
  const [knowledgeKeyword, setKnowledgeKeyword] = useState("");
  const [knowledgeModel, setKnowledgeModel] = useState("");
  const [knowledgeRows, setKnowledgeRows] = useState([]);
  const [standbyRows, setStandbyRows] = useState([]);
  const [standbyForm, setStandbyForm] = useState({
    reason_code: "MISSING_MATERIAL",
    started_at: "",
    standby_hours: "",
    travel_expense_amount: "",
    reason_detail: "",
    photo_urls: "",
  });
  const [standbyConfirmForm, setStandbyConfirmForm] = useState({
    customer_signer_name: "",
    signature_image: "",
  });

  const openTask = useCallback(async (taskId) => {
    const res = await fieldCommissioningApi.loop.getTask(taskId);
    setSelectedTask(unwrapData(res));
  }, []);

  const loadStandbys = useCallback(async (projectId) => {
    if (!projectId) {
      setStandbyRows([]);
      return;
    }
    const res = await acceptanceLossApi.listStandbys({
      project_id: projectId,
      page_size: 50,
    });
    const payload = unwrapData(res);
    setStandbyRows(payload?.items || []);
  }, []);

  const loadTasks = useCallback(async () => {
    try {
      setLoading(true);
      setError("");
      const params = { page: 1, page_size: 50, mine: true };
      if (statusFilter !== "all") params.status = statusFilter;
      const res = await fieldCommissioningApi.loop.listTasks(params);
      const list = unwrapList(res);
      setTasks(list);
      if (list.length > 0) {
        setSelectedTask((prev) => {
          const keepId = prev?.id;
          const next = keepId ? list.find((t) => t.id === keepId) || list[0] : list[0];
          openTask(next.id);
          return prev;
        });
      } else {
        setSelectedTask(null);
      }
    } catch (err) {
      console.error(err);
      setError(err.response?.data?.detail || "加载现场任务失败");
    } finally {
      setLoading(false);
    }
  }, [statusFilter, openTask]);

  useEffect(() => {
    loadTasks();
  }, [loadTasks]);

  const flash = (msg) => {
    setSuccess(msg);
    setTimeout(() => setSuccess(""), 2500);
  };

  const handleReportIssue = async () => {
    if (!selectedTask?.id || !issueForm.description.trim()) {
      setError("请填写故障现象");
      return;
    }
    try {
      setError("");
      await fieldCommissioningApi.loop.reportIssue(selectedTask.id, {
        ...issueForm,
        description: issueForm.description.trim(),
        module_id: issueForm.module_id ? Number(issueForm.module_id) : undefined,
        module_version_id: issueForm.module_version_id
          ? Number(issueForm.module_version_id)
          : undefined,
        mark_non_module: Boolean(issueForm.mark_non_module),
      });
      setIssueForm((p) => ({
        ...p,
        description: "",
        photo_url: "",
        module_id: "",
        module_version_id: "",
        mark_non_module: false,
      }));
      flash("问题已上报");
      await openTask(selectedTask.id);
    } catch (err) {
      setError(err.response?.data?.detail || "问题上报失败");
    }
  };

  const handleEscalate = async (issueId) => {
    try {
      setError("");
      const res = await fieldCommissioningApi.loop.escalateEcn(issueId, { ecn_type: "DESIGN" });
      const ecnNo = unwrapData(res)?.ecn?.ecn_no || unwrapData(res)?.issue?.ecn_no;
      flash(ecnNo ? `已转 ECN ${ecnNo}` : "已转 ECN");
      await openTask(selectedTask.id);
    } catch (err) {
      setError(err.response?.data?.detail || "转 ECN 失败");
    }
  };

  const handleCloseIssue = async (issueId) => {
    try {
      setError("");
      await fieldCommissioningApi.loop.closeIssue(issueId, {
        resolution_note: "现场已处理闭环",
        deposit_knowledge: true,
      });
      flash("问题已关闭并沉淀知识库");
      await openTask(selectedTask.id);
    } catch (err) {
      setError(err.response?.data?.detail || "关闭问题失败");
    }
  };

  const handleExpense = async () => {
    if (!selectedTask?.id) return;
    try {
      setError("");
      await fieldCommissioningApi.loop.createExpense(selectedTask.id, {
        expense_date: expenseForm.expense_date,
        labor_hours: Number(expenseForm.labor_hours || 0),
        travel_transport: Number(expenseForm.travel_transport || 0),
        travel_lodging: Number(expenseForm.travel_lodging || 0),
        travel_allowance: Number(expenseForm.travel_allowance || 0),
      });
      flash("工时/差旅已归集");
      await openTask(selectedTask.id);
    } catch (err) {
      setError(err.response?.data?.detail || "填报失败");
    }
  };

  const handleCheck = async (itemId, resultStatus) => {
    try {
      setError("");
      await fieldCommissioningApi.loop.updateChecklistItem(itemId, {
        result_status: resultStatus,
      });
      flash("检查项已更新");
      await openTask(selectedTask.id);
    } catch (err) {
      setError(err.response?.data?.detail || "更新检查项失败");
    }
  };

  const handleSign = async () => {
    if (!selectedTask?.id || !signForm.signer_name.trim()) {
      setError("请填写客户签字人");
      return;
    }
    try {
      setError("");
      await fieldCommissioningApi.loop.submitConfirmation(selectedTask.id, {
        signer_name: signForm.signer_name.trim(),
        signature_image: signForm.signature_image || `signed:${signForm.signer_name}`,
        site_photo_urls: signForm.site_photo_urls || undefined,
      });
      flash("客户确认已存证");
      await openTask(selectedTask.id);
    } catch (err) {
      setError(err.response?.data?.detail || "签字确认失败");
    }
  };

  const handleSearchKnowledge = async () => {
    try {
      setError("");
      const res = await fieldCommissioningApi.loop.searchKnowledge({
        keyword: knowledgeKeyword || undefined,
        machine_model: knowledgeModel || undefined,
        page: 1,
        page_size: 20,
      });
      setKnowledgeRows(unwrapList(res));
    } catch (err) {
      setError(err.response?.data?.detail || "知识检索失败");
    }
  };

  useEffect(() => {
    if (tab === "standby" && selectedTask?.project_id) {
      loadStandbys(selectedTask.project_id).catch((err) => {
        setError(err.response?.data?.detail || "加载窝工单失败");
      });
    }
  }, [tab, selectedTask?.project_id, loadStandbys]);

  const handleCreateStandby = async () => {
    if (!selectedTask?.project_id) {
      setError("任务未关联项目");
      return;
    }
    if (!standbyForm.started_at) {
      setError("请填写停工开始时间");
      return;
    }
    try {
      setError("");
      await acceptanceLossApi.createStandby({
        project_id: selectedTask.project_id,
        task_id: selectedTask.id,
        reason_code: standbyForm.reason_code,
        reason_detail: standbyForm.reason_detail || undefined,
        started_at: new Date(standbyForm.started_at).toISOString(),
        standby_hours: Number(standbyForm.standby_hours || 0),
        travel_expense_amount: Number(standbyForm.travel_expense_amount || 0),
        photo_urls: standbyForm.photo_urls || undefined,
      });
      flash("窝工单已提交");
      await loadStandbys(selectedTask.project_id);
    } catch (err) {
      setError(err.response?.data?.detail || "提交窝工单失败");
    }
  };

  const handleConfirmStandby = async (standbyId) => {
    const signer = standbyConfirmForm.customer_signer_name.trim();
    const signature = standbyConfirmForm.signature_image.trim();
    if (!signer) {
      setError("请填写客户签字人");
      return;
    }
    if (!signature) {
      setError("请采集客户签字");
      return;
    }
    try {
      setError("");
      await acceptanceLossApi.confirmStandby(standbyId, {
        customer_signer_name: signer,
        signature_image: signature,
      });
      flash("客户已确认窝工单");
      setStandbyConfirmForm({ customer_signer_name: "", signature_image: "" });
      await loadStandbys(selectedTask.project_id);
    } catch (err) {
      setError(err.response?.data?.detail || "确认窝工单失败");
    }
  };

  const budget = selectedTask?.budget_summary;
  const light = budget?.overall_light || "NONE";

  return (
    <div className="min-h-screen bg-slate-50 pb-24">
      <div className="sticky top-0 z-10 border-b border-slate-200 bg-white shadow-sm">
        <div className="flex items-center justify-between px-4 py-3">
          <div className="flex items-center gap-3">
            <Button variant="ghost" size="sm" className="p-2" onClick={() => navigate(-1)}>
              <ArrowLeft className="h-5 w-5" />
            </Button>
            <h1 className="text-lg font-semibold">现场调试工作台</h1>
          </div>
          <Button variant="ghost" size="sm" className="p-2" onClick={loadTasks}>
            <RefreshCw className={cn("h-5 w-5", loading && "animate-spin")} />
          </Button>
        </div>
        <div className="flex gap-1 overflow-x-auto px-2 pb-2">
          {TABS.map((t) => {
            const Icon = t.icon;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => setTab(t.id)}
                className={cn(
                  "flex items-center gap-1 rounded-md px-3 py-1.5 text-sm whitespace-nowrap",
                  tab === t.id ? "bg-slate-900 text-white" : "bg-slate-100 text-slate-700",
                )}
              >
                <Icon className="h-3.5 w-3.5" />
                {t.label}
              </button>
            );
          })}
        </div>
      </div>

      <div className="space-y-4 p-4">
        {error ? (
          <div className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        ) : null}
        {success ? (
          <div className="flex items-start gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-700">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{success}</span>
          </div>
        ) : null}

        {selectedTask ? (
          <Card>
            <CardContent className="space-y-2 p-4">
              <div className="flex items-center justify-between gap-2">
                <div>
                  <p className="font-semibold text-slate-900">{selectedTask.task_no}</p>
                  <p className="text-xs text-slate-500">
                    {selectedTask.phase} · {selectedTask.project_name}
                  </p>
                </div>
                <span className={cn("rounded px-2 py-0.5 text-xs", LIGHT_CLASS[light])}>
                  成本{LIGHT_LABEL[light]}
                </span>
              </div>
              {budget ? (
                <p className="text-xs text-slate-600">
                  工时 {budget.labor_hours_actual}/{budget.labor_hours_budget}h · 差旅{" "}
                  {budget.travel_amount_actual}/{budget.travel_amount_budget}元
                </p>
              ) : null}
            </CardContent>
          </Card>
        ) : null}

        {tab === "tasks" ? (
          <TaskListPanel
            loading={loading}
            tasks={tasks}
            selectedTask={selectedTask}
            statusFilter={statusFilter}
            onStatusFilter={setStatusFilter}
            onOpenTask={openTask}
          />
        ) : null}
        {tab === "issue" && selectedTask ? (
          <IssuePanel
            selectedTask={selectedTask}
            issueForm={issueForm}
            setIssueForm={setIssueForm}
            onReport={handleReportIssue}
            onEscalate={handleEscalate}
            onClose={handleCloseIssue}
          />
        ) : null}
        {tab === "expense" && selectedTask ? (
          <ExpensePanel
            expenseForm={expenseForm}
            setExpenseForm={setExpenseForm}
            onSubmit={handleExpense}
          />
        ) : null}
        {tab === "standby" && selectedTask ? (
          <StandbyPanel
            selectedTask={selectedTask}
            standbyForm={standbyForm}
            setStandbyForm={setStandbyForm}
            standbyRows={standbyRows}
            standbyConfirmForm={standbyConfirmForm}
            setStandbyConfirmForm={setStandbyConfirmForm}
            onCreate={handleCreateStandby}
            onConfirm={handleConfirmStandby}
          />
        ) : null}
        {tab === "check" && selectedTask ? (
          <CheckSignPanel
            selectedTask={selectedTask}
            signForm={signForm}
            setSignForm={setSignForm}
            onCheck={handleCheck}
            onSign={handleSign}
          />
        ) : null}
        {tab === "knowledge" ? (
          <KnowledgePanel
            knowledgeKeyword={knowledgeKeyword}
            setKnowledgeKeyword={setKnowledgeKeyword}
            knowledgeModel={knowledgeModel}
            setKnowledgeModel={setKnowledgeModel}
            knowledgeRows={knowledgeRows}
            onSearch={handleSearchKnowledge}
          />
        ) : null}
        {!selectedTask && tab !== "tasks" && tab !== "knowledge" ? (
          <p className="text-sm text-slate-500">请先在「任务」中选择一条现场任务</p>
        ) : null}
      </div>
    </div>
  );
}
