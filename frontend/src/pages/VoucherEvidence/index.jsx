import { useCallback, useEffect, useState } from "react";
import { PageHeader } from "../../components/layout";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Input,
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
} from "../../components/ui";
import { voucherEvidenceApi } from "../../services/api/voucherEvidence";

const FLAG_LABEL = {
  MISSING_EVIDENCE: "无证入账",
  AMOUNT_MISMATCH: "金额差异",
  DATE_ANOMALY: "日期倒挂/跨期",
  COUNTERPARTY_MISMATCH: "主体不一致",
  DUPLICATE_EVIDENCE: "一证多挂",
};

const STATUS_LABEL = {
  OPEN: "待处理",
  CLEARED: "已勾稽",
  REMEDIATION: "整改中",
  MANUALLY_VERIFIED: "人工核销",
};

function SummaryCards({ summary }) {
  const items = [
    {
      label: "凭证外部证据完整率",
      value: `${summary?.evidence_completeness_pct ?? 0}%`,
    },
    { label: "无证入账", value: summary?.missing_evidence_count ?? 0 },
    {
      label: "第三方回款/主体不一致",
      value: summary?.counterparty_mismatch_count ?? 0,
    },
    {
      label: "金额/日期异常",
      value: summary?.amount_or_date_anomaly_count ?? 0,
    },
  ];
  return (
    <div className="grid gap-4 md:grid-cols-4">
      {items.map((item) => (
        <Card key={item.label} hover={false}>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm text-muted-foreground">{item.label}</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-semibold text-foreground">{item.value}</div>
          </CardContent>
        </Card>
      ))}
    </div>
  );
}

function SimpleTable({ columns, rows, empty }) {
  if (!rows?.length) {
    return <p className="text-sm text-muted-foreground py-6">{empty || "暂无数据"}</p>;
  }
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-border text-left text-muted-foreground">
            {columns.map((c) => (
              <th key={c.key} className="py-2 pr-3 font-medium">
                {c.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id || row.match_no} className="border-b border-border">
              {columns.map((c) => (
                <td key={c.key} className="py-2 pr-3 text-foreground">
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

function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export default function VoucherEvidencePage() {
  const [summary, setSummary] = useState(null);
  const [matches, setMatches] = useState([]);
  const [evidences, setEvidences] = useState([]);
  const [period, setPeriod] = useState("");
  const [flagFilter, setFlagFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [showImport, setShowImport] = useState(false);
  const [importText, setImportText] = useState("");
  const [linkMatchId, setLinkMatchId] = useState(null);
  const [linkEvidenceId, setLinkEvidenceId] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const params = {};
      if (period) params.period = period;
      const matchParams = { page: 1, page_size: 100, ...params };
      if (flagFilter) matchParams.red_flag = flagFilter;
      const [dash, matchRes, evRes] = await Promise.all([
        voucherEvidenceApi.getDashboard(params),
        voucherEvidenceApi.listMatches(matchParams),
        voucherEvidenceApi.listEvidences({ page: 1, page_size: 50, ...params }),
      ]);
      setSummary(dash.data);
      setMatches(matchRes.data?.items || []);
      setEvidences(evRes.data?.items || []);
    } catch (e) {
      setError(e?.response?.data?.detail || e.message || "加载失败");
    } finally {
      setLoading(false);
    }
  }, [period, flagFilter]);

  useEffect(() => {
    load();
  }, [load]);

  const runReconcile = async (full = false) => {
    setBusy(true);
    setError("");
    try {
      await voucherEvidenceApi.reconcile(full ? {} : { period: period || undefined });
      await load();
    } catch (e) {
      setError(e?.response?.data?.detail || e.message || "勾稽失败");
    } finally {
      setBusy(false);
    }
  };

  const runExtract = async () => {
    setBusy(true);
    try {
      await voucherEvidenceApi.extract(period || undefined);
      await load();
    } catch (e) {
      setError(e?.response?.data?.detail || e.message || "抽取失败");
    } finally {
      setBusy(false);
    }
  };

  const doImport = async () => {
    setBusy(true);
    try {
      const text = importText.trim();
      if (text.startsWith("[") || text.startsWith("{")) {
        const parsed = JSON.parse(text);
        const records = Array.isArray(parsed) ? parsed : parsed.records || [];
        await voucherEvidenceApi.importJson(records);
      } else {
        await voucherEvidenceApi.importCsv(text);
      }
      setShowImport(false);
      setImportText("");
      await load();
    } catch (e) {
      setError(e?.response?.data?.detail || e.message || "导入失败");
    } finally {
      setBusy(false);
    }
  };

  const doExport = async (format) => {
    try {
      const params = { format };
      if (period) params.period = period;
      if (flagFilter) params.red_flag = flagFilter;
      const res = await voucherEvidenceApi.exportRedFlags(params);
      downloadBlob(
        res.data,
        `voucher_evidence_red_flags.${format === "json" ? "json" : "csv"}`
      );
    } catch (e) {
      setError(e?.response?.data?.detail || e.message || "导出失败");
    }
  };

  const doLink = async () => {
    if (!linkMatchId || !linkEvidenceId) return;
    setBusy(true);
    try {
      await voucherEvidenceApi.linkEvidence(linkMatchId, Number(linkEvidenceId));
      setLinkMatchId(null);
      setLinkEvidenceId("");
      await load();
    } catch (e) {
      setError(e?.response?.data?.detail || e.message || "补挂失败");
    } finally {
      setBusy(false);
    }
  };

  const doResolve = async (matchId, action) => {
    setBusy(true);
    try {
      await voucherEvidenceApi.resolve(matchId, {
        action,
        note: action === "MANUAL_CLEAR" ? "人工核销确认" : "转整改跟进",
      });
      await load();
    } catch (e) {
      setError(e?.response?.data?.detail || e.message || "处理失败");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="凭证外部证据勾稽"
        description="IPO 财务凭证与银行回单/发票/物流签收/验收单/合同自动勾稽与缺证标红"
      />

      <div className="flex flex-wrap items-end gap-3">
        <div>
          <label className="text-xs text-muted-foreground">会计期间 YYYY-MM</label>
          <Input
            className="w-36"
            value={period}
            placeholder="如 2026-12"
            onChange={(e) => setPeriod(e.target.value)}
          />
        </div>
        <div>
          <label className="text-xs text-muted-foreground">红灯类型</label>
          <select
            className="form-control-theme block w-48 rounded border border-slate-200 bg-white px-2 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
            value={flagFilter}
            onChange={(e) => setFlagFilter(e.target.value)}
          >
            <option value="">全部</option>
            {Object.entries(FLAG_LABEL).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </div>
        <Button disabled={busy || loading} onClick={() => runReconcile(false)}>
          按月勾稽
        </Button>
        <Button disabled={busy || loading} variant="secondary" onClick={() => runReconcile(true)}>
          全量勾稽
        </Button>
        <Button disabled={busy} variant="secondary" onClick={runExtract}>
          抽取系统证据
        </Button>
        <Button disabled={busy} variant="secondary" onClick={() => setShowImport(true)}>
          批量导入
        </Button>
        <Button disabled={busy} variant="secondary" onClick={() => doExport("csv")}>
          导出 CSV
        </Button>
        <Button disabled={busy} variant="secondary" onClick={() => doExport("json")}>
          导出 JSON
        </Button>
      </div>

      {error ? <p className="text-sm text-rose-600 dark:text-rose-400">{error}</p> : null}
      {loading ? (
        <p className="text-sm text-muted-foreground">加载中…</p>
      ) : (
        <SummaryCards summary={summary} />
      )}

      {showImport ? (
        <Card hover={false}>
          <CardHeader>
            <CardTitle className="text-base text-foreground">
              银行回单 / 发票批量导入（JSON 数组或 CSV）
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <textarea
              className="form-control-theme min-h-40 w-full rounded border border-slate-200 bg-white p-3 text-sm text-slate-900 placeholder:text-slate-500 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100 dark:placeholder:text-slate-400"
              value={importText}
              onChange={(e) => setImportText(e.target.value)}
              placeholder='CSV: evidence_type,external_ref_no,counterparty_name,amount,evidence_date&#10;或 JSON: [{"evidence_type":"BANK_RECEIPT",...}]'
            />
            <div className="flex gap-2">
              <Button disabled={busy || !importText.trim()} onClick={doImport}>
                确认导入
              </Button>
              <Button variant="secondary" onClick={() => setShowImport(false)}>
                取消
              </Button>
            </div>
          </CardContent>
        </Card>
      ) : null}

      <Tabs defaultValue="flags">
        <TabsList>
          <TabsTrigger value="flags">五类红灯明细</TabsTrigger>
          <TabsTrigger value="matrix">勾稽矩阵</TabsTrigger>
          <TabsTrigger value="evidences">外部证据台账</TabsTrigger>
        </TabsList>
        <TabsContent value="flags">
          <Card hover={false}>
            <CardContent className="pt-4">
              <SimpleTable
                empty="暂无红灯"
                rows={matches.filter((m) => m.primary_red_flag && m.status === "OPEN")}
                columns={[
                  { key: "match_no", label: "勾稽单号" },
                  { key: "voucher_no", label: "凭证号" },
                  { key: "voucher_type", label: "凭证类型" },
                  {
                    key: "primary_red_flag",
                    label: "红灯",
                    render: (r) => (
                      <Badge variant="danger">
                        {FLAG_LABEL[r.primary_red_flag] || r.primary_red_flag}
                      </Badge>
                    ),
                  },
                  { key: "voucher_amount", label: "凭证金额" },
                  { key: "amount_variance", label: "金额差" },
                  {
                    key: "actions",
                    label: "处理",
                    render: (r) => (
                      <div className="flex flex-wrap gap-2">
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => {
                            setLinkMatchId(r.id);
                            setLinkEvidenceId("");
                          }}
                        >
                          补挂证据
                        </Button>
                        <Button
                          size="sm"
                          variant="secondary"
                          disabled={busy}
                          onClick={() => doResolve(r.id, "MANUAL_CLEAR")}
                        >
                          人工核销
                        </Button>
                        <Button
                          size="sm"
                          variant="secondary"
                          disabled={busy}
                          onClick={() => doResolve(r.id, "REMEDIATE")}
                        >
                          转整改
                        </Button>
                      </div>
                    ),
                  },
                ]}
              />
              {linkMatchId ? (
                <div className="mt-4 flex flex-wrap items-end gap-2 border-t border-border pt-4">
                  <div>
                    <label className="text-xs text-muted-foreground">
                      补挂证据 ID（勾稽 #{linkMatchId}）
                    </label>
                    <Input
                      className="w-40"
                      value={linkEvidenceId}
                      onChange={(e) => setLinkEvidenceId(e.target.value)}
                    />
                  </div>
                  <Button disabled={busy} onClick={doLink}>
                    确认补挂
                  </Button>
                  <Button variant="secondary" onClick={() => setLinkMatchId(null)}>
                    取消
                  </Button>
                </div>
              ) : null}
            </CardContent>
          </Card>
        </TabsContent>
        <TabsContent value="matrix">
          <Card hover={false}>
            <CardContent className="pt-4">
              <SimpleTable
                empty="暂无勾稽结果，请先运行勾稽"
                rows={matches}
                columns={[
                  { key: "match_no", label: "勾稽单号" },
                  { key: "period", label: "期间" },
                  { key: "voucher_no", label: "凭证号" },
                  { key: "voucher_type", label: "类型" },
                  { key: "voucher_counterparty", label: "往来主体" },
                  { key: "evidence_id", label: "证据ID" },
                  {
                    key: "status",
                    label: "状态",
                    render: (r) => STATUS_LABEL[r.status] || r.status,
                  },
                  {
                    key: "primary_red_flag",
                    label: "主红灯",
                    render: (r) =>
                      r.primary_red_flag ? (
                        <Badge variant="danger">
                          {FLAG_LABEL[r.primary_red_flag] || r.primary_red_flag}
                        </Badge>
                      ) : (
                        <Badge>绿</Badge>
                      ),
                  },
                ]}
              />
            </CardContent>
          </Card>
        </TabsContent>
        <TabsContent value="evidences">
          <Card hover={false}>
            <CardContent className="pt-4">
              <SimpleTable
                empty="暂无外部证据，可批量导入或抽取系统证据"
                rows={evidences}
                columns={[
                  { key: "evidence_no", label: "证据编号" },
                  { key: "evidence_type", label: "类型" },
                  { key: "external_ref_no", label: "外部编号" },
                  { key: "counterparty_name", label: "对方主体" },
                  { key: "amount", label: "金额" },
                  { key: "evidence_date", label: "证据日" },
                  { key: "source_system", label: "来源" },
                  { key: "attachment_no", label: "附件编号" },
                ]}
              />
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  );
}
