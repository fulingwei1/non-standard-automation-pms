import { useCallback, useEffect, useState } from "react";
import { PageHeader } from "../../components/layout";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
  toast,
} from "../../components/ui";
import { performanceLoopApi } from "../../services/api/performanceLoop";
import { emptyToUndef, errText, listItems, toInt } from "./helpers";
import { InterviewCreateForm, PipCreateForm } from "./InterviewPipForms";

const CURRENT_YEAR = String(new Date().getFullYear());
const PIP_OUTCOMES = ["PASSED", "EXTENDED", "TRANSFERRED", "TERMINATED"];

const EMPTY_INTERVIEW = {
  employee_id: "",
  period: CURRENT_YEAR,
  performance_level: "C",
  strengths: "",
  weaknesses: "",
  development_suggestions: "",
};

const EMPTY_PIP = {
  employee_id: "",
  interview_id: "",
  period: CURRENT_YEAR,
  performance_level: "C",
  duration_days: "30",
  improvement_goals: "",
  success_criteria: "",
};

export default function InterviewPIP() {
  const [interviews, setInterviews] = useState([]);
  const [pips, setPips] = useState([]);
  const [loading, setLoading] = useState(true);
  const [interviewForm, setInterviewForm] = useState(EMPTY_INTERVIEW);
  const [pipForm, setPipForm] = useState(EMPTY_PIP);
  const [closeOutcome, setCloseOutcome] = useState("PASSED");

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [interviewRes, pipRes] = await Promise.all([
        performanceLoopApi.listInterviews({ page: 1, page_size: 50 }),
        performanceLoopApi.listPips({ page: 1, page_size: 50 }),
      ]);
      setInterviews(listItems(interviewRes.data));
      setPips(listItems(pipRes.data));
    } catch (error) {
      console.error("加载面谈/PIP 失败:", error);
      toast.error(errText(error));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleCreateInterview = async () => {
    const employeeId = toInt(interviewForm.employee_id);
    if (!employeeId || !interviewForm.period) {
      toast.error("请填写员工 ID 与周期");
      return;
    }
    try {
      await performanceLoopApi.createInterview({
        employee_id: employeeId,
        period: interviewForm.period,
        performance_level: emptyToUndef(interviewForm.performance_level),
        strengths: emptyToUndef(interviewForm.strengths),
        weaknesses: emptyToUndef(interviewForm.weaknesses),
        development_suggestions: emptyToUndef(interviewForm.development_suggestions),
      });
      toast.success("面谈记录已创建");
      setInterviewForm(EMPTY_INTERVIEW);
      await loadAll();
    } catch (error) {
      console.error("创建面谈失败:", error);
      toast.error(errText(error));
    }
  };

  const handleSubmitInterview = async (interviewId) => {
    try {
      await performanceLoopApi.submitInterview(interviewId);
      toast.success("面谈已提交");
      await loadAll();
    } catch (error) {
      console.error("提交面谈失败:", error);
      toast.error(errText(error));
    }
  };

  const handleCreatePip = async () => {
    const employeeId = toInt(pipForm.employee_id);
    if (!employeeId || !pipForm.improvement_goals || !pipForm.success_criteria) {
      toast.error("请填写员工、改进目标与成功标准");
      return;
    }
    try {
      await performanceLoopApi.createPip({
        employee_id: employeeId,
        interview_id: toInt(pipForm.interview_id),
        period: emptyToUndef(pipForm.period),
        performance_level: pipForm.performance_level,
        duration_days: Number(pipForm.duration_days) || 30,
        improvement_goals: pipForm.improvement_goals,
        success_criteria: pipForm.success_criteria,
      });
      toast.success("PIP 已创建");
      setPipForm(EMPTY_PIP);
      await loadAll();
    } catch (error) {
      console.error("创建 PIP 失败:", error);
      toast.error(errText(error));
    }
  };

  const handleClosePip = async (pipId) => {
    try {
      await performanceLoopApi.closePip(pipId, { outcome: closeOutcome });
      toast.success("PIP 已结案");
      await loadAll();
    } catch (error) {
      console.error("关闭 PIP 失败:", error);
      toast.error(errText(error));
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader title="绩效面谈与 PIP" description="记录绩效面谈，创建并关闭改进计划" />
      <InterviewCreateForm
        form={interviewForm}
        onChange={(key, value) => setInterviewForm((prev) => ({ ...prev, [key]: value }))}
        onSubmit={handleCreateInterview}
      />
      <Card hover={false}>
        <CardHeader>
          <CardTitle>面谈列表</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2">
          {loading ? (
            <p className="text-sm text-slate-400">加载中…</p>
          ) : interviews.length === 0 ? (
            <p className="text-sm text-slate-400">暂无面谈记录</p>
          ) : (
            interviews.map((item) => (
              <div
                key={item.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-white/10 px-3 py-2 text-sm"
              >
                <div>
                  员工 #{item.employee_id} · {item.period} · {item.performance_level || "-"}
                  <Badge className="ml-2">{item.status}</Badge>
                </div>
                {item.status === "DRAFT" ? (
                  <Button size="sm" variant="outline" onClick={() => handleSubmitInterview(item.id)}>
                    提交
                  </Button>
                ) : null}
              </div>
            ))
          )}
        </CardContent>
      </Card>
      <PipCreateForm
        form={pipForm}
        onChange={(key, value) => setPipForm((prev) => ({ ...prev, [key]: value }))}
        onSubmit={handleCreatePip}
      />
      <Card hover={false}>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle>PIP 列表</CardTitle>
          <Select value={closeOutcome} onValueChange={setCloseOutcome}>
            <SelectTrigger className="w-40">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {PIP_OUTCOMES.map((item) => (
                <SelectItem key={item} value={item}>
                  {item}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </CardHeader>
        <CardContent className="space-y-2">
          {pips.length === 0 ? (
            <p className="text-sm text-slate-400">暂无 PIP</p>
          ) : (
            pips.map((pip) => (
              <div
                key={pip.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-white/10 px-3 py-2 text-sm"
              >
                <div>
                  员工 #{pip.employee_id} · {pip.duration_days} 天 · {pip.start_date} ~ {pip.end_date}
                  <Badge className="ml-2">{pip.status}</Badge>
                </div>
                {pip.status === "ACTIVE" ? (
                  <Button size="sm" variant="outline" onClick={() => handleClosePip(pip.id)}>
                    结案
                  </Button>
                ) : (
                  <span className="text-slate-400">{pip.outcome || pip.status}</span>
                )}
              </div>
            ))
          )}
        </CardContent>
      </Card>
    </div>
  );
}
