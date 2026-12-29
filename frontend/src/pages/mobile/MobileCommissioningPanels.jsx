import { Button } from "../../components/ui/button";
import { Card, CardContent } from "../../components/ui/card";
import { Input } from "../../components/ui/input";
import { Textarea } from "../../components/ui/textarea";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "../../components/ui/select";
import { cn } from "../../lib/utils";
import { CHECK_STATUSES, ISSUE_CATEGORIES } from "./mobileCommissioningHelpers";

export function TaskListPanel({
  loading,
  tasks,
  selectedTask,
  statusFilter,
  onStatusFilter,
  onOpenTask,
}) {
  return (
    <div className="space-y-3">
      <Select value={statusFilter} onValueChange={onStatusFilter}>
        <SelectTrigger>
          <SelectValue placeholder="状态筛选" />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="all">全部状态</SelectItem>
          <SelectItem value="pending">待开始</SelectItem>
          <SelectItem value="in_progress">进行中</SelectItem>
          <SelectItem value="completed">已完成</SelectItem>
        </SelectContent>
      </Select>
      {loading ? <p className="text-sm text-slate-500">加载中...</p> : null}
      {!loading && tasks.length === 0 ? (
        <p className="text-sm text-slate-500">暂无我的现场任务</p>
      ) : null}
      {tasks.map((task) => (
        <button
          key={task.id}
          type="button"
          onClick={() => onOpenTask(task.id)}
          className={cn(
            "w-full rounded-lg border bg-white p-3 text-left shadow-sm",
            selectedTask?.id === task.id
              ? "border-blue-400 ring-1 ring-blue-200"
              : "border-slate-200",
          )}
        >
          <div className="flex items-center justify-between">
            <span className="font-medium">{task.task_no}</span>
            <span className="text-xs text-slate-500">{task.status}</span>
          </div>
          <p className="mt-1 text-sm text-slate-600">{task.project_name}</p>
          <p className="text-xs text-slate-400">
            {task.phase} · {task.address}
          </p>
        </button>
      ))}
    </div>
  );
}

export function IssuePanel({
  selectedTask,
  issueForm,
  setIssueForm,
  onReport,
  onEscalate,
  onClose,
}) {
  return (
    <div className="space-y-3">
      <Card>
        <CardContent className="space-y-3 p-4">
          <h3 className="font-semibold">快速上报</h3>
          <Textarea
            placeholder="故障现象"
            value={issueForm.description}
            onChange={(e) => setIssueForm((p) => ({ ...p, description: e.target.value }))}
          />
          <Select
            value={issueForm.category}
            onValueChange={(v) => setIssueForm((p) => ({ ...p, category: v }))}
          >
            <SelectTrigger>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {ISSUE_CATEGORIES.map((c) => (
                <SelectItem key={c.value} value={c.value}>
                  {c.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          <Input
            placeholder="责任部门"
            value={issueForm.responsible_dept}
            onChange={(e) => setIssueForm((p) => ({ ...p, responsible_dept: e.target.value }))}
          />
          <Input
            placeholder="照片/附件 URL"
            value={issueForm.photo_url}
            onChange={(e) => setIssueForm((p) => ({ ...p, photo_url: e.target.value }))}
          />
          <div className="grid grid-cols-2 gap-2">
            <Input
              type="number"
              placeholder="module_id"
              value={issueForm.module_id || ""}
              onChange={(e) => setIssueForm((p) => ({ ...p, module_id: e.target.value }))}
            />
            <Input
              type="number"
              placeholder="module_version_id"
              value={issueForm.module_version_id || ""}
              onChange={(e) =>
                setIssueForm((p) => ({ ...p, module_version_id: e.target.value }))
              }
            />
          </div>
          <label className="flex items-center gap-2 text-xs text-slate-500">
            <input
              type="checkbox"
              checked={Boolean(issueForm.mark_non_module)}
              onChange={(e) =>
                setIssueForm((p) => ({ ...p, mark_non_module: e.target.checked }))
              }
            />
            非模块/公共问题
          </label>
          <Button className="w-full" onClick={onReport}>
            上报问题
          </Button>
        </CardContent>
      </Card>
      {(selectedTask.issues || []).map((issue) => (
        <Card key={issue.id}>
          <CardContent className="space-y-2 p-4">
            <p className="text-sm font-medium">{issue.description}</p>
            <p className="text-xs text-slate-500">
              {issue.category} · {issue.severity} · {issue.status}
              {issue.ecn_no ? ` · ECN ${issue.ecn_no}` : ""}
            </p>
            <div className="flex gap-2">
              {!issue.ecn_id ? (
                <Button size="sm" variant="outline" onClick={() => onEscalate(issue.id)}>
                  一键转 ECN
                </Button>
              ) : null}
              {issue.status !== "closed" ? (
                <Button size="sm" onClick={() => onClose(issue.id)}>
                  关闭并沉淀
                </Button>
              ) : null}
            </div>
          </CardContent>
        </Card>
      ))}
    </div>
  );
}

export function ExpensePanel({ expenseForm, setExpenseForm, onSubmit }) {
  return (
    <Card>
      <CardContent className="space-y-3 p-4">
        <h3 className="font-semibold">今日工时与差旅</h3>
        <Input
          type="date"
          value={expenseForm.expense_date}
          onChange={(e) => setExpenseForm((p) => ({ ...p, expense_date: e.target.value }))}
        />
        <Input
          type="number"
          placeholder="调试工时（小时）"
          value={expenseForm.labor_hours}
          onChange={(e) => setExpenseForm((p) => ({ ...p, labor_hours: e.target.value }))}
        />
        <Input
          type="number"
          placeholder="交通费"
          value={expenseForm.travel_transport}
          onChange={(e) => setExpenseForm((p) => ({ ...p, travel_transport: e.target.value }))}
        />
        <Input
          type="number"
          placeholder="住宿费"
          value={expenseForm.travel_lodging}
          onChange={(e) => setExpenseForm((p) => ({ ...p, travel_lodging: e.target.value }))}
        />
        <Input
          type="number"
          placeholder="补贴"
          value={expenseForm.travel_allowance}
          onChange={(e) => setExpenseForm((p) => ({ ...p, travel_allowance: e.target.value }))}
        />
        <Button className="w-full" onClick={onSubmit}>
          提交归集
        </Button>
      </CardContent>
    </Card>
  );
}

export function CheckSignPanel({
  selectedTask,
  signForm,
  setSignForm,
  onCheck,
  onSign,
}) {
  return (
    <div className="space-y-3">
      <Card>
        <CardContent className="space-y-3 p-4">
          <h3 className="font-semibold">FAT/SAT 检查项</h3>
          {(selectedTask.checklist_items || []).map((item) => (
            <div key={item.id} className="rounded border border-slate-100 p-2">
              <p className="text-sm font-medium">{item.item_name}</p>
              <p className="text-xs text-slate-500">{item.result_status}</p>
              <div className="mt-2 flex flex-wrap gap-1">
                {CHECK_STATUSES.filter((s) => s.value !== "PENDING").map((s) => (
                  <Button
                    key={s.value}
                    size="sm"
                    variant={item.result_status === s.value ? "default" : "outline"}
                    onClick={() => onCheck(item.id, s.value)}
                  >
                    {s.label}
                  </Button>
                ))}
              </div>
            </div>
          ))}
        </CardContent>
      </Card>
      <Card>
        <CardContent className="space-y-3 p-4">
          <h3 className="font-semibold">客户签字确认</h3>
          <Input
            placeholder="签字人姓名"
            value={signForm.signer_name}
            onChange={(e) => setSignForm((p) => ({ ...p, signer_name: e.target.value }))}
          />
          <Input
            placeholder="签名图片 dataURL / 路径"
            value={signForm.signature_image}
            onChange={(e) => setSignForm((p) => ({ ...p, signature_image: e.target.value }))}
          />
          <Input
            placeholder="现场照片 URL（逗号分隔）"
            value={signForm.site_photo_urls}
            onChange={(e) => setSignForm((p) => ({ ...p, site_photo_urls: e.target.value }))}
          />
          <Button className="w-full" onClick={onSign}>
            提交确认存证
          </Button>
        </CardContent>
      </Card>
    </div>
  );
}

const STANDBY_REASONS = [
  { value: "MISSING_MATERIAL", label: "缺来料" },
  { value: "MISSING_UTILITIES", label: "无水电气" },
  { value: "UPSTREAM_NOT_READY", label: "上游设备未就绪" },
  { value: "CUSTOMER_SCHEDULE", label: "客户排产冲突" },
  { value: "OTHER", label: "其他" },
];

export function StandbyPanel({
  selectedTask,
  standbyForm,
  setStandbyForm,
  standbyRows,
  standbyConfirmForm,
  setStandbyConfirmForm,
  onCreate,
  onConfirm,
}) {
  return (
    <div className="space-y-3">
      <Card>
        <CardContent className="space-y-3 p-4">
          <h3 className="font-semibold">客户原因停工/待料</h3>
          {!selectedTask?.project_id ? (
            <p className="text-sm text-slate-500">请先选择已关联项目的现场任务</p>
          ) : (
            <>
              <Select
                value={standbyForm.reason_code}
                onValueChange={(v) =>
                  setStandbyForm((p) => ({ ...p, reason_code: v }))
                }
              >
                <SelectTrigger>
                  <SelectValue placeholder="停工原因" />
                </SelectTrigger>
                <SelectContent>
                  {STANDBY_REASONS.map((r) => (
                    <SelectItem key={r.value} value={r.value}>
                      {r.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <Input
                type="datetime-local"
                value={standbyForm.started_at}
                onChange={(e) =>
                  setStandbyForm((p) => ({ ...p, started_at: e.target.value }))
                }
              />
              <Input
                placeholder="窝工工时（小时）"
                value={standbyForm.standby_hours}
                onChange={(e) =>
                  setStandbyForm((p) => ({ ...p, standby_hours: e.target.value }))
                }
              />
              <Input
                placeholder="窝工差旅费用"
                value={standbyForm.travel_expense_amount}
                onChange={(e) =>
                  setStandbyForm((p) => ({
                    ...p,
                    travel_expense_amount: e.target.value,
                  }))
                }
              />
              <Textarea
                placeholder="原因说明 / 备注"
                value={standbyForm.reason_detail}
                onChange={(e) =>
                  setStandbyForm((p) => ({ ...p, reason_detail: e.target.value }))
                }
              />
              <Input
                placeholder="现场照片 URL（逗号分隔）"
                value={standbyForm.photo_urls}
                onChange={(e) =>
                  setStandbyForm((p) => ({ ...p, photo_urls: e.target.value }))
                }
              />
              <Button className="w-full" onClick={onCreate}>
                提交窝工单
              </Button>
            </>
          )}
        </CardContent>
      </Card>
      {standbyRows.map((row) => (
        <Card key={row.id}>
          <CardContent className="space-y-2 p-4">
            <p className="text-sm font-medium">
              {row.standby_no} · {row.reason_code} · {row.status}
            </p>
            <p className="text-xs text-slate-500">
              {row.standby_hours}h / {row.standby_man_days} 人天 · 差旅 ¥
              {row.travel_expense_amount}
            </p>
            {row.status === "OPEN" ? (
              <div className="space-y-2">
                <Input
                  placeholder="客户签字人姓名"
                  value={standbyConfirmForm?.customer_signer_name || ""}
                  onChange={(e) =>
                    setStandbyConfirmForm((p) => ({
                      ...p,
                      customer_signer_name: e.target.value,
                    }))
                  }
                />
                <Input
                  placeholder="客户签名 dataURL / 路径"
                  value={standbyConfirmForm?.signature_image || ""}
                  onChange={(e) =>
                    setStandbyConfirmForm((p) => ({
                      ...p,
                      signature_image: e.target.value,
                    }))
                  }
                />
                <Button
                  size="sm"
                  className="w-full"
                  onClick={() => onConfirm(row.id)}
                >
                  客户确认签字
                </Button>
              </div>
            ) : null}
          </CardContent>
        </Card>
      ))}
    </div>
  );
}

export function KnowledgePanel({
  knowledgeKeyword,
  setKnowledgeKeyword,
  knowledgeModel,
  setKnowledgeModel,
  knowledgeRows,
  onSearch,
}) {
  return (
    <div className="space-y-3">
      <Input
        placeholder="关键词"
        value={knowledgeKeyword}
        onChange={(e) => setKnowledgeKeyword(e.target.value)}
      />
      <Input
        placeholder="机型"
        value={knowledgeModel}
        onChange={(e) => setKnowledgeModel(e.target.value)}
      />
      <Button className="w-full" onClick={onSearch}>
        检索调试知识库
      </Button>
      {knowledgeRows.map((row) => (
        <Card key={row.id}>
          <CardContent className="space-y-1 p-4">
            <p className="font-medium text-sm">{row.title}</p>
            <p className="text-xs text-slate-500">
              {row.machine_model || "-"} · {row.category || "-"}
            </p>
            <p className="text-sm text-slate-700 line-clamp-3">{row.symptom}</p>
            {row.solution ? (
              <p className="text-xs text-emerald-700">方案：{row.solution}</p>
            ) : null}
          </CardContent>
        </Card>
      ))}
    </div>
  );
}
