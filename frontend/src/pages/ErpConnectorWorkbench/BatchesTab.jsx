import { useCallback, useState } from "react";
import { Badge, Button, FormField } from "../../components/ui";
import { erpConnectorApi } from "../../services/api/erpConnector";
import BatchDetail from "./BatchDetail";
import { BATCH_STATUS, PAGE_SIZE, SOURCE_MODES, batchNote } from "./helpers";
import { DataTable, Notice, OptionSelect, Pager, Section, StatusBadge } from "./shared";
import { useRemote } from "./useRemote";

const STATUS_OPTIONS = Object.fromEntries(
  ["SUCCESS", "PARTIAL", "FAILED"].map((k) => [k, BATCH_STATUS[k].label])
);
const NO_FILTER = { status: "", document_type: "", keyword: "" };

export default function BatchesTab({
  meta, canSync, canPublish, initialBatchId, onChanged, connectorType, version = 0,
}) {
  const [filter, setFilter] = useState(NO_FILTER);
  const [keyword, setKeyword] = useState("");
  const [page, setPage] = useState(1);
  const [expandedId, setExpandedId] = useState(initialBatchId || null);

  const fetcher = useCallback(
    () =>
      erpConnectorApi.listBatches({
        page,
        page_size: PAGE_SIZE,
        status: filter.status || undefined,
        document_type: filter.document_type || undefined,
        keyword: filter.keyword || undefined,
        ...(connectorType && { connector_type: connectorType }),
      }),
    [filter, page, connectorType]
  );
  const { data, loading, error, reload } = useRemote(fetcher, { items: [] }, version);

  const applyFilter = (patch) => {
    setFilter({ ...filter, ...patch });
    setPage(1);
  };
  const handleRerun = (id) => {
    setFilter(NO_FILTER);
    setKeyword("");
    setPage(1);
    setExpandedId(id);
    reload();
    onChanged();
  };

  const columns = [
    { key: "batch_no", label: "批次号" },
    {
      key: "connector_type",
      label: "来源 / 单据",
      render: (r) => (
        <div>
          <div>{meta.document_types[r.document_type]}</div>
          <div className="text-xs text-muted-foreground">
            {meta.connector_types[r.connector_type]} · {SOURCE_MODES[r.source_mode]}
          </div>
        </div>
      ),
    },
    { key: "accounting_period", label: "期间" },
    {
      key: "status",
      label: "状态",
      render: (r) => (
        <div className="flex gap-1">
          <StatusBadge status={r.status} />
          {batchNote(r, "RD_ALERT") > 0 && <Badge variant="danger">红灯 {batchNote(r, "RD_ALERT")}</Badge>}
        </div>
      ),
    },
    { key: "cleaned_count", label: "通过" },
    { key: "error_count", label: "拦截" },
    { key: "duplicate_count", label: "重复" },
    { key: "pending_error_count", label: "待处理" },
    { key: "pass_rate_pct", label: "通过率", render: (r) => `${r.pass_rate_pct}%` },
    {
      key: "actions",
      label: "操作",
      render: (r) => (
        <Button
          size="sm"
          variant="outline"
          aria-expanded={expandedId === r.id}
          onClick={() => setExpandedId(expandedId === r.id ? null : r.id)}
        >
          {expandedId === r.id ? "收起" : "展开"}
        </Button>
      ),
    },
  ];

  return (
    <Section title={connectorType ? "研发数据清洗批次" : "同步与清洗批次"}>
      <form
        className="grid items-end gap-4 md:grid-cols-4"
        onSubmit={(e) => {
          e.preventDefault();
          applyFilter({ keyword: keyword.trim() });
        }}
      >
        <OptionSelect
          name="batch-status"
          label="批次状态"
          allLabel="全部状态"
          options={STATUS_OPTIONS}
          value={filter.status}
          onChange={(e) => applyFilter({ status: e.target.value })}
        />
        <OptionSelect
          name="batch-doc"
          label="单据类型"
          allLabel="全部单据"
          options={connectorType ? meta.rd_document_types : meta.document_types}
          value={filter.document_type}
          onChange={(e) => applyFilter({ document_type: e.target.value })}
        />
        <FormField
          name="batch-keyword"
          label="批次号"
          placeholder="搜索批次号"
          value={keyword}
          onChange={(e) => setKeyword(e.target.value)}
        />
        <Button type="submit" variant="outline">查询</Button>
      </form>
      <Notice>{error}</Notice>
      <DataTable
        columns={columns}
        rows={data.items}
        loading={loading}
        empty="暂无同步批次"
        renderExpanded={(r) =>
          expandedId === r.id && (
            <BatchDetail batch={r} meta={meta} canSync={canSync} canPublish={canPublish} onRerun={handleRerun} />
          )
        }
      />
      <Pager page={page} total={data.total} pages={data.pages} onChange={setPage} />
    </Section>
  );
}
