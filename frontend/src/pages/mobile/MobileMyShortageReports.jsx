/**
 * Mobile My Shortage Reports - 我的缺料上报 + 催料进度
 */
import { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import {
  ArrowLeft,
  RefreshCw,
  Package,
  Filter,
  Clock,
  AlertCircle,
} from "lucide-react";
import { Button } from "../../components/ui/button";
import { Badge } from "../../components/ui/badge";
import { Card, CardContent } from "../../components/ui/card";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "../../components/ui/select";
import { cn, formatDate } from "../../lib/utils";
import { shortageApi, mobileWorkshopApi } from "../../services/api";
import { unwrapApiData } from "./mobileScanHelpers";

const statusConfigs = {
  REPORTED: { label: "已上报", color: "bg-blue-500" },
  CONFIRMED: { label: "已确认", color: "bg-amber-500" },
  HANDLING: { label: "处理中", color: "bg-purple-500" },
  RESOLVED: { label: "已解决", color: "bg-emerald-500" },
  CANCELLED: { label: "已取消", color: "bg-gray-500" },
  PENDING: { label: "待处理", color: "bg-slate-500" },
  NOTIFIED: { label: "已通知采购", color: "bg-blue-500" },
  IN_PROGRESS: { label: "催料跟进中", color: "bg-amber-500" },
  CLOSED: { label: "已关闭", color: "bg-gray-500" },
};

const urgentLevelConfigs = {
  LOW: { label: "低", color: "bg-slate-500" },
  NORMAL: { label: "普通", color: "bg-slate-500" },
  MEDIUM: { label: "中", color: "bg-blue-500" },
  HIGH: { label: "高", color: "bg-amber-500" },
  URGENT: { label: "紧急", color: "bg-red-500" },
  CRITICAL: { label: "特急", color: "bg-red-600" },
};

export default function MobileMyShortageReports() {
  const navigate = useNavigate();
  const [loading, setLoading] = useState(true);
  const [reports, setReports] = useState([]);
  const [expedites, setExpedites] = useState([]);
  const [filterStatus, setFilterStatus] = useState("all");
  const [tab, setTab] = useState("expedite");

  useEffect(() => {
    fetchAll();
  }, [filterStatus]);

  const fetchAll = async () => {
    try {
      setLoading(true);
      const params = { page: 1, page_size: 100 };
      if (filterStatus && filterStatus !== "all") {
        params.status = filterStatus;
      }
      const [reportRes, expediteRes] = await Promise.all([
        shortageApi.reports.list(params),
        mobileWorkshopApi.listMyExpedites(
          filterStatus !== "all" ? { status: filterStatus } : {},
        ),
      ]);
      const reportData = unwrapApiData(reportRes);
      const allReports = reportData?.items || reportData || [];
      setReports(Array.isArray(allReports) ? allReports : []);
      const expediteData = unwrapApiData(expediteRes);
      setExpedites(Array.isArray(expediteData) ? expediteData : []);
    } catch (error) {
      console.error("Failed to fetch reports:", error);
    } finally {
      setLoading(false);
    }
  };

  const stats = {
    reported: (reports || []).filter((r) => r.status === "REPORTED").length,
    handling: (expedites || []).filter(
      (r) => r.status === "NOTIFIED" || r.status === "IN_PROGRESS" || r.status === "PENDING",
    ).length,
  };

  return (
    <div className="min-h-screen bg-slate-50 pb-20">
      <div className="sticky top-0 z-10 bg-white border-b border-slate-200 shadow-sm">
        <div className="flex items-center justify-between px-4 py-3">
          <div className="flex items-center gap-3">
            <Button
              variant="ghost"
              size="sm"
              onClick={() => navigate(-1)}
              className="p-2"
            >
              <ArrowLeft className="w-5 h-5" />
            </Button>
            <h1 className="text-lg font-semibold">我的上报记录</h1>
          </div>
          <div className="flex items-center gap-2">
            <Button
              variant="ghost"
              size="sm"
              onClick={fetchAll}
              className="p-2"
            >
              <RefreshCw className={cn("w-5 h-5", loading && "animate-spin")} />
            </Button>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => navigate("/mobile/shortage-report")}
              className="p-2"
            >
              <Package className="w-5 h-5 text-red-500" />
            </Button>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3 p-4">
        <div className="bg-white rounded-lg p-4 shadow-sm">
          <div className="flex items-center justify-between mb-2">
            <span className="text-sm text-slate-500">已上报</span>
            <Clock className="w-4 h-4 text-blue-500" />
          </div>
          <div className="text-2xl font-bold text-blue-600">
            {stats.reported}
          </div>
        </div>
        <div className="bg-white rounded-lg p-4 shadow-sm">
          <div className="flex items-center justify-between mb-2">
            <span className="text-sm text-slate-500">催料中</span>
            <AlertCircle className="w-4 h-4 text-amber-500" />
          </div>
          <div className="text-2xl font-bold text-amber-600">
            {stats.handling}
          </div>
        </div>
      </div>

      <div className="px-4 mb-3 flex gap-2">
        <Button
          size="sm"
          variant={tab === "expedite" ? "default" : "outline"}
          className="flex-1"
          onClick={() => setTab("expedite")}
        >
          催料进度
        </Button>
        <Button
          size="sm"
          variant={tab === "reports" ? "default" : "outline"}
          className="flex-1"
          onClick={() => setTab("reports")}
        >
          缺料上报
        </Button>
      </div>

      <div className="px-4 mb-3">
        <Select value={filterStatus} onValueChange={setFilterStatus}>
          <SelectTrigger className="w-full">
            <Filter className="w-4 h-4 mr-2" />
            <SelectValue placeholder="全部状态" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">全部状态</SelectItem>
            <SelectItem value="REPORTED">已上报</SelectItem>
            <SelectItem value="PENDING">催料待处理</SelectItem>
            <SelectItem value="NOTIFIED">已通知采购</SelectItem>
            <SelectItem value="IN_PROGRESS">催料跟进中</SelectItem>
            <SelectItem value="RESOLVED">已解决</SelectItem>
          </SelectContent>
        </Select>
      </div>

      <div className="px-4 space-y-3">
        {loading ? (
          <div className="text-center py-12 text-slate-400">加载中...</div>
        ) : tab === "expedite" ? (
          expedites.length === 0 ? (
            <div className="text-center py-12 text-slate-400">暂无催料记录</div>
          ) : (
            (expedites || []).map((item) => (
              <Card key={item.id} className="active:scale-[0.98] transition-transform">
                <CardContent className="pt-6">
                  <div className="space-y-3">
                    <div className="flex items-center gap-2 mb-2">
                      <Badge
                        className={
                          statusConfigs[item.status]?.color || "bg-slate-500"
                        }
                      >
                        {statusConfigs[item.status]?.label || item.status}
                      </Badge>
                      <span className="font-mono text-xs text-slate-500">
                        {item.request_no}
                      </span>
                    </div>
                    <h3 className="font-medium text-base">
                      {item.material_name}
                    </h3>
                    <div className="text-sm text-slate-500">
                      {item.material_code}
                    </div>
                    <div className="grid grid-cols-2 gap-3 text-sm">
                      <div>
                        <div className="text-slate-500 mb-1">急需数量</div>
                        <div className="font-medium text-red-600">
                          {item.shortage_qty || 0}
                        </div>
                      </div>
                      <div>
                        <div className="text-slate-500 mb-1">通知状态</div>
                        <div className="font-medium">{item.notify_status}</div>
                      </div>
                    </div>
                    {item.purchase_order_no && (
                      <div className="text-xs text-slate-500">
                        采购单: {item.purchase_order_no}
                        {item.purchaser_name
                          ? ` / 采购员: ${item.purchaser_name}`
                          : ""}
                      </div>
                    )}
                    {item.expected_arrival_date && (
                      <div className="text-xs text-slate-400">
                        期望到货: {item.expected_arrival_date}
                      </div>
                    )}
                    <div className="text-xs text-slate-400">
                      上报单: {item.shortage_report_no || item.shortage_report_id}
                    </div>
                  </div>
                </CardContent>
              </Card>
            ))
          )
        ) : reports.length === 0 ? (
          <div className="text-center py-12 text-slate-400">暂无上报记录</div>
        ) : (
          (reports || []).map((report) => (
            <Card
              key={report.id}
              className="active:scale-[0.98] transition-transform"
              onClick={() => navigate(`/shortage/reports/${report.id}`)}
            >
              <CardContent className="pt-6">
                <div className="space-y-3">
                  <div className="flex items-center gap-2 mb-2">
                    <Badge
                      className={
                        statusConfigs[report.status]?.color || "bg-slate-500"
                      }
                    >
                      {statusConfigs[report.status]?.label || report.status}
                    </Badge>
                    <Badge
                      className={
                        urgentLevelConfigs[report.urgent_level]?.color ||
                        "bg-slate-500"
                      }
                    >
                      {urgentLevelConfigs[report.urgent_level]?.label ||
                        report.urgent_level}
                    </Badge>
                    <span className="font-mono text-xs text-slate-500">
                      {report.report_no}
                    </span>
                  </div>
                  <h3 className="font-medium text-base">
                    {report.material_name}
                  </h3>
                  <div className="text-sm text-slate-500">
                    {report.material_code}
                  </div>
                  <div className="grid grid-cols-2 gap-3 text-sm">
                    <div>
                      <div className="text-slate-500 mb-1">缺料数量</div>
                      <div className="font-medium text-red-600">
                        {report.shortage_qty || 0}
                      </div>
                    </div>
                    <div>
                      <div className="text-slate-500 mb-1">需求数量</div>
                      <div className="font-medium">
                        {report.required_qty || 0}
                      </div>
                    </div>
                  </div>
                  <div className="text-xs text-slate-400">
                    上报时间:{" "}
                    {report.report_time ? formatDate(report.report_time) : "-"}
                  </div>
                </div>
              </CardContent>
            </Card>
          ))
        )}
      </div>
    </div>
  );
}
