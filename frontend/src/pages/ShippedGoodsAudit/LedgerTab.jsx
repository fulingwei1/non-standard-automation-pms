import { useState } from "react";
import { RefreshCw } from "lucide-react";

import { Button, Input } from "../../components/ui";
import { money, OVERDUE_COLOR, STATUS_LABEL } from "./constants";

export default function LedgerTab({ ledgers, onRefresh, onCreate }) {
  const [form, setForm] = useState({
    equipment_name: "",
    customer_name: "",
    book_amount: "",
    ship_date: "",
    site_address: "",
    site_keeper: "",
    is_demo_loan: false,
  });

  const submit = async () => {
    if (!form.equipment_name || !form.customer_name || !form.ship_date) return;
    await onCreate({
      ...form,
      book_amount: Number(form.book_amount || 0),
      is_demo_loan: Boolean(form.is_demo_loan),
    });
    setForm({
      equipment_name: "",
      customer_name: "",
      book_amount: "",
      ship_date: "",
      site_address: "",
      site_keeper: "",
      is_demo_loan: false,
    });
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        <Input
          placeholder="设备名称"
          value={form.equipment_name}
          onChange={(e) => setForm({ ...form, equipment_name: e.target.value })}
          className="w-40"
        />
        <Input
          placeholder="客户名称"
          value={form.customer_name}
          onChange={(e) => setForm({ ...form, customer_name: e.target.value })}
          className="w-40"
        />
        <Input
          type="number"
          placeholder="账面金额"
          value={form.book_amount}
          onChange={(e) => setForm({ ...form, book_amount: e.target.value })}
          className="w-32"
        />
        <Input
          type="date"
          value={form.ship_date}
          onChange={(e) => setForm({ ...form, ship_date: e.target.value })}
          className="w-40"
        />
        <Input
          placeholder="现场地址"
          value={form.site_address}
          onChange={(e) => setForm({ ...form, site_address: e.target.value })}
          className="w-48"
        />
        <Input
          placeholder="保管人"
          value={form.site_keeper}
          onChange={(e) => setForm({ ...form, site_keeper: e.target.value })}
          className="w-28"
        />
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={form.is_demo_loan}
            onChange={(e) => setForm({ ...form, is_demo_loan: e.target.checked })}
          />
          Demo/借机
        </label>
        <Button onClick={submit}>登记台账</Button>
        <Button variant="outline" onClick={onRefresh}>
          <RefreshCw className="mr-2 h-4 w-4" />
          刷新超期
        </Button>
      </div>
      <div className="overflow-x-auto rounded-md border">
        <table className="w-full text-sm">
          <thead className="bg-muted/50">
            <tr>
              <th className="px-3 py-2 text-left">编号</th>
              <th className="px-3 py-2 text-left">设备</th>
              <th className="px-3 py-2 text-left">客户</th>
              <th className="px-3 py-2 text-right">金额</th>
              <th className="px-3 py-2 text-left">状态</th>
              <th className="px-3 py-2 text-left">超期</th>
              <th className="px-3 py-2 text-left">现场</th>
              <th className="px-3 py-2 text-left">发货日</th>
            </tr>
          </thead>
          <tbody>
            {ledgers.map((row) => (
              <tr key={row.id} className="border-t">
                <td className="px-3 py-2">{row.ledger_no}</td>
                <td className="px-3 py-2">{row.equipment_name}</td>
                <td className="px-3 py-2">{row.customer_name}</td>
                <td className="px-3 py-2 text-right">{money(row.book_amount)}</td>
                <td className="px-3 py-2">{STATUS_LABEL[row.status] || row.status}</td>
                <td className="px-3 py-2">
                  <span
                    className={`rounded px-2 py-0.5 text-xs ${OVERDUE_COLOR[row.overdue_level] || ""}`}
                  >
                    {row.overdue_level}
                  </span>
                </td>
                <td className="px-3 py-2">
                  {[row.site_address, row.site_keeper].filter(Boolean).join(" / ") || "-"}
                </td>
                <td className="px-3 py-2">{row.ship_date}</td>
              </tr>
            ))}
            {!ledgers.length && (
              <tr>
                <td colSpan={8} className="px-3 py-8 text-center text-muted-foreground">
                  暂无发出商品台账
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
