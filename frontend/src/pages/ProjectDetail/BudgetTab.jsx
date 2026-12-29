import { useEffect, useState } from "react";
import { formatCurrency, formatDate } from "../../lib/utils";
import { Card, CardContent, Button, Progress } from "../../components/ui";
import { FileText, Download, Plus, Lock } from "lucide-react";
import { budgetApi } from "../../services/api/budget";
import { quoteCompareApi } from "../../services/api/quoteCompare";

const yuan = (v) => formatCurrency(Number(v || 0));

export default function BudgetTab({
  normalizedProject: p,
  costs,
  documents,
  budgetUtilization,
  onOpenAddMember,
}) {
  const totalCosts = (costs || []).reduce((sum, c) => sum + (c.amount || 0), 0);
  const [snapshot, setSnapshot] = useState(null);
  const [initiation, setInitiation] = useState(null);
  const [threeWay, setThreeWay] = useState(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  const projectId = p?.id;

  useEffect(() => {
    if (!projectId) return;
    let cancelled = false;
    (async () => {
      try {
        const [snapRes, initRes, compareRes] = await Promise.allSettled([
          budgetApi.getPresaleSnapshot(projectId),
          budgetApi.getInitiationBudget(projectId),
          quoteCompareApi.detail(projectId),
        ]);
        if (cancelled) return;
        if (snapRes.status === "fulfilled") {
          setSnapshot(snapRes.value?.data || snapRes.value);
        }
        if (initRes.status === "fulfilled") {
          setInitiation(initRes.value?.data || initRes.value);
        }
        if (compareRes.status === "fulfilled") {
          const detail = compareRes.value?.data || compareRes.value;
          setThreeWay(detail?.project || detail);
        }
      } catch {
        // 无权限或无快照时保持空态
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [projectId]);

  const handleLock = async () => {
    if (!initiation?.id || initiation.is_initiation_baseline) return;
    setBusy(true);
    setMessage("");
    try {
      const res = await budgetApi.lockInitiation(initiation.id, {
        note: "项目详情页锁定立项预算基线",
      });
      setInitiation(res.data || res);
      setMessage("立项预算基线已锁定");
    } catch (err) {
      setMessage(err?.response?.data?.detail || "锁定失败，请确认预算审批权限");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <Card>
          <CardContent className="p-6">
            <h3 className="text-lg font-semibold mb-4">预算概览</h3>
            <div className="space-y-4">
              <div className="flex justify-between">
                <span className="text-muted-foreground">项目预算</span>
                <span className="font-bold">{yuan(p.budget)}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-muted-foreground">已使用</span>
                <span className="font-bold">{yuan(totalCosts)}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-muted-foreground">使用率</span>
                <span className="font-bold">{budgetUtilization}%</span>
              </div>
              <Progress value={budgetUtilization} className="mt-2" />
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-6">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-lg font-semibold">成本明细</h3>
              <Button variant="outline" size="sm">
                <Plus className="mr-2 h-4 w-4" />
                添加成本
              </Button>
            </div>
            <div className="space-y-2">
              {(costs || []).slice(0, 5).map((cost) => (
                <div key={cost.id} className="flex justify-between py-2 border-b">
                  <span>{cost.name || cost.description}</span>
                  <span className="font-medium">{yuan(cost.amount)}</span>
                </div>
              ))}
              {(!costs || costs.length === 0) && (
                <p className="text-center text-gray-500 py-4">暂无成本记录</p>
              )}
            </div>
          </CardContent>
        </Card>
      </div>

      {(snapshot || initiation || threeWay) && (
        <Card>
          <CardContent className="p-6 space-y-4">
            <div className="flex items-center justify-between gap-3">
              <h3 className="text-lg font-semibold">售前估算 / 立项预算基线</h3>
              {initiation && !initiation.is_initiation_baseline && (
                <Button
                  size="sm"
                  disabled={busy}
                  onClick={handleLock}
                >
                  <Lock className="mr-2 h-4 w-4" />
                  锁定立项基线
                </Button>
              )}
            </div>
            {message && (
              <p className="text-sm text-muted-foreground">{message}</p>
            )}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-sm">
              <div>
                <div className="text-muted-foreground mb-1">售前估算</div>
                <div className="font-semibold">
                  {yuan(threeWay?.presale_estimate ?? snapshot?.total_amount)}
                </div>
              </div>
              <div>
                <div className="text-muted-foreground mb-1">立项预算</div>
                <div className="font-semibold">
                  {yuan(
                    threeWay?.initiation_budget ?? initiation?.total_amount
                  )}
                  {initiation?.is_initiation_baseline ? "（已锁定）" : "（未锁定）"}
                </div>
              </div>
              <div>
                <div className="text-muted-foreground mb-1">实际成本(COGS)</div>
                <div className="font-semibold">
                  {yuan(threeWay?.actual_cost)}
                </div>
              </div>
            </div>
            {snapshot?.items?.length > 0 && (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b text-left text-muted-foreground">
                      <th className="py-2">类别</th>
                      <th className="py-2">售前估算</th>
                      <th className="py-2">立项预算</th>
                    </tr>
                  </thead>
                  <tbody>
                    {snapshot.items.map((item) => {
                      const initItem = (initiation?.items || []).find(
                        (row) => row.cost_category === item.cost_category
                      );
                      return (
                        <tr key={item.cost_category} className="border-b">
                          <td className="py-2">{item.cost_item}</td>
                          <td className="py-2">{yuan(item.amount)}</td>
                          <td className="py-2">
                            {yuan(initItem?.budget_amount ?? item.amount)}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      <Card>
        <CardContent className="p-6">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-lg font-semibold">项目文档</h3>
            <Button variant="outline" size="sm" onClick={onOpenAddMember}>
              <Plus className="mr-2 h-4 w-4" />
              上传文档
            </Button>
          </div>
          <div className="space-y-3">
            {(documents || []).map((doc) => (
              <div
                key={doc.id}
                className="flex items-center justify-between p-3 border rounded"
              >
                <div className="flex items-center space-x-3">
                  <FileText className="h-5 w-5 text-blue-500" />
                  <div>
                    <p className="font-medium">{doc.name}</p>
                    <p className="text-sm text-gray-600">{doc.type}</p>
                  </div>
                </div>
                <div className="flex items-center space-x-2">
                  <span className="text-sm text-gray-500">
                    {formatDate(doc.created_at)}
                  </span>
                  <Button variant="ghost" size="sm">
                    <Download className="h-4 w-4" />
                  </Button>
                </div>
              </div>
            ))}
            {documents?.length === 0 && (
              <p className="text-center text-gray-500 py-4">暂无文档</p>
            )}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
