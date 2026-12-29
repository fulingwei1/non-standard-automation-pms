import { AlertTriangle, ClipboardList, Mail, Package } from "lucide-react";

import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui";
import { money } from "./constants";

export default function SummaryCards({ summary }) {
  const items = [
    {
      title: "发出商品总金额",
      value: money(summary?.shipped_goods_total_amount),
      icon: Package,
    },
    {
      title: "超180天未验收",
      value: summary?.overdue_180_count ?? 0,
      icon: AlertTriangle,
    },
    {
      title: "待回函客户数",
      value: summary?.pending_reply_customers ?? 0,
      icon: Mail,
    },
    {
      title: "待审批盘点差异",
      value: money(summary?.pending_variance_amount),
      icon: ClipboardList,
    },
  ];

  return (
    <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
      {items.map((item) => (
        <Card key={item.title}>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-sm font-medium text-muted-foreground">
              {item.title}
            </CardTitle>
            <item.icon className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-semibold">{item.value}</div>
          </CardContent>
        </Card>
      ))}
    </div>
  );
}
