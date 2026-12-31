import { useCallback, useState } from "react";
import { Badge, Button, FormField, toast } from "../../components/ui";
import { erpConnectorApi } from "../../services/api/erpConnector";
import {
  EMPTY_SOURCE,
  PAGE_SIZE,
  batchNote,
  batchSummary,
  downloadBlob,
  isRdDocument,
  isSample,
  payload,
  readBlobText,
  sourceBody,
} from "./helpers";
import { ALERT_COLUMNS, rdRecordColumns } from "./rdmColumns";
import { DataTable, Notice, Pager, SourceInput } from "./shared";
import { useAction, useRemote } from "./useRemote";

const EVIDENCE_TYPES = ["SALES_INVOICE", "BANK_RECEIPT"];
const mapped = (erp, pms) => (erp ? `${erp} → ${pms || "未映射"}` : "-");

const RECORD_COLUMNS = [
  { key: "document_no", label: "单据号" },
  { key: "document_date", label: "日期" },
  { key: "entity_code", label: "主体" },
  { key: "account", label: "科目映射", render: (r) => mapped(r.account_code, r.pms_account_code) },
  { key: "project", label: "项目映射", render: (r) => mapped(r.project_code, r.pms_project_code) },
  { key: "party", label: "往来方", render: (r) => mapped(r.counterparty_code, r.pms_counterparty_code) },
  { key: "material", label: "物料", render: (r) => mapped(r.material_code, r.pms_material_code) },
  { key: "amount", label: "金额", render: (r) => `${r.amount} ${r.currency}${r.direction ? ` (${r.direction})` : ""}` },
];

const VIEWS = {
  errors: { fetch: erpConnectorApi.listBatchErrors, empty: "该批次没有被拦截的数据" },
  records: { fetch: erpConnectorApi.listBatchRecords, empty: "该批次没有清洗通过的数据" },
  alerts: {
    fetch: (id, params) => erpConnectorApi.listRdmAlerts({ ...params, batch_id: id, include_resolved: true }),
    empty: "该批次没有触发研发合规红灯",
  },
};

function errorColumns(labels) {
  return [
    { key: "row_no", label: "行号" },
    { key: "document_no", label: "单据号" },
    {
      key: "error_code",
      label: "错误类型",
      render: (r) => (
        <Badge variant={r.error_code === "DUPLICATE_RECORD" ? "secondary" : "danger"}>
          {labels[r.error_code] || r.error_code}
        </Badge>
      ),
    },
    { key: "error_message", label: "错误原因", render: (r) => <span className="whitespace-normal">{r.error_message}</span> },
    { key: "resolved", label: "处理状态", render: (r) => (r.resolved ? "已处理" : "待处理") },
  ];
}

function RerunForm({ batch, busy, onLoad, onSubmit }) {
  const [source, setSource] = useState(EMPTY_SOURCE);
  const [period, setPeriod] = useState(batch.accounting_period || "");
  return (
    <div className="space-y-3">
      <SourceInput
        id={`rerun-${batch.id}`}
        label="修正后的数据"
        placeholder="留空则用原始数据重新校验（适用于补齐映射后）；也可粘贴修正后的 CSV / JSON"
        value={source}
        onChange={setSource}
      />
      <div className="flex flex-wrap items-end gap-2">
        <FormField
          name={`rerun-period-${batch.id}`}
          label="重跑会计期间"
          type="text"
          inputMode="numeric"
          placeholder="2026-12"
          pattern="\\d{4}-\\d{2}"
          title="格式 YYYY-MM，例如 2026-12"
          value={period}
          onChange={(e) => setPeriod(e.target.value)}
        />
        <Button variant="outline" disabled={busy} onClick={() => onLoad((text) => setSource({ text, file: null }))}>
          载入待整改数据
        </Button>
        <Button
          disabled={busy}
          onClick={() => onSubmit({ ...sourceBody(source), accounting_period: period || undefined })}
        >
          重跑批次
        </Button>
      </div>
    </div>
  );
}

export default function BatchDetail({ batch, meta, canSync, canPublish, onRerun }) {
  const hasIssues = batch.error_count + batch.duplicate_count > 0;
  const [view, setView] = useState(hasIssues || !batch.cleaned_count ? "errors" : "records");
  const [page, setPage] = useState(1);
  const [fixing, setFixing] = useState(false);
  const { busy, run } = useAction();

  const isRd = isRdDocument(batch.document_type);
  const revised = batchNote(batch, "RD_REVISED");
  const resolved = batchNote(batch, "RD_ALERT_RESOLVED");

  const fetcher = useCallback(
    () => VIEWS[view].fetch(batch.id, { page, page_size: PAGE_SIZE }),
    [batch.id, page, view]
  );
  const { data, loading, error } = useRemote(fetcher, { items: [] });

  const switchView = (next) => {
    setView(next);
    setPage(1);
  };
  const exportCsv = (handle) =>
    run(async () => handle((await erpConnectorApi.exportBatchErrors(batch.id)).data));
  const rerun = (body) =>
    run(async () => {
      const next = payload(await erpConnectorApi.rerunBatch(batch.id, body));
      toast.success(batchSummary(next));
      onRerun(next.id);
    });
  const publish = () =>
    run(async () => {
      const res = payload(await erpConnectorApi.publishEvidence(batch.id));
      toast.success(`已登记 ${res.created} 条凭证证据，跳过已存在 ${res.skipped} 条`);
    });

  const publishable =
    canSync && canPublish && batch.cleaned_count > 0 &&
    EVIDENCE_TYPES.includes(batch.document_type) && !isSample(batch);

  return (
    <div className="space-y-4 py-2">
      {batch.status === "FAILED" && !batch.total_count && <Notice>{batch.error_summary}</Notice>}
      <div className="flex flex-wrap gap-2">
        <Button size="sm" variant={view === "errors" ? "default" : "outline"} onClick={() => switchView("errors")}>
          拦截明细（{batch.error_count + batch.duplicate_count}）
        </Button>
        <Button size="sm" variant={view === "records" ? "default" : "outline"} onClick={() => switchView("records")}>
          清洗结果（{batch.cleaned_count}）
        </Button>
        {isRd && (
          <Button size="sm" variant={view === "alerts" ? "default" : "outline"} onClick={() => switchView("alerts")}>
            合规红灯（{batchNote(batch, "RD_ALERT")}）
          </Button>
        )}
        {batch.error_count > 0 && (
          <Button
            size="sm"
            variant="outline"
            disabled={busy}
            onClick={() => exportCsv((blob) => downloadBlob(blob, `erp_errors_${batch.batch_no}.csv`))}
          >
            导出脏数据 CSV
          </Button>
        )}
        {canSync && batch.pending_error_count > 0 && (
          <Button size="sm" variant="outline" onClick={() => setFixing(!fixing)}>整改重跑</Button>
        )}
        {publishable && (
          <Button size="sm" variant="outline" disabled={busy} onClick={publish}>登记为凭证证据</Button>
        )}
      </div>
      {fixing && (
        <RerunForm
          batch={batch}
          busy={busy}
          onLoad={(fill) => exportCsv(async (blob) => fill(await readBlobText(blob)))}
          onSubmit={rerun}
        />
      )}
      {(revised > 0 || resolved > 0) && (
        <p className="text-sm text-muted-foreground">
          本批次更新已有记录 {revised} 条，消除既有红灯 {resolved} 条。
        </p>
      )}
      <Notice>{error}</Notice>
      <DataTable
        columns={{
          errors: errorColumns(meta.error_codes),
          records: isRd ? rdRecordColumns(batch.document_type) : RECORD_COLUMNS,
          alerts: ALERT_COLUMNS,
        }[view]}
        rows={loading ? [] : data.items}
        loading={loading}
        empty={VIEWS[view].empty}
      />
      <Pager page={page} total={data.total} pages={data.pages} onChange={setPage} />
    </div>
  );
}
