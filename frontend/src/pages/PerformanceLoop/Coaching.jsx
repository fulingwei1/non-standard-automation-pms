import { useCallback, useEffect, useState } from "react";
import { PageHeader } from "../../components/layout";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Input,
  Label,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
  Textarea,
  toast,
} from "../../components/ui";
import { performanceLoopApi } from "../../services/api/performanceLoop";
import { emptyToUndef, errText, listItems, toInt } from "./helpers";

const SESSION_TYPES = [
  { value: "ONE_ON_ONE", label: "1:1 辅导" },
  { value: "CHECKIN", label: "Check-in" },
];

const EMPTY_FORM = {
  employee_id: "",
  manager_id: "",
  session_type: "ONE_ON_ONE",
  period: "",
  session_date: "",
  progress_summary: "",
  confidence_score: "",
  risks_blockers: "",
  coaching_feedback: "",
  next_actions: "",
};

function Field({ label, children }) {
  return (
    <div className="space-y-1">
      <Label className="text-xs text-slate-400">{label}</Label>
      {children}
    </div>
  );
}

function SessionCard({ session, onComplete }) {
  return (
    <div className="rounded-lg border border-white/10 px-3 py-3 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          员工 #{session.employee_id} · 经理 #{session.manager_id} · {session.session_date}
          <Badge className="ml-2">{session.session_type}</Badge>
          <Badge className="ml-2">{session.status}</Badge>
        </div>
        {session.status !== "COMPLETED" ? (
          <Button size="sm" variant="outline" onClick={() => onComplete(session.id)}>
            完成
          </Button>
        ) : null}
      </div>
      {session.progress_summary ? (
        <p className="mt-2 text-slate-300">{session.progress_summary}</p>
      ) : null}
      {session.coaching_feedback ? (
        <p className="mt-1 text-slate-400">反馈：{session.coaching_feedback}</p>
      ) : null}
    </div>
  );
}

export default function Coaching() {
  const [sessions, setSessions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [form, setForm] = useState(EMPTY_FORM);
  const [periodFilter, setPeriodFilter] = useState("");

  const loadSessions = useCallback(async () => {
    setLoading(true);
    try {
      const res = await performanceLoopApi.listCoachingSessions({
        page: 1,
        page_size: 50,
        period: emptyToUndef(periodFilter),
      });
      setSessions(listItems(res.data));
    } catch (error) {
      console.error("加载辅导会话失败:", error);
      toast.error(errText(error));
      setSessions([]);
    } finally {
      setLoading(false);
    }
  }, [periodFilter]);

  useEffect(() => {
    loadSessions();
  }, [loadSessions]);

  const updateField = (key, value) => {
    setForm((prev) => ({ ...prev, [key]: value }));
  };

  const handleCreate = async () => {
    const employeeId = toInt(form.employee_id);
    if (!employeeId || !form.session_date) {
      toast.error("请填写员工 ID 与辅导日期");
      return;
    }
    try {
      await performanceLoopApi.createCoachingSession({
        employee_id: employeeId,
        manager_id: toInt(form.manager_id),
        session_type: form.session_type,
        period: emptyToUndef(form.period),
        session_date: form.session_date,
        progress_summary: emptyToUndef(form.progress_summary),
        confidence_score: emptyToUndef(form.confidence_score)
          ? Number(form.confidence_score)
          : undefined,
        risks_blockers: emptyToUndef(form.risks_blockers),
        coaching_feedback: emptyToUndef(form.coaching_feedback),
        next_actions: emptyToUndef(form.next_actions),
      });
      toast.success("辅导会话已创建");
      setForm(EMPTY_FORM);
      await loadSessions();
    } catch (error) {
      console.error("创建辅导会话失败:", error);
      toast.error(errText(error));
    }
  };

  const handleComplete = async (sessionId) => {
    try {
      await performanceLoopApi.completeCoachingSession(sessionId);
      toast.success("辅导会话已完成");
      await loadSessions();
    } catch (error) {
      console.error("完成辅导会话失败:", error);
      toast.error(errText(error));
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader title="过程辅导" description="记录 1:1 辅导与 Check-in，跟踪进展与风险" />
      <Card hover={false}>
        <CardHeader>
          <CardTitle>新建辅导会话</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-3 md:grid-cols-3">
          <Field label="员工 ID">
            <Input value={form.employee_id} onChange={(e) => updateField("employee_id", e.target.value)} />
          </Field>
          <Field label="经理 ID（可选）">
            <Input value={form.manager_id} onChange={(e) => updateField("manager_id", e.target.value)} />
          </Field>
          <Field label="类型">
            <Select value={form.session_type} onValueChange={(value) => updateField("session_type", value)}>
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {SESSION_TYPES.map((item) => (
                  <SelectItem key={item.value} value={item.value}>
                    {item.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </Field>
          <Field label="周期">
            <Input value={form.period} onChange={(e) => updateField("period", e.target.value)} placeholder="2026-Q1" />
          </Field>
          <Field label="日期">
            <Input type="date" value={form.session_date} onChange={(e) => updateField("session_date", e.target.value)} />
          </Field>
          <Field label="信心分 (0-10)">
            <Input
              type="number"
              min="0"
              max="10"
              value={form.confidence_score}
              onChange={(e) => updateField("confidence_score", e.target.value)}
            />
          </Field>
          <Field label="进展摘要">
            <Textarea value={form.progress_summary} onChange={(e) => updateField("progress_summary", e.target.value)} />
          </Field>
          <Field label="风险与阻塞">
            <Textarea value={form.risks_blockers} onChange={(e) => updateField("risks_blockers", e.target.value)} />
          </Field>
          <Field label="辅导反馈">
            <Textarea value={form.coaching_feedback} onChange={(e) => updateField("coaching_feedback", e.target.value)} />
          </Field>
          <div className="md:col-span-3">
            <Button onClick={handleCreate}>创建会话</Button>
          </div>
        </CardContent>
      </Card>

      <Card hover={false}>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle>辅导会话列表</CardTitle>
          <div className="flex gap-2">
            <Input
              className="w-36"
              placeholder="按周期筛选"
              value={periodFilter}
              onChange={(e) => setPeriodFilter(e.target.value)}
            />
            <Button variant="outline" onClick={loadSessions}>
              刷新
            </Button>
          </div>
        </CardHeader>
        <CardContent className="space-y-2">
          {loading ? (
            <p className="text-sm text-slate-400">加载中…</p>
          ) : sessions.length === 0 ? (
            <p className="text-sm text-slate-400">暂无辅导会话</p>
          ) : (
            sessions.map((session) => (
              <SessionCard key={session.id} session={session} onComplete={handleComplete} />
            ))
          )}
        </CardContent>
      </Card>
    </div>
  );
}
