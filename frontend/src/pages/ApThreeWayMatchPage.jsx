import { useCallback, useEffect, useState } from "react";
import { PageHeader } from "../components/layout";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
} from "../components/ui";
import { apThreeWayMatchApi } from "../services/api/apThreeWayMatch";

const money = (v) =>
  `¥${Number(v || 0).toLocaleString("zh-CN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;

const statusLabel = {
  DRAFT: "草稿",
  PENDING_MATCH: "待匹配",
  MATCHED: "已匹配",
  MISMATCH_BLOCKED: "差异阻断",
  EXCEPTION_APPROVED: "特批通过",
  POSTED: "已入账",
  PENDING: "待处理",
  APPROVED: "已批准",
  REJECTED: "已驳回",
  OPEN: "未付清",
  PARTIAL: "部分付款",
  PAID: "已付清",
  PENDING_APPROVAL: "待审批",
};

function SummaryCards({ summary }) {
  const items = [
    { label: "待匹配发票", value: summary?.pending_match_invoices ?? 0 },
    { label: "阻断异常", value: summary?.blocked_exceptions ?? 0 },
    { label: "本月应付", value: money(summary?.month_payable_total) },
    { label: "超期应付", value: money(summary?.overdue_payable_total) },
  ];
  return (
    <div className="grid gap-4 md:grid-cols-4">
      {items.map((item) => (
        <Card key={item.label} hover={false}>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm text-slate-400">{item.label}</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-semibold text-white">{item.value}</div>
          </CardContent>
        </Card>
      ))}
    </div>
  );
}

function SimpleTable({ columns, rows, empty }) {
  if (!rows?.length) {
    return <p className="text-sm text-slate-400 py-6">{empty || "暂无数据"}</p>;
  }
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-white/10 text-left text-slate-400">
            {columns.map((c) => (
              <th key={c.key} className="py-2 pr-3 font-medium">
                {c.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id || JSON.stringify(row)} className="border-b border-white/5">
              {columns.map((c) => (
                <td key={c.key} className="py-2 pr-3 text-slate-200">
                  {c.render ? c.render(row) : row[c.key]}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function ApThreeWayMatchPage() {
  const [summary, setSummary] = useState(null);
  const [matches, setMatches] = useState([]);
  const [exceptions, setExceptions] = useState([]);
  const [payables, setPayables] = useState([]);
  const [aging, setAging] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busyId, setBusyId] = useState(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [dash, matchRes, excRes, payRes, ageRes] = await Promise.all([
        apThreeWayMatchApi.getDashboard(),
        apThreeWayMatchApi.listMatches({ page: 1, page_size: 50 }),
        apThreeWayMatchApi.listExceptions({ page: 1, page_size: 50 }),
        apThreeWayMatchApi.listPayables({ page: 1, page_size: 50 }),
        apThreeWayMatchApi.getAging(),
      ]);
      setSummary(dash.data);
      setMatches(matchRes.data?.items || []);
      setExceptions(excRes.data?.items || []);
      setPayables(payRes.data?.items || []);
      setAging(ageRes.data?.buckets || []);
    } catch (e) {
      const detail = e.response?.data?.detail || e.message || "加载失败";
      setError(typeof detail === "string" ? detail : "加载失败");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const approveException = async (id, approve) => {
    setBusyId(`exc-${id}`);
    try {
      await apThreeWayMatchApi.decideException(id, {
        approve,
        approval_note: approve ? "财务特批放行" : "驳回",
      });
      await load();
    } catch (e) {
      setError(e.response?.data?.detail || "特批处理失败");
    } finally {
      setBusyId(null);
    }
  };

  const postPayable = async (matchId) => {
    setBusyId(`match-${matchId}`);
    try {
      await apThreeWayMatchApi.postPayable(matchId);
      await load();
    } catch (e) {
      setError(e.response?.data?.detail || "入账失败");
    } finally {
      setBusyId(null);
    }
  };

  const exportAudit = async (format) => {
    try {
      const res = await apThreeWayMatchApi.exportAudit(format);
      const blob = new Blob([res.data], {
        type: format === "json" ? "application/json" : "text/csv",
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `ap_four_way_audit.${format}`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setError(e.response?.data?.detail || "导出失败");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="采购三单匹配"
        description="PO · 入库 · 发票 · 付款四流核对与应付闭环（IPO 采购循环内控）"
        actions={[
          {
            label: "导出 CSV 底稿",
            onClick: () => exportAudit("csv"),
            variant: "outline",
          },
          {
            label: "导出 JSON 底稿",
            onClick: () => exportAudit("json"),
            variant: "outline",
          },
          { label: "刷新", onClick: load, variant: "default" },
        ]}
      />

      {error ? (
        <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">
          {error}
        </div>
      ) : null}

      {loading ? (
        <div className="flex h-40 items-center justify-center text-slate-400">加载中…</div>
      ) : (
        <>
          <SummaryCards summary={summary} />

          <Tabs defaultValue="matches" className="space-y-4">
            <TabsList>
              <TabsTrigger value="matches">三单匹配</TabsTrigger>
              <TabsTrigger value="exceptions">差异特批队列</TabsTrigger>
              <TabsTrigger value="payables">应付与核销</TabsTrigger>
              <TabsTrigger value="aging">应付账龄</TabsTrigger>
            </TabsList>

            <TabsContent value="matches">
              <Card hover={false}>
                <CardHeader>
                  <CardTitle>匹配校验结果</CardTitle>
                </CardHeader>
                <CardContent>
                  <SimpleTable
                    empty="暂无匹配记录"
                    rows={matches}
                    columns={[
                      { key: "match_no", label: "匹配单号" },
                      {
                        key: "status",
                        label: "状态",
                        render: (r) => (
                          <Badge variant="outline">{statusLabel[r.status] || r.status}</Badge>
                        ),
                      },
                      {
                        key: "invoice_amount",
                        label: "发票金额",
                        render: (r) => money(r.invoice_amount),
                      },
                      {
                        key: "qty_variance",
                        label: "数量差异",
                      },
                      {
                        key: "amount_variance_pct",
                        label: "金额差异%",
                      },
                      {
                        key: "actions",
                        label: "操作",
                        render: (r) =>
                          r.status === "MATCHED" ? (
                            <Button
                              size="sm"
                              disabled={busyId === `match-${r.id}`}
                              onClick={() => postPayable(r.id)}
                            >
                              生成应付
                            </Button>
                          ) : (
                            "-"
                          ),
                      },
                    ]}
                  />
                </CardContent>
              </Card>
            </TabsContent>

            <TabsContent value="exceptions">
              <Card hover={false}>
                <CardHeader>
                  <CardTitle>差异 / 预付特批</CardTitle>
                </CardHeader>
                <CardContent>
                  <SimpleTable
                    empty="暂无特批申请"
                    rows={exceptions}
                    columns={[
                      { key: "id", label: "ID" },
                      { key: "exception_type", label: "类型" },
                      { key: "reason", label: "原因" },
                      {
                        key: "status",
                        label: "状态",
                        render: (r) => statusLabel[r.status] || r.status,
                      },
                      {
                        key: "actions",
                        label: "审批",
                        render: (r) =>
                          r.status === "PENDING" ? (
                            <div className="flex gap-2">
                              <Button
                                size="sm"
                                disabled={busyId === `exc-${r.id}`}
                                onClick={() => approveException(r.id, true)}
                              >
                                通过
                              </Button>
                              <Button
                                size="sm"
                                variant="outline"
                                disabled={busyId === `exc-${r.id}`}
                                onClick={() => approveException(r.id, false)}
                              >
                                驳回
                              </Button>
                            </div>
                          ) : (
                            "-"
                          ),
                      },
                    ]}
                  />
                </CardContent>
              </Card>
            </TabsContent>

            <TabsContent value="payables">
              <Card hover={false}>
                <CardHeader>
                  <CardTitle>应付台账</CardTitle>
                </CardHeader>
                <CardContent>
                  <SimpleTable
                    empty="暂无应付台账"
                    rows={payables}
                    columns={[
                      { key: "ledger_no", label: "应付单号" },
                      {
                        key: "original_amount",
                        label: "原金额",
                        render: (r) => money(r.original_amount),
                      },
                      {
                        key: "open_amount",
                        label: "未付",
                        render: (r) => money(r.open_amount),
                      },
                      { key: "due_date", label: "到期日" },
                      {
                        key: "aging_bucket",
                        label: "账龄",
                      },
                      {
                        key: "is_exception",
                        label: "特批",
                        render: (r) => (r.is_exception ? "是" : "否"),
                      },
                      {
                        key: "status",
                        label: "状态",
                        render: (r) => statusLabel[r.status] || r.status,
                      },
                    ]}
                  />
                </CardContent>
              </Card>
            </TabsContent>

            <TabsContent value="aging">
              <Card hover={false}>
                <CardHeader>
                  <CardTitle>账龄分析（0-30 / 31-90 / 91-180 / 181-365 / 365+）</CardTitle>
                </CardHeader>
                <CardContent>
                  <SimpleTable
                    empty="暂无账龄数据"
                    rows={aging.map((b) => ({ ...b, id: b.bucket }))}
                    columns={[
                      { key: "bucket", label: "区间(天)" },
                      { key: "count", label: "笔数" },
                      {
                        key: "amount",
                        label: "未付金额",
                        render: (r) => money(r.amount),
                      },
                    ]}
                  />
                </CardContent>
              </Card>
            </TabsContent>
          </Tabs>
        </>
      )}
    </div>
  );
}
