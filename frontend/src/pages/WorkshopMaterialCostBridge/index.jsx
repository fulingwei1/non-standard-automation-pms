/**
 * Workshop Material Cost Bridge workbench.
 * BOM quota issue/return, over-issue approval, assembly cost posting, 3-way reconcile.
 */
import { useEffect, useState } from "react";
import {
  Package,
  AlertTriangle,
  CheckCircle2,
  Download,
  RefreshCw,
} from "lucide-react";
import { PageHeader } from "../../components/layout";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/card";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { Badge } from "../../components/ui/badge";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "../../components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "../../components/ui/tabs";
import { api } from "../../services/api/client";

const ROOT = "/workshop-material-cost";

const statusColor = {
  ISSUED: "bg-emerald-500",
  RETURNED: "bg-emerald-500",
  OVER_ISSUE_BLOCKED: "bg-amber-500",
  PENDING: "bg-blue-500",
  APPROVED: "bg-emerald-500",
  REJECTED: "bg-red-500",
  POSTED: "bg-violet-500",
  REVERSED: "bg-gray-500",
  CANCELLED: "bg-gray-500",
};

function SummaryCards({ data }) {
  const items = [
    { label: "本月净领料成本", value: data?.net_issue_cost ?? "-", icon: Package },
    { label: "待审超领单", value: data?.pending_over_issues ?? 0, icon: AlertTriangle },
    { label: "超损耗预警项目", value: data?.over_loss_projects ?? 0, icon: AlertTriangle },
    { label: "待结转工单", value: data?.pending_post_work_orders ?? 0, icon: CheckCircle2 },
  ];
  return (
    <div className="grid gap-4 md:grid-cols-4">
      {items.map((item) => (
        <Card key={item.label}>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">{item.label}</CardTitle>
            <item.icon className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{String(item.value)}</div>
          </CardContent>
        </Card>
      ))}
    </div>
  );
}

export default function WorkshopMaterialCostBridge() {
  const [month, setMonth] = useState(() => new Date().toISOString().slice(0, 7));
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [dashboard, setDashboard] = useState(null);
  const [issues, setIssues] = useState([]);
  const [returns, setReturns] = useState([]);
  const [overs, setOvers] = useState([]);
  const [postings, setPostings] = useState([]);
  const [variance, setVariance] = useState([]);
  const [postForm, setPostForm] = useState({
    project_id: "",
    work_order_id: "",
    period: "",
    note: "",
  });

  const loadAll = async () => {
    setLoading(true);
    setError("");
    try {
      const [dash, issueRes, returnRes, overRes, postRes, varRes] = await Promise.all([
        api.get(`${ROOT}/dashboard`, { params: { month } }),
        api.get(`${ROOT}/issues`, { params: { page_size: 20 } }),
        api.get(`${ROOT}/returns`, { params: { page_size: 20 } }),
        api.get(`${ROOT}/over-issues`, { params: { page_size: 20 } }),
        api.get(`${ROOT}/postings`, { params: { page_size: 20 } }),
        api.get(`${ROOT}/variance`, { params: { month } }),
      ]);
      setDashboard(dash.data);
      setIssues(issueRes.data.items || []);
      setReturns(returnRes.data.items || []);
      setOvers(overRes.data.items || []);
      setPostings(postRes.data.items || []);
      setVariance(varRes.data.rows || []);
    } catch (err) {
      console.error("workshop material cost load failed:", err);
      setError(err?.response?.data?.detail || err.message || "加载失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, [month]);

  const decideOver = async (id, approve) => {
    try {
      await api.post(`${ROOT}/over-issues/${id}/decide`, {
        approve,
        review_note: approve ? "批准超领" : "驳回超领",
      });
      await loadAll();
    } catch (err) {
      console.error("over-issue decide failed:", err);
      setError(err?.response?.data?.detail || "审批失败");
    }
  };

  const runPosting = async () => {
    try {
      const body = {
        project_id: Number(postForm.project_id),
        note: postForm.note || "",
      };
      if (postForm.work_order_id) {
        body.work_order_id = Number(postForm.work_order_id);
      } else if (postForm.period) {
        body.period = postForm.period;
      } else {
        body.period = month;
      }
      await api.post(`${ROOT}/postings`, body);
      await loadAll();
    } catch (err) {
      console.error("posting failed:", err);
      setError(err?.response?.data?.detail || "结转失败");
    }
  };

  const exportIpo = async (fmt) => {
    try {
      const res = await api.get(`${ROOT}/export/ipo`, {
        params: { fmt, month },
        responseType: fmt === "csv" ? "blob" : "json",
      });
      const blob =
        fmt === "csv"
          ? res.data
          : new Blob([JSON.stringify(res.data, null, 2)], {
              type: "application/json",
            });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `ipo-material-reconcile.${fmt}`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      console.error("export failed:", err);
      setError(err?.response?.data?.detail || "导出失败");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="车间材料成本桥接"
        description="BOM 限额领料 / 超领审批 / 装配完工结转 / IPO 三账核对"
        actions={
          <div className="flex items-center gap-2">
            <Input
              type="month"
              value={month}
              onChange={(e) => setMonth(e.target.value)}
              className="w-40"
              aria-label="month"
            />
            <Button variant="outline" onClick={loadAll} disabled={loading}>
              <RefreshCw className="mr-2 h-4 w-4" />
              刷新
            </Button>
          </div>
        }
      />

      {error ? (
        <div className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      ) : null}

      <SummaryCards data={dashboard} />

      <Tabs defaultValue="issues">
        <TabsList>
          <TabsTrigger value="issues">领料 / 退料</TabsTrigger>
          <TabsTrigger value="overs">超领审批</TabsTrigger>
          <TabsTrigger value="post">装配完工结转</TabsTrigger>
          <TabsTrigger value="variance">三账核对</TabsTrigger>
        </TabsList>

        <TabsContent value="issues" className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle>领料单</CardTitle>
            </CardHeader>
            <CardContent>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>单号</TableHead>
                    <TableHead>项目</TableHead>
                    <TableHead>状态</TableHead>
                    <TableHead>日期</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {issues.map((row) => (
                    <TableRow key={row.id}>
                      <TableCell>{row.doc_no}</TableCell>
                      <TableCell>{row.project_id}</TableCell>
                      <TableCell>
                        <Badge className={statusColor[row.status] || "bg-gray-400"}>
                          {row.status}
                        </Badge>
                      </TableCell>
                      <TableCell>{row.issue_date}</TableCell>
                    </TableRow>
                  ))}
                  {!issues.length && !loading ? (
                    <TableRow>
                      <TableCell colSpan={4} className="text-muted-foreground">
                        暂无领料单
                      </TableCell>
                    </TableRow>
                  ) : null}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>退料单</CardTitle>
            </CardHeader>
            <CardContent>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>单号</TableHead>
                    <TableHead>项目</TableHead>
                    <TableHead>状态</TableHead>
                    <TableHead>日期</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {returns.map((row) => (
                    <TableRow key={row.id}>
                      <TableCell>{row.doc_no}</TableCell>
                      <TableCell>{row.project_id}</TableCell>
                      <TableCell>
                        <Badge className={statusColor[row.status] || "bg-gray-400"}>
                          {row.status}
                        </Badge>
                      </TableCell>
                      <TableCell>{row.return_date}</TableCell>
                    </TableRow>
                  ))}
                  {!returns.length && !loading ? (
                    <TableRow>
                      <TableCell colSpan={4} className="text-muted-foreground">
                        暂无退料单
                      </TableCell>
                    </TableRow>
                  ) : null}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="overs">
          <Card>
            <CardHeader>
              <CardTitle>超领审批</CardTitle>
            </CardHeader>
            <CardContent>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>单号</TableHead>
                    <TableHead>物料</TableHead>
                    <TableHead>超领量</TableHead>
                    <TableHead>原因</TableHead>
                    <TableHead>状态</TableHead>
                    <TableHead>操作</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {overs.map((row) => (
                    <TableRow key={row.id}>
                      <TableCell>{row.doc_no}</TableCell>
                      <TableCell>{row.material_code}</TableCell>
                      <TableCell>{String(row.over_qty)}</TableCell>
                      <TableCell>{row.reason_code}</TableCell>
                      <TableCell>
                        <Badge className={statusColor[row.status] || "bg-gray-400"}>
                          {row.status}
                        </Badge>
                      </TableCell>
                      <TableCell className="space-x-2">
                        {row.status === "PENDING" ? (
                          <>
                            <Button size="sm" onClick={() => decideOver(row.id, true)}>
                              批准
                            </Button>
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() => decideOver(row.id, false)}
                            >
                              驳回
                            </Button>
                          </>
                        ) : (
                          "-"
                        )}
                      </TableCell>
                    </TableRow>
                  ))}
                  {!overs.length && !loading ? (
                    <TableRow>
                      <TableCell colSpan={6} className="text-muted-foreground">
                        暂无超领单
                      </TableCell>
                    </TableRow>
                  ) : null}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="post" className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle>一键结转</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-wrap gap-3">
              <Input
                placeholder="项目 ID"
                value={postForm.project_id}
                onChange={(e) =>
                  setPostForm((s) => ({ ...s, project_id: e.target.value }))
                }
                className="w-32"
                aria-label="project_id"
              />
              <Input
                placeholder="工单 ID（完工）"
                value={postForm.work_order_id}
                onChange={(e) =>
                  setPostForm((s) => ({ ...s, work_order_id: e.target.value }))
                }
                className="w-40"
                aria-label="work_order_id"
              />
              <Input
                placeholder="期间 yyyy-mm（按月）"
                value={postForm.period}
                onChange={(e) =>
                  setPostForm((s) => ({ ...s, period: e.target.value }))
                }
                className="w-40"
                aria-label="period"
              />
              <Input
                placeholder="备注"
                value={postForm.note}
                onChange={(e) => setPostForm((s) => ({ ...s, note: e.target.value }))}
                className="w-48"
                aria-label="note"
              />
              <Button onClick={runPosting}>结转直接材料成本</Button>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>结转记录</CardTitle>
            </CardHeader>
            <CardContent>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>单号</TableHead>
                    <TableHead>来源键</TableHead>
                    <TableHead>金额</TableHead>
                    <TableHead>状态</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {postings.map((row) => (
                    <TableRow key={row.id}>
                      <TableCell>{row.posting_no}</TableCell>
                      <TableCell>{row.origin_key}</TableCell>
                      <TableCell>{String(row.amount)}</TableCell>
                      <TableCell>
                        <Badge className={statusColor[row.status] || "bg-gray-400"}>
                          {row.kind}/{row.status}
                        </Badge>
                      </TableCell>
                    </TableRow>
                  ))}
                  {!postings.length && !loading ? (
                    <TableRow>
                      <TableCell colSpan={4} className="text-muted-foreground">
                        暂无结转记录
                      </TableCell>
                    </TableRow>
                  ) : null}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="variance" className="space-y-4">
          <div className="flex gap-2">
            <Button variant="outline" onClick={() => exportIpo("csv")}>
              <Download className="mr-2 h-4 w-4" />
              导出 CSV
            </Button>
            <Button variant="outline" onClick={() => exportIpo("json")}>
              <Download className="mr-2 h-4 w-4" />
              导出 JSON
            </Button>
          </div>
          <Card>
            <CardHeader>
              <CardTitle>BOM vs 净领料 vs 账面直接材料</CardTitle>
            </CardHeader>
            <CardContent>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>项目</TableHead>
                    <TableHead>BOM 标准</TableHead>
                    <TableHead>净领料</TableHead>
                    <TableHead>账面</TableHead>
                    <TableHead>损耗率</TableHead>
                    <TableHead>标记</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {variance.map((row) => (
                    <TableRow key={row.project_id}>
                      <TableCell>
                        {row.project_code || row.project_id} {row.project_name}
                      </TableCell>
                      <TableCell>{String(row.bom_standard_cost)}</TableCell>
                      <TableCell>{String(row.net_issue_cost)}</TableCell>
                      <TableCell>{String(row.booked_direct_material)}</TableCell>
                      <TableCell>{String(row.loss_rate)}</TableCell>
                      <TableCell>
                        {(row.flags || []).map((flag) => (
                          <Badge key={flag} className="mr-1 bg-amber-500">
                            {flag}
                          </Badge>
                        ))}
                      </TableCell>
                    </TableRow>
                  ))}
                  {!variance.length && !loading ? (
                    <TableRow>
                      <TableCell colSpan={6} className="text-muted-foreground">
                        暂无核对数据
                      </TableCell>
                    </TableRow>
                  ) : null}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  );
}
