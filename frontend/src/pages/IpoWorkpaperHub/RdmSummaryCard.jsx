import { Link } from "react-router-dom";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui";
import { RDM_PATH } from "../ErpConnectorWorkbench/helpers";

const money = (v) => Number(v || 0).toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export default function RdmSummaryCard({ summary, canOpenSource }) {
  const metrics = [
    ["研发项目", summary.project_count],
    ["研发工时", summary.total_hours],
    ["研发领料金额", money(summary.material_amount)],
    ["领料处置闭环率", summary.closure_rate == null ? "-" : `${summary.closure_rate}%`],
    ["研发费用净额", money(summary.expense_amount)],
    ["合规红灯", summary.alert_count],
  ];
  const empty = !summary.project_count && !summary.total_hours && !summary.material_amount
    && !summary.expense_amount && !summary.alert_count;

  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2 space-y-0">
        <CardTitle className="text-base">研发循环核查（飞书研发工作台）</CardTitle>
        {canOpenSource && (
          <Link className="text-sm text-primary underline" to={RDM_PATH}>管理飞书 RDM 数据</Link>
        )}
      </CardHeader>
      <CardContent className="space-y-4 text-sm">
        <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
          {metrics.map(([label, value]) => (
            <div key={label} className="rounded-lg border border-border bg-surface-200 p-3">
              <div className="text-xs text-muted-foreground">{label}</div>
              <div className="mt-1 text-lg font-semibold text-foreground">{value}</div>
            </div>
          ))}
        </div>
        {empty ? (
          <p className="text-muted-foreground">本报告期暂无飞书 RDM 数据。导入真实数据后，明细与汇总指标会写入底稿包的研发循环目录。</p>
        ) : (
          <p className="text-muted-foreground">研发台账明细、汇总指标与红灯清单随底稿包写入 04_voucher_rd 目录。</p>
        )}
        {summary.alerts_by_type?.length > 0 && (
          <div className="flex flex-wrap gap-2">
            {summary.alerts_by_type.map((a) => (
              <span key={a.code} className="status-danger rounded px-2 py-1 text-xs">
                {a.label} {a.count}
              </span>
            ))}
          </div>
        )}
        {summary.recent_alerts?.length > 0 && (
          <ul className="space-y-1 text-foreground">
            {summary.recent_alerts.map((a) => (
              <li key={a.id}>
                <span className="text-muted-foreground">{a.document_date} · {a.project_code || "未关联项目"} · {a.alert_label}：</span>
                {a.message}
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
