import { useEffect, useState } from "react";
import { PageHeader } from "../../components/layout";
import {
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Input,
  Label,
  Switch,
  toast,
} from "../../components/ui";
import { usePermission } from "../../hooks/usePermission";
import { financeVoucherExportApi } from "../../services/api/financeVoucherExport";

const currentMonth = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
};

function errText(e) {
  const v = e?.response?.data?.detail || e?.response?.data?.message;
  if (typeof v === "string") return v;
  if (v && typeof v === "object") return v.message || JSON.stringify(v);
  return "请求失败";
}

function payload(res) {
  return res?.formatted ?? res?.data?.data ?? res?.data ?? {};
}

function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export default function FinanceVoucherExportPage() {
  const { hasPermission, isLoading: permLoading } = usePermission();
  const canRead = hasPermission("finance_voucher:read");
  const canConfig = hasPermission("finance_voucher:config");
  const canExport = hasPermission("finance_voucher:export");

  const [period, setPeriod] = useState(currentMonth);
  const [scheme, setScheme] = useState("STANDARD_SCIENTIFIC");
  const [enabled, setEnabled] = useState(false);
  const [mappings, setMappings] = useState([]);
  const [preview, setPreview] = useState(null);
  const [busy, setBusy] = useState(false);
  const [editKey, setEditKey] = useState(null);
  const [editForm, setEditForm] = useState({ account_code: "", account_name: "" });

  const load = async () => {
    if (!canRead) return;
    try {
      const [settingsRes, mapRes] = await Promise.all([
        financeVoucherExportApi.getSettings(),
        financeVoucherExportApi.listAccountMappings(),
      ]);
      setEnabled(Boolean(payload(settingsRes).enabled));
      setMappings(payload(mapRes).items || []);
    } catch (e) {
      toast.error(errText(e));
    }
  };

  useEffect(() => {
    if (!permLoading) load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [permLoading, canRead]);

  const handleToggle = async (value) => {
    if (!canConfig) return;
    try {
      const res = await financeVoucherExportApi.updateSettings({ enabled: value });
      setEnabled(Boolean(payload(res).enabled));
      toast.success(value ? "已启用凭证导出" : "已停用凭证导出");
    } catch (e) {
      toast.error(errText(e));
    }
  };

  const handlePreview = async () => {
    setBusy(true);
    try {
      const res = await financeVoucherExportApi.preview({
        period,
        allocation_scheme: scheme,
      });
      const data = payload(res);
      setPreview(data);
      if (data?.balanced) toast.success("预览完成，借贷平衡");
      else toast.error("存在借贷不平衡，请查看差异明细");
    } catch (e) {
      toast.error(errText(e));
    } finally {
      setBusy(false);
    }
  };

  const handleExport = async (format) => {
    if (!canExport) return;
    setBusy(true);
    try {
      const res = await financeVoucherExportApi.exportFile({
        period,
        format,
        allocation_scheme: scheme,
      });
      const blob = res.data instanceof Blob ? res.data : new Blob([res.data]);
      downloadBlob(blob, `${format}_vouchers_${period}.xlsx`);
      toast.success(`${format} 导出成功`);
    } catch (e) {
      toast.error(errText(e));
    } finally {
      setBusy(false);
    }
  };

  const startEdit = (row) => {
    setEditKey(row.mapping_key);
    setEditForm({
      account_code: row.account_code,
      account_name: row.account_name,
      is_post_acceptance: row.is_post_acceptance,
      category: row.category,
      description: row.description || "",
    });
  };

  const saveMapping = async () => {
    if (!editKey || !canConfig) return;
    try {
      await financeVoucherExportApi.upsertAccountMapping({
        mapping_key: editKey,
        account_code: editForm.account_code,
        account_name: editForm.account_name,
        is_post_acceptance: Boolean(editForm.is_post_acceptance),
        category: editForm.category || "project",
        description: editForm.description,
      });
      toast.success("科目映射已保存");
      setEditKey(null);
      await load();
    } catch (e) {
      toast.error(errText(e));
    }
  };

  if (permLoading) return <div className="p-6 text-sm">加载中…</div>;
  if (!canRead) return <div className="p-6 text-sm">无财务凭证导出权限</div>;

  return (
    <div className="space-y-6 p-6">
      <PageHeader
        title="财务凭证导出"
        description="科目映射 · 凭证预览 · 借贷校验 · 金蝶/用友/通用一键下载"
      />

      <Card>
        <CardHeader>
          <CardTitle>模块启停</CardTitle>
        </CardHeader>
        <CardContent className="flex items-center justify-between">
          <div>
            <Label>启用标准财务凭证导出</Label>
            <p className="text-xs text-muted-foreground">默认关闭，按租户启用</p>
          </div>
          <Switch
            checked={enabled}
            disabled={!canConfig}
            onCheckedChange={handleToggle}
          />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>科目映射</CardTitle>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b text-left">
                <th className="py-2">业务键</th>
                <th>科目编码</th>
                <th>科目名称</th>
                <th>分类</th>
                <th>终验后</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {mappings.map((row) => (
                <tr key={row.mapping_key} className="border-b align-top">
                  <td className="py-2 pr-2">{row.mapping_key}</td>
                  <td className="pr-2">
                    {editKey === row.mapping_key ? (
                      <Input
                        value={editForm.account_code}
                        onChange={(e) =>
                          setEditForm((p) => ({ ...p, account_code: e.target.value }))
                        }
                      />
                    ) : (
                      row.account_code
                    )}
                  </td>
                  <td className="pr-2">
                    {editKey === row.mapping_key ? (
                      <Input
                        value={editForm.account_name}
                        onChange={(e) =>
                          setEditForm((p) => ({ ...p, account_name: e.target.value }))
                        }
                      />
                    ) : (
                      row.account_name
                    )}
                  </td>
                  <td className="pr-2">{row.category}</td>
                  <td className="pr-2">{row.is_post_acceptance ? "是" : "否"}</td>
                  <td>
                    {canConfig ? (
                      editKey === row.mapping_key ? (
                        <div className="flex gap-2">
                          <Button size="sm" onClick={saveMapping}>
                            保存
                          </Button>
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => setEditKey(null)}
                          >
                            取消
                          </Button>
                        </div>
                      ) : (
                        <Button size="sm" variant="outline" onClick={() => startEdit(row)}>
                          编辑
                        </Button>
                      )
                    ) : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>凭证预览与导出</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-2">
              <Label>会计期间</Label>
              <Input value={period} onChange={(e) => setPeriod(e.target.value)} />
            </div>
            <div className="space-y-2">
              <Label>三费分摊口径</Label>
              <select
                className="rounded-md border px-3 py-2 text-sm"
                value={scheme}
                onChange={(e) => setScheme(e.target.value)}
              >
                <option value="STANDARD_SCIENTIFIC">标准科学版</option>
                <option value="SIMPLE_REVENUE">极简一致版</option>
              </select>
            </div>
            <Button onClick={handlePreview} disabled={busy}>
              生成预览
            </Button>
            {canExport ? (
              <>
                <Button
                  variant="outline"
                  disabled={busy}
                  onClick={() => handleExport("kingdee")}
                >
                  金蝶下载
                </Button>
                <Button
                  variant="outline"
                  disabled={busy}
                  onClick={() => handleExport("yonyou")}
                >
                  用友下载
                </Button>
                <Button disabled={busy} onClick={() => handleExport("generic")}>
                  通用 Excel
                </Button>
              </>
            ) : null}
          </div>

          {preview ? (
            <div className="space-y-3">
              <div className="flex flex-wrap gap-4 text-sm">
                <span>
                  借贷状态：
                  <strong className={preview.balanced ? "text-green-600" : "text-red-600"}>
                    {preview.balanced ? "平衡" : "不平衡"}
                  </strong>
                </span>
                <span>借方合计 {preview.total_debit}</span>
                <span>贷方合计 {preview.total_credit}</span>
                <span>凭证 {preview.voucher_count} 张</span>
              </div>
              {!preview.balanced && preview.imbalances?.length ? (
                <div className="rounded-md border border-red-200 bg-red-50 p-3 text-sm">
                  <p className="font-medium text-red-700">差异明细</p>
                  <ul className="mt-2 list-disc pl-5">
                    {preview.imbalances.map((item) => (
                      <li key={item.voucher_no}>
                        {item.voucher_no}: 借 {item.total_debit} / 贷 {item.total_credit}{" "}
                        差 {item.difference}
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
              <div className="rounded-md border p-3 text-xs text-muted-foreground">
                {preview.post_acceptance_guard?.rule}
              </div>
              <div className="max-h-96 overflow-auto rounded-md border">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b bg-muted/40 text-left">
                      <th className="p-2">凭证号</th>
                      <th>摘要</th>
                      <th>科目</th>
                      <th>借方</th>
                      <th>贷方</th>
                    </tr>
                  </thead>
                  <tbody>
                    {preview.vouchers?.flatMap((v) =>
                      v.lines.map((ln) => (
                        <tr key={`${v.voucher_no}-${ln.line_no}`} className="border-b">
                          <td className="p-2">{v.voucher_no}</td>
                          <td>{ln.summary || v.summary}</td>
                          <td>
                            {ln.account_code} {ln.account_name}
                          </td>
                          <td>{ln.debit}</td>
                          <td>{ln.credit}</td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          ) : null}
        </CardContent>
      </Card>
    </div>
  );
}
