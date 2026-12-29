/**
 * ECN Linked Impact Panel
 * 成本变化 / 交期影响 / 呆滞料风险 三联卡片 + 处置清单 + 测算/导出
 */

import { useEffect, useState } from "react";
import { toast } from "sonner";
import {
  AlertTriangle,
  CalendarClock,
  CircleDollarSign,
  Download,
  FileSignature,
  Loader2,
  RefreshCw,
} from "lucide-react";

import { Badge } from "../ui/badge";
import { Button } from "../ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "../ui/card";
import { Input } from "../ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "../ui/select";
import { ecnApi } from "../../services/api";

const CHANGE_ORIGINS = [
  { value: "CUSTOMER_REQUIREMENT", label: "客户需求变更" },
  { value: "DESIGN_OPTIMIZATION", label: "设计优化" },
  { value: "MATERIAL_SUBSTITUTION", label: "物料替代" },
  { value: "FIELD_REWORK", label: "现场调试返工" },
];

const RESPONSIBILITIES = [
  { value: "CUSTOMER_REQUEST", label: "客户需求变更" },
  { value: "DESIGN_ERROR", label: "内部设计失误" },
  { value: "SUPPLIER_CHANGE", label: "供应链替代" },
  { value: "SITE_CONDITION", label: "现场条件变化" },
];

const VO_STATUS_LABELS = {
  DRAFT: "草稿",
  INTERNAL_REVIEW: "内部审核",
  PENDING_CUSTOMER: "待客户确认",
  CUSTOMER_SIGNED: "客户已签字",
  CUSTOMER_REJECTED_ABSORBED: "客户拒付内部消化",
};

function money(value) {
  const n = Number(value || 0);
  return `¥${n.toLocaleString(undefined, { maximumFractionDigits: 2 })}`;
}

function downloadAssessmentCsv(report) {
  const assessment = report?.assessment || {};
  const cost = assessment.cost || {};
  const schedule = assessment.schedule || {};
  const obsolete = assessment.obsolete || {};
  const rows = [
    ["字段", "值"],
    ["报告标题", report.report_title || ""],
    ["ECN编号", report.ecn_no || ""],
    ["ECN标题", report.ecn_title || ""],
    ["生成时间", report.generated_at || ""],
    ["变更来源", assessment.change_origin_label || assessment.change_origin || ""],
    ["责任归属", assessment.responsibility_party || ""],
    ["可向客户追款", assessment.claimable_to_customer ? "是" : "否"],
    ["需要升级审批", assessment.requires_escalation ? "是" : "否"],
    ["净成本变化", cost.net_cost_change ?? ""],
    ["新增物料成本", cost.added_material_cost ?? ""],
    ["扣减物料成本", cost.deducted_material_cost ?? ""],
    ["返工成本", cost.rework_cost ?? ""],
    ["呆滞料金额", cost.obsolete_cost ?? ""],
    ["毛利率影响(百分点)", cost.margin_impact_pct ?? ""],
    ["交期影响(天)", schedule.schedule_impact_days ?? ""],
    ["关键路径影响", schedule.critical_path_affected ? "是" : "否"],
    ["呆滞料条目数", obsolete.item_count ?? ""],
    ["评估摘要", assessment.impact_summary || ""],
  ];

  (obsolete.items || []).forEach((item, idx) => {
    rows.push([
      `呆滞料#${idx + 1}`,
      `${item.material_code || ""} ${item.material_name || ""} | qty=${item.obsolete_quantity} | ${money(item.obsolete_cost)} | ${item.disposition_suggestion_label || item.disposition_suggestion || ""}`,
    ]);
  });

  const csv = "\uFEFF" + rows.map((r) => r.map((c) => `"${String(c).replace(/"/g, '""')}"`).join(",")).join("\n");
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `ECN_Impact_${report.ecn_no || "assessment"}.csv`;
  a.click();
  URL.revokeObjectURL(url);
}

export function ECNLinkedImpactPanel({ ecn, onAssessed }) {
  const [assessment, setAssessment] = useState(null);
  const [visas, setVisas] = useState([]);
  const [vos, setVos] = useState([]);
  const [loading, setLoading] = useState(false);
  const [assessing, setAssessing] = useState(false);
  const [changeOrigin, setChangeOrigin] = useState("CUSTOMER_REQUIREMENT");
  const [responsibility, setResponsibility] = useState("CUSTOMER_REQUEST");
  const [reworkHours, setReworkHours] = useState("");
  const [scheduleDays, setScheduleDays] = useState("");
  const [visaAmount, setVisaAmount] = useState("");
  const [visaContact, setVisaContact] = useState("");

  const loadData = async () => {
    if (!ecn?.id) return;
    setLoading(true);
    try {
      const voLoader =
        typeof ecnApi.listVariationOrders === "function"
          ? ecnApi.listVariationOrders(ecn.id).catch(() => ({ data: { items: [] } }))
          : Promise.resolve({ data: { items: [] } });
      const [impactRes, visaRes, voRes] = await Promise.all([
        ecnApi.getLinkedImpact(ecn.id),
        ecnApi.listCustomerVisas(ecn.id),
        voLoader,
      ]);
      setAssessment(impactRes.data?.data || impactRes.data || null);
      const visaPayload = visaRes.data?.data || visaRes.data || {};
      setVisas(visaPayload.items || []);
      const voPayload = voRes.data?.data || voRes.data || {};
      setVos(voPayload.items || []);
    } catch (error) {
      console.error("Failed to load linked impact:", error);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!ecn?.id) return;
    let cancelled = false;
    (async () => {
      setLoading(true);
      try {
        const voLoader =
          typeof ecnApi.listVariationOrders === "function"
            ? ecnApi.listVariationOrders(ecn.id).catch(() => ({ data: { items: [] } }))
            : Promise.resolve({ data: { items: [] } });
        const [impactRes, visaRes, voRes] = await Promise.all([
          ecnApi.getLinkedImpact(ecn.id),
          ecnApi.listCustomerVisas(ecn.id),
          voLoader,
        ]);
        if (cancelled) return;
        setAssessment(impactRes.data?.data || impactRes.data || null);
        const visaPayload = visaRes.data?.data || visaRes.data || {};
        setVisas(visaPayload.items || []);
        const voPayload = voRes.data?.data || voRes.data || {};
        setVos(voPayload.items || []);
      } catch (error) {
        if (!cancelled) console.error("Failed to load linked impact:", error);
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [ecn?.id]);

  const handleAssess = async () => {
    if (!ecn?.id) return;
    setAssessing(true);
    try {
      const payload = {
        change_origin: changeOrigin,
        responsibility_party: responsibility,
        claimable_to_customer: responsibility === "CUSTOMER_REQUEST",
        persist: true,
      };
      if (reworkHours !== "") payload.rework_hours = Number(reworkHours);
      if (scheduleDays !== "") payload.schedule_impact_days = Number(scheduleDays);

      const res = await ecnApi.assessLinkedImpact(ecn.id, payload);
      const data = res.data?.data || res.data;
      setAssessment(data);
      toast.success(data?.requires_escalation ? "测算完成：已标记升级审批" : "联动影响测算完成");
      onAssessed?.(data);
      await loadData();
    } catch (error) {
      console.error(error);
      toast.error("联动影响测算失败: " + (error.message || "请稍后重试"));
    } finally {
      setAssessing(false);
    }
  };

  const handleExport = async () => {
    try {
      const res = await ecnApi.exportLinkedImpact(ecn.id);
      const report = res.data?.data || res.data;
      downloadAssessmentCsv(report);
      toast.success("变更影响评估单已导出");
    } catch (error) {
      toast.error("导出失败: " + (error.message || "请稍后重试"));
    }
  };

  const handleSyncMilestones = async () => {
    try {
      const res = await ecnApi.syncLinkedImpactMilestones(ecn.id, { apply: true });
      const data = res.data?.data || res.data;
      toast.success(`已同步 ${data?.updated_count || 0} 个里程碑`);
      await loadData();
    } catch (error) {
      toast.error(error.response?.data?.detail || error.message || "同步里程碑失败");
    }
  };

  const handleCreateVisa = async () => {
    try {
      await ecnApi.createCustomerVisa(ecn.id, {
        visa_amount: Number(visaAmount || 0),
        customer_contact: visaContact || undefined,
        status: "SUBMITTED",
      });
      toast.success("客户签证记录已创建");
      setVisaAmount("");
      setVisaContact("");
      await loadData();
    } catch (error) {
      toast.error("创建签证失败: " + (error.message || "请稍后重试"));
    }
  };

  const handleCreateVo = async () => {
    try {
      await ecnApi.createVariationOrder(ecn.id, {
        responsibility,
        customer_contact: visaContact || undefined,
      });
      toast.success("客户追加费用单(VO)已生成");
      await loadData();
    } catch (error) {
      toast.error(error.response?.data?.detail || error.message || "生成VO失败");
    }
  };

  const handleVoTransition = async (voId, status) => {
    try {
      await ecnApi.transitionVariationOrder(voId, { status });
      toast.success(`VO 已流转至 ${VO_STATUS_LABELS[status] || status}`);
      await loadData();
    } catch (error) {
      toast.error(error.response?.data?.detail || error.message || "VO流转失败");
    }
  };

  const cost = assessment?.cost || {};
  const schedule = assessment?.schedule || {};
  const obsolete = assessment?.obsolete || {};
  const canCreateVo =
    (assessment?.claimable_to_customer || responsibility === "CUSTOMER_REQUEST") &&
    Number(cost.net_cost_change || 0) > 0;

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader className="flex flex-row items-center justify-between space-y-0">
          <CardTitle className="text-base">成本 / 交期 / 呆滞料联动影响</CardTitle>
          <div className="flex gap-2">
            <Button variant="outline" size="sm" onClick={loadData} disabled={loading}>
              <RefreshCw className={`w-4 h-4 mr-1 ${loading ? "animate-spin" : ""}`} />
              刷新
            </Button>
            <Button variant="outline" size="sm" onClick={handleExport}>
              <Download className="w-4 h-4 mr-1" />
              导出评估单
            </Button>
            <Button size="sm" onClick={handleAssess} disabled={assessing}>
              {assessing ? <Loader2 className="w-4 h-4 mr-1 animate-spin" /> : null}
              一键影响测算
            </Button>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
            <div>
              <label className="text-xs text-slate-500 mb-1 block">变更来源</label>
              <Select value={changeOrigin} onValueChange={setChangeOrigin}>
                <SelectTrigger>
                  <SelectValue placeholder="选择变更来源" />
                </SelectTrigger>
                <SelectContent>
                  {CHANGE_ORIGINS.map((item) => (
                    <SelectItem key={item.value} value={item.value}>
                      {item.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div>
              <label className="text-xs text-slate-500 mb-1 block">责任归属</label>
              <Select value={responsibility} onValueChange={setResponsibility}>
                <SelectTrigger>
                  <SelectValue placeholder="选择责任归属" />
                </SelectTrigger>
                <SelectContent>
                  {RESPONSIBILITIES.map((item) => (
                    <SelectItem key={item.value} value={item.value}>
                      {item.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div>
              <label className="text-xs text-slate-500 mb-1 block">返工工时(可选)</label>
              <Input
                type="number"
                value={reworkHours}
                onChange={(e) => setReworkHours(e.target.value)}
                placeholder="例如 16"
              />
            </div>
            <div>
              <label className="text-xs text-slate-500 mb-1 block">交期影响天数(可选)</label>
              <Input
                type="number"
                value={scheduleDays}
                onChange={(e) => setScheduleDays(e.target.value)}
                placeholder="例如 7"
              />
            </div>
          </div>

          {assessment?.requires_escalation && (
            <div className="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">
              <div className="font-medium mb-1">已触发升级审批</div>
              <ul className="list-disc pl-5 space-y-1">
                {(assessment.escalation_reasons || []).map((reason, idx) => (
                  <li key={idx}>{reason}</li>
                ))}
              </ul>
            </div>
          )}

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <Card className="border-rose-200 bg-rose-50/40">
              <CardHeader className="pb-2">
                <CardTitle className="text-sm flex items-center gap-2">
                  <CircleDollarSign className="w-4 h-4 text-rose-600" />
                  成本变化
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-1 text-sm">
                <div className="text-2xl font-semibold text-rose-700">
                  {money(cost.net_cost_change)}
                </div>
                <div>新增: {money(cost.added_material_cost)}</div>
                <div>扣减: {money(cost.deducted_material_cost)}</div>
                <div>返工: {money(cost.rework_cost)}</div>
                <div>呆滞: {money(cost.obsolete_cost)}</div>
                <div>毛利率影响: {Number(cost.margin_impact_pct || 0).toFixed(4)} ppt</div>
              </CardContent>
            </Card>

            <Card className="border-orange-200 bg-orange-50/40">
              <CardHeader className="pb-2">
                <CardTitle className="text-sm flex items-center gap-2">
                  <CalendarClock className="w-4 h-4 text-orange-600" />
                  交期影响
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-2 text-sm">
                <div className="text-2xl font-semibold text-orange-700">
                  {schedule.schedule_impact_days || 0} 天
                </div>
                <div>
                  关键路径:{" "}
                  {schedule.critical_path_affected ? (
                    <Badge className="bg-orange-500">
                      受影响 {schedule.critical_path_days || schedule.schedule_impact_days || 0} 天
                    </Badge>
                  ) : (
                    <Badge variant="outline">否</Badge>
                  )}
                </div>
                <div>预计新交付日: {schedule.estimated_new_delivery_date || "-"}</div>
                <div>
                  合同延期预警:{" "}
                  {schedule.contract_delay_warning ? (
                    <Badge className="bg-red-500">是</Badge>
                  ) : (
                    <Badge variant="outline">否</Badge>
                  )}
                </div>
                <div>受影响里程碑: {(schedule.affected_milestones || []).length} 个</div>
                <Button
                  variant="outline"
                  size="sm"
                  className="mt-2"
                  onClick={handleSyncMilestones}
                  disabled={!assessment}
                >
                  同步里程碑计划
                </Button>
              </CardContent>
            </Card>

            <Card className="border-red-200 bg-red-50/40">
              <CardHeader className="pb-2">
                <CardTitle className="text-sm flex items-center gap-2">
                  <AlertTriangle className="w-4 h-4 text-red-600" />
                  呆滞料风险
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-1 text-sm">
                <div className="text-2xl font-semibold text-red-700">
                  {obsolete.item_count || 0} 项
                </div>
                <div>潜在金额: {money(obsolete.total_cost)}</div>
                <div>
                  可追款:{" "}
                  {assessment?.claimable_to_customer ? (
                    <Badge className="bg-blue-500">是</Badge>
                  ) : (
                    <Badge variant="outline">否</Badge>
                  )}
                </div>
                <div className="text-xs text-slate-500 pt-1">
                  {assessment?.change_origin_label || assessment?.change_origin || "未评估"}
                </div>
              </CardContent>
            </Card>
          </div>

          {assessment?.impact_summary && (
            <p className="text-sm text-slate-600">{assessment.impact_summary}</p>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">呆滞料处置清单</CardTitle>
        </CardHeader>
        <CardContent>
          {(obsolete.items || []).length === 0 ? (
            <div className="text-sm text-slate-400 py-4 text-center">暂无呆滞料风险项</div>
          ) : (
            <div className="space-y-2">
              {(obsolete.items || []).map((item, idx) => (
                <div
                  key={`${item.material_id || idx}-${idx}`}
                  className="flex flex-col md:flex-row md:items-center md:justify-between gap-2 rounded border p-3 text-sm"
                >
                  <div>
                    <div className="font-medium">
                      {item.material_code} · {item.material_name}
                    </div>
                    <div className="text-slate-500">
                      已入库 {item.received_qty} / 在途 {item.in_transit_qty} / 呆滞{" "}
                      {item.obsolete_quantity}
                    </div>
                  </div>
                  <div className="text-right space-y-1">
                    <div className="font-medium text-red-600">{money(item.obsolete_cost)}</div>
                    <Badge variant="outline">
                      {item.disposition_suggestion_label || item.disposition_suggestion}
                    </Badge>
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex flex-row items-center justify-between space-y-0">
          <CardTitle className="text-base flex items-center gap-2">
            <FileSignature className="w-4 h-4" />
            客户追加费用单（VO）
          </CardTitle>
          <Button size="sm" onClick={handleCreateVo} disabled={!canCreateVo}>
            一键发起 VO
          </Button>
        </CardHeader>
        <CardContent className="space-y-3">
          {!canCreateVo && (
            <div className="text-xs text-slate-500">
              仅当责任为客户原因且成本增额 &gt; 0 时可生成 VO
            </div>
          )}
          {(vos || []).length === 0 ? (
            <div className="text-sm text-slate-400">暂无 VO 记录</div>
          ) : (
            <div className="space-y-2">
              {vos.map((vo) => (
                <div key={vo.id} className="rounded border p-3 text-sm space-y-2">
                  <div className="flex justify-between gap-2">
                    <div>
                      <div className="font-medium">{vo.vo_no}</div>
                      <div className="text-slate-500">
                        建议追加 {money(vo.suggested_vo_amount)} · 顺延{" "}
                        {vo.schedule_delay_days || 0} 天
                      </div>
                    </div>
                    <Badge variant="outline">
                      {VO_STATUS_LABELS[vo.status] || vo.status}
                    </Badge>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {vo.status === "DRAFT" && (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => handleVoTransition(vo.id, "INTERNAL_REVIEW")}
                      >
                        提交内部审核
                      </Button>
                    )}
                    {vo.status === "INTERNAL_REVIEW" && (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => handleVoTransition(vo.id, "PENDING_CUSTOMER")}
                      >
                        送客户确认
                      </Button>
                    )}
                    {vo.status === "PENDING_CUSTOMER" && (
                      <>
                        <Button
                          size="sm"
                          onClick={() => handleVoTransition(vo.id, "CUSTOMER_SIGNED")}
                        >
                          客户已签字
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() =>
                            handleVoTransition(vo.id, "CUSTOMER_REJECTED_ABSORBED")
                          }
                        >
                          客户拒付内部消化
                        </Button>
                      </>
                    )}
                    {vo.status === "CUSTOMER_SIGNED" && (
                      <div className="text-xs text-emerald-700">
                        合同金额已回写 {money(vo.contract_amount_after)}
                        {vo.margin_baseline_after != null
                          ? ` · 毛利基线 ${Number(vo.margin_baseline_after).toFixed(2)}%`
                          : ""}
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base flex items-center gap-2">
            <FileSignature className="w-4 h-4" />
            客户签证跟踪
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <Input
              type="number"
              placeholder="签证金额"
              value={visaAmount}
              onChange={(e) => setVisaAmount(e.target.value)}
            />
            <Input
              placeholder="客户对接人"
              value={visaContact}
              onChange={(e) => setVisaContact(e.target.value)}
            />
            <Button onClick={handleCreateVisa}>登记签证</Button>
          </div>
          {(visas || []).length === 0 ? (
            <div className="text-sm text-slate-400">暂无客户签证记录</div>
          ) : (
            <div className="space-y-2">
              {visas.map((visa) => (
                <div key={visa.id} className="flex justify-between rounded border p-2 text-sm">
                  <div>
                    <div className="font-medium">{visa.visa_no}</div>
                    <div className="text-slate-500">{visa.customer_contact || "-"}</div>
                  </div>
                  <div className="text-right">
                    <div>{money(visa.visa_amount)}</div>
                    <Badge variant="outline">{visa.status}</Badge>
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

export default ECNLinkedImpactPanel;
