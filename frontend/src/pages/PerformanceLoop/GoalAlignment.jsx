import { useCallback, useEffect, useState } from "react";
import { PageHeader } from "../../components/layout";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  toast,
} from "../../components/ui";
import { performanceLoopApi } from "../../services/api/performanceLoop";
import { AlignmentLinkForm, ConfidenceForm } from "./GoalAlignmentForms";
import { emptyToUndef, errText, listItems, toInt } from "./helpers";

const EMPTY_LINK = {
  source_type: "KPI",
  source_id: "",
  target_type: "OKR",
  target_id: "",
  alignment_type: "LATERAL",
  note: "",
};

const EMPTY_CONFIDENCE = {
  goal_type: "KPI",
  goal_id: "",
  confidence_score: "7",
  confidence_status: "GREEN",
  comment: "",
};

export default function GoalAlignment() {
  const [links, setLinks] = useState([]);
  const [loading, setLoading] = useState(true);
  const [linkForm, setLinkForm] = useState(EMPTY_LINK);
  const [confidenceForm, setConfidenceForm] = useState(EMPTY_CONFIDENCE);
  const [currentConfidence, setCurrentConfidence] = useState(null);

  const loadLinks = useCallback(async () => {
    setLoading(true);
    try {
      const res = await performanceLoopApi.listAlignmentLinks({
        page: 1,
        page_size: 50,
      });
      setLinks(listItems(res.data));
    } catch (error) {
      console.error("加载目标对齐失败:", error);
      toast.error(errText(error));
      setLinks([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadLinks();
  }, [loadLinks]);

  const handleCreateLink = async () => {
    const sourceId = toInt(linkForm.source_id);
    const targetId = toInt(linkForm.target_id);
    if (!sourceId || !targetId) {
      toast.error("请填写有效的来源与目标 ID");
      return;
    }
    try {
      await performanceLoopApi.createAlignmentLink({
        ...linkForm,
        source_id: sourceId,
        target_id: targetId,
        note: emptyToUndef(linkForm.note),
      });
      toast.success("对齐关系已创建");
      setLinkForm(EMPTY_LINK);
      await loadLinks();
    } catch (error) {
      console.error("创建对齐关系失败:", error);
      toast.error(errText(error));
    }
  };

  const handleDeactivate = async (linkId) => {
    try {
      await performanceLoopApi.deactivateAlignmentLink(linkId);
      toast.success("对齐关系已停用");
      await loadLinks();
    } catch (error) {
      console.error("停用对齐关系失败:", error);
      toast.error(errText(error));
    }
  };

  const handleLoadConfidence = async () => {
    const goalId = toInt(confidenceForm.goal_id);
    if (!goalId) {
      toast.error("请填写目标 ID");
      return;
    }
    try {
      const res = await performanceLoopApi.getCurrentConfidence({
        goal_type: confidenceForm.goal_type,
        goal_id: goalId,
      });
      setCurrentConfidence(res.data || null);
    } catch (error) {
      console.error("查询信心指数失败:", error);
      toast.error(errText(error));
    }
  };

  const handleRecordConfidence = async () => {
    const goalId = toInt(confidenceForm.goal_id);
    if (!goalId) {
      toast.error("请填写目标 ID");
      return;
    }
    try {
      const res = await performanceLoopApi.recordConfidence({
        goal_type: confidenceForm.goal_type,
        goal_id: goalId,
        confidence_score: Number(confidenceForm.confidence_score),
        confidence_status: confidenceForm.confidence_status,
        comment: emptyToUndef(confidenceForm.comment),
      });
      setCurrentConfidence(res.data);
      toast.success("信心指数已更新");
    } catch (error) {
      console.error("更新信心指数失败:", error);
      toast.error(errText(error));
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader title="目标对齐" description="维护目标承接关系，并更新信心指数" />
      <AlignmentLinkForm
        form={linkForm}
        onChange={(key, value) => setLinkForm((prev) => ({ ...prev, [key]: value }))}
        onSubmit={handleCreateLink}
      />
      <Card hover={false}>
        <CardHeader>
          <CardTitle>对齐关系列表</CardTitle>
        </CardHeader>
        <CardContent>
          {loading ? (
            <p className="text-sm text-slate-400">加载中…</p>
          ) : links.length === 0 ? (
            <p className="text-sm text-slate-400">暂无对齐关系</p>
          ) : (
            <div className="space-y-2">
              {links.map((link) => (
                <div
                  key={link.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-white/10 px-3 py-2 text-sm"
                >
                  <div>
                    {link.source_type}#{link.source_id} → {link.target_type}#{link.target_id}
                    <Badge className="ml-2">{link.alignment_type}</Badge>
                    {link.note ? <span className="ml-2 text-slate-400">{link.note}</span> : null}
                  </div>
                  {link.is_active ? (
                    <Button variant="outline" size="sm" onClick={() => handleDeactivate(link.id)}>
                      停用
                    </Button>
                  ) : (
                    <span className="text-slate-500">已停用</span>
                  )}
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
      <ConfidenceForm
        form={confidenceForm}
        current={currentConfidence}
        onChange={(key, value) => setConfidenceForm((prev) => ({ ...prev, [key]: value }))}
        onLoad={handleLoadConfidence}
        onSubmit={handleRecordConfidence}
      />
    </div>
  );
}
