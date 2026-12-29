import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Input, Select, SelectContent, SelectItem, SelectTrigger, SelectValue, Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "../../components/ui";
import { ACCOUNT_POOLS, SIGNAL_CLASS, STATUS_LABEL, moneyText } from "./constants";

export function SignalBadge({ signal }) {
  if (!signal) return null;
  return (
    <Badge className={SIGNAL_CLASS[signal] || ""} variant="secondary">
      {signal}
    </Badge>
  );
}

export function BoardTab({ board }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>部门执行进度（红黄绿）</CardTitle>
      </CardHeader>
      <CardContent>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>范围</TableHead>
              <TableHead>版本</TableHead>
              <TableHead>预算</TableHead>
              <TableHead>占用</TableHead>
              <TableHead>实际</TableHead>
              <TableHead>可用</TableHead>
              <TableHead>执行率</TableHead>
              <TableHead>信号</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {board.map((row) => (
              <TableRow key={row.plan_id}>
                <TableCell>{row.department_name}</TableCell>
                <TableCell>{row.version_label}</TableCell>
                <TableCell>{moneyText(row.budget_amount)}</TableCell>
                <TableCell>{moneyText(row.reserved_amount)}</TableCell>
                <TableCell>{moneyText(row.actual_amount)}</TableCell>
                <TableCell>{moneyText(row.available_amount)}</TableCell>
                <TableCell>{moneyText(row.execution_rate)}%</TableCell>
                <TableCell>
                  <SignalBadge signal={row.signal} />
                </TableCell>
              </TableRow>
            ))}
            {!board.length ? (
              <TableRow>
                <TableCell colSpan={8} className="text-center text-muted-foreground">
                  暂无已生效预算
                </TableCell>
              </TableRow>
            ) : null}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  );
}

export function PlansTab({
  canCreate,
  canUpdate,
  canApprove,
  draftTitle,
  setDraftTitle,
  draftAmount,
  setDraftAmount,
  onCreatePlan,
  plans,
  onSubmitPlan,
  onApprovePlan,
  onCreateVersion,
}) {
  return (
    <div className="space-y-4">
      {canCreate ? (
        <Card>
          <CardHeader>
            <CardTitle>新建公司级年度编制（五大科目池）</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-wrap gap-3">
            <Input
              className="max-w-md"
              value={draftTitle}
              onChange={(e) => setDraftTitle(e.target.value)}
              placeholder="编制标题"
            />
            <Input
              className="w-40"
              value={draftAmount}
              onChange={(e) => setDraftAmount(e.target.value)}
              placeholder="每科目预算额"
            />
            <Button onClick={onCreatePlan}>创建草稿 V1</Button>
          </CardContent>
        </Card>
      ) : null}
      <Card>
        <CardHeader>
          <CardTitle>编制版本列表</CardTitle>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>单号</TableHead>
                <TableHead>标题</TableHead>
                <TableHead>范围</TableHead>
                <TableHead>版本</TableHead>
                <TableHead>状态</TableHead>
                <TableHead>操作</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {plans.map((p) => (
                <TableRow key={p.id}>
                  <TableCell>{p.plan_no}</TableCell>
                  <TableCell>{p.title}</TableCell>
                  <TableCell>
                    {p.scope_level === "COMPANY" ? "公司" : p.department_name || p.department_id}
                  </TableCell>
                  <TableCell>{p.version_label}</TableCell>
                  <TableCell>{STATUS_LABEL[p.status] || p.status}</TableCell>
                  <TableCell className="space-x-2">
                    {p.status === "DRAFT" && canUpdate ? (
                      <Button size="sm" variant="outline" onClick={() => onSubmitPlan(p.id)}>
                        提交审批
                      </Button>
                    ) : null}
                    {p.status === "PENDING_APPROVAL" && canApprove ? (
                      <>
                        <Button size="sm" onClick={() => onApprovePlan(p.id, true)}>
                          批准生效
                        </Button>
                        <Button size="sm" variant="outline" onClick={() => onApprovePlan(p.id, false)}>
                          驳回
                        </Button>
                      </>
                    ) : null}
                    {p.status === "ACTIVE" && canCreate ? (
                      <Button size="sm" variant="outline" onClick={() => onCreateVersion(p.id)}>
                        创建调整版
                      </Button>
                    ) : null}
                  </TableCell>
                </TableRow>
              ))}
              {!plans.length ? (
                <TableRow>
                  <TableCell colSpan={6} className="text-center text-muted-foreground">
                    暂无编制记录
                  </TableCell>
                </TableRow>
              ) : null}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}

export function AdjustmentsTab({ adjustments, canApprove, onApproveAdj }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>调剂 / 追加审批</CardTitle>
      </CardHeader>
      <CardContent>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>单号</TableHead>
              <TableHead>类型</TableHead>
              <TableHead>金额</TableHead>
              <TableHead>状态</TableHead>
              <TableHead>原因</TableHead>
              <TableHead>操作</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {adjustments.map((a) => (
              <TableRow key={a.id}>
                <TableCell>{a.adjustment_no}</TableCell>
                <TableCell>{a.adjustment_type}</TableCell>
                <TableCell>{moneyText(a.amount)}</TableCell>
                <TableCell>{STATUS_LABEL[a.status] || a.status}</TableCell>
                <TableCell className="max-w-xs truncate">{a.reason}</TableCell>
                <TableCell className="space-x-2">
                  {a.status === "PENDING_APPROVAL" && canApprove ? (
                    <>
                      <Button size="sm" onClick={() => onApproveAdj(a.id, true)}>
                        通过
                      </Button>
                      <Button size="sm" variant="outline" onClick={() => onApproveAdj(a.id, false)}>
                        驳回
                      </Button>
                    </>
                  ) : null}
                </TableCell>
              </TableRow>
            ))}
            {!adjustments.length ? (
              <TableRow>
                <TableCell colSpan={6} className="text-center text-muted-foreground">
                  暂无调剂申请
                </TableCell>
              </TableRow>
            ) : null}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  );
}

export function ForecastTab({ completedMonths, setCompletedMonths, forecast }) {
  return (
    <div className="space-y-4">
      <div className="flex items-end gap-3">
        <div>
          <label className="text-sm text-muted-foreground">已完成月份</label>
          <Select value={String(completedMonths)} onValueChange={(v) => setCompletedMonths(Number(v))}>
            <SelectTrigger className="w-28">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {Array.from({ length: 13 }, (_, i) => (
                <SelectItem key={i} value={String(i)}>
                  {i}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      </div>
      <Card>
        <CardHeader>
          <CardTitle>
            滚动预测
            {forecast?.summary ? ` · 偏差 ${moneyText(forecast.summary.variance)}` : ""}
          </CardTitle>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>部门</TableHead>
                <TableHead>科目</TableHead>
                <TableHead>预算</TableHead>
                <TableHead>YTD 实际</TableHead>
                <TableHead>YTD 执行率</TableHead>
                <TableHead>全年预测</TableHead>
                <TableHead>偏差</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {(forecast?.items || []).map((item, idx) => (
                <TableRow key={`${item.department_id}-${item.account_pool}-${idx}`}>
                  <TableCell>{item.department_name}</TableCell>
                  <TableCell>
                    {ACCOUNT_POOLS.find((p) => p.code === item.account_pool)?.label || item.account_pool}
                  </TableCell>
                  <TableCell>{moneyText(item.budget_amount)}</TableCell>
                  <TableCell>{moneyText(item.actual_ytd)}</TableCell>
                  <TableCell>{moneyText(item.execution_rate_ytd)}%</TableCell>
                  <TableCell>{moneyText(item.forecast_annual)}</TableCell>
                  <TableCell>{moneyText(item.variance)}</TableCell>
                </TableRow>
              ))}
              {!forecast?.items?.length ? (
                <TableRow>
                  <TableCell colSpan={7} className="text-center text-muted-foreground">
                    暂无预测数据
                  </TableCell>
                </TableRow>
              ) : null}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}
