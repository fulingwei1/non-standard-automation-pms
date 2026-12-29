import { useState } from "react";

import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Input } from "../../components/ui";
import { money, REPLY_LABEL } from "./constants";

export default function ConfirmationTab({
  campaigns,
  letters,
  onCreateCampaign,
  onGenerate,
  onUpdateLetter,
}) {
  const [title, setTitle] = useState("");
  const [bsDate, setBsDate] = useState("2026-12-31");

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        <Input
          placeholder="函证活动标题"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          className="w-56"
        />
        <Input
          type="date"
          value={bsDate}
          onChange={(e) => setBsDate(e.target.value)}
          className="w-40"
        />
        <Button
          onClick={async () => {
            if (!title || !bsDate) return;
            await onCreateCampaign({ title, balance_sheet_date: bsDate });
            setTitle("");
          }}
        >
          创建函证活动
        </Button>
      </div>
      <div className="grid gap-3 md:grid-cols-2">
        {campaigns.map((c) => (
          <Card key={c.id}>
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center justify-between text-base">
                <span>{c.title}</span>
                <Badge variant="outline">{c.status}</Badge>
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-2 text-sm">
              <div>资产负债表日：{c.balance_sheet_date}</div>
              <div>
                函证 {c.letter_count ?? 0} / 待回函 {c.pending_count ?? 0}
              </div>
              <Button size="sm" variant="outline" onClick={() => onGenerate(c.id)}>
                生成发出商品函证清单
              </Button>
            </CardContent>
          </Card>
        ))}
      </div>
      <div className="overflow-x-auto rounded-md border">
        <table className="w-full text-sm">
          <thead className="bg-muted/50">
            <tr>
              <th className="px-3 py-2 text-left">函证编号</th>
              <th className="px-3 py-2 text-left">客户</th>
              <th className="px-3 py-2 text-right">账面金额</th>
              <th className="px-3 py-2 text-left">回函状态</th>
              <th className="px-3 py-2 text-left">操作</th>
            </tr>
          </thead>
          <tbody>
            {letters.map((row) => (
              <tr key={row.id} className="border-t">
                <td className="px-3 py-2">{row.letter_no}</td>
                <td className="px-3 py-2">{row.customer_name}</td>
                <td className="px-3 py-2 text-right">{money(row.book_amount)}</td>
                <td className="px-3 py-2">{REPLY_LABEL[row.reply_status] || row.reply_status}</td>
                <td className="px-3 py-2">
                  <div className="flex flex-wrap gap-1">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() =>
                        onUpdateLetter(row.id, {
                          reply_status: "MATCHED",
                          reply_date: new Date().toISOString().slice(0, 10),
                          confirmed_amount: row.book_amount,
                        })
                      }
                    >
                      相符
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() =>
                        onUpdateLetter(row.id, {
                          reply_status: "NO_REPLY",
                          alternative_evidence: "签收单+现场铭牌水印照片/定位",
                        })
                      }
                    >
                      替代测试
                    </Button>
                  </div>
                </td>
              </tr>
            ))}
            {!letters.length && (
              <tr>
                <td colSpan={5} className="px-3 py-8 text-center text-muted-foreground">
                  暂无函证任务
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
