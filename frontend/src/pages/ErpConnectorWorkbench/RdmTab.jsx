import { useCallback, useState } from "react";
import { Badge, Button, toast } from "../../components/ui";
import { erpConnectorApi } from "../../services/api/erpConnector";
import BatchesTab from "./BatchesTab";
import { ConnectorForm, MODES } from "./ConnectorTab";
import { EMPTY_CONNECTOR, RDM_TYPE, batchNote, downloadBlob, isSample, payload } from "./helpers";
import ImportPanel from "./ImportPanel";
import { ALERT_COLUMNS } from "./rdmColumns";
import { DataTable, Notice, OptionSelect, Pager, Section } from "./shared";
import { useAction, useRemote } from "./useRemote";

const SHORT_NAMES = {
  RD_PROJECT: "研发立项",
  RD_TIMESHEET: "日工时",
  RD_MATERIAL_DISPOSITION: "领料处置",
  RD_EXPENSE_VOUCHER: "费用凭证",
};
const SCOPES = { live: "真实数据", sample: "示例数据" };
const DEFAULTS = {
  ...EMPTY_CONNECTOR, connector_type: RDM_TYPE, connector_code: "RDM01",
  connector_name: "飞书研发工作台（RDM）",
};
const RDM_ONLY = { [RDM_TYPE]: DEFAULTS.connector_name };
const WEBHOOK_PATH = "/api/v1/finance/erp-connector/rdm/webhook";

const total = (counts) => Object.values(counts || {}).reduce((sum, n) => sum + n, 0);

function Metric({ label, value, danger, children, footer }) {
  return (
    <div className="flex min-h-[112px] flex-col rounded-lg border border-border bg-card p-3">
      <div className="text-[13px] text-muted-foreground">{label}</div>
      <div
        className={`mt-2 text-2xl font-semibold tabular-nums ${
          danger
            ? "text-[var(--status-danger-fg)]"
            : "text-foreground"
        }`}
      >
        {value}
      </div>
      <div className="mt-auto pt-2 min-h-[28px]">
        {children || footer || null}
      </div>
    </div>
  );
}

function AlertsPanel({ meta, sample, version, onViewBatch }) {
  const [code, setCode] = useState("");
  const [page, setPage] = useState(1);
  const fetcher = useCallback(
    () => erpConnectorApi.listRdmAlerts({ page, page_size: 10, sample, alert_code: code || undefined }),
    [page, sample, code]
  );
  const { data, loading, error } = useRemote(fetcher, { items: [] }, version);
  const columns = [
    ...ALERT_COLUMNS,
    {
      key: "batch",
      label: "操作",
      render: (r) => <Button size="sm" variant="ghost" onClick={() => onViewBatch(r.batch_id)}>查看批次</Button>,
    },
  ];
  return (
    <Section
      title="研发合规红灯"
      actions={
        <OptionSelect
          name="rdm-alert-code"
          aria-label="红灯类型"
          allLabel="全部红灯类型"
          options={meta.rd_alert_codes}
          value={code}
          onChange={(e) => {
            setCode(e.target.value);
            setPage(1);
          }}
        />
      }
    >
      <Notice>{error}</Notice>
      <DataTable columns={columns} rows={data.items} loading={loading} empty="暂无研发合规红灯" />
      <Pager page={page} total={data.total} pages={data.pages} onChange={setPage} />
    </Section>
  );
}

function simulationText(batches) {
  const sum = (pick) => batches.reduce((n, b) => n + pick(b), 0);
  const cleaned = sum((b) => b.cleaned_count);
  if (!cleaned) return "示例数据已同步过，本次全部幂等跳过。";
  return `已模拟同步 ${batches.length} 类研发数据，入库 ${cleaned} 条，触发红灯 ${sum((b) => batchNote(b, "RD_ALERT"))} 条。`;
}

function IntegrationHelp() {
  return (
    <details className="text-sm text-muted-foreground">
      <summary className="cursor-pointer">在线接入方式</summary>
      <div className="mt-2 space-y-1">
        <p>API 拉取：配置在线连接器后，在下方选择该连接器并点击「在线拉取并清洗」。系统以 GET 请求该地址，参数为 entity、period、start_date、end_date。</p>
        <p>Webhook 推送：POST {WEBHOOK_PATH}，请求头携带具备同步权限账号的 Bearer 令牌，请求体为 {"{ entity, records }"} 或按实体名整包推送。</p>
        <p>实体名：rd_projects、rd_timesheets、rd_material_dispositions、rd_expense_vouchers。</p>
      </div>
    </details>
  );
}

function Overview({ meta, scope, current, busy, onScope, onDownload }) {
  const alerts = total(current.alerts);
  return (
    <>
      <div className="flex flex-wrap items-center gap-2">
        {Object.entries(SCOPES).map(([key, label]) => (
          <Button
            key={key}
            size="sm"
            variant={scope === key ? "secondary" : "ghost"}
            aria-pressed={scope === key}
            onClick={() => onScope(key)}
          >
            {label}
          </Button>
        ))}
        {scope === "sample" && (
          <span className="text-sm text-muted-foreground">示例数据仅用于演示，不进入 IPO 底稿。</span>
        )}
      </div>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5 items-stretch">
        {Object.entries(meta.rd_document_types).map(([type, label]) => (
          <Metric key={type} label={SHORT_NAMES[type] || label} value={current.records?.[type] ?? 0}>
            <Button
              size="sm"
              variant="outline"
              disabled={busy}
              aria-label={`下载${label}模板`}
              onClick={() => onDownload(type)}
            >
              下载模板
            </Button>
          </Metric>
        ))}
        <Metric
          label="合规红灯"
          value={alerts}
          danger={alerts > 0}
          footer={
            <Button
              size="sm"
              variant="outline"
              className="pointer-events-none opacity-90"
              tabIndex={-1}
              aria-hidden="true"
            >
              {alerts > 0 ? `查看红灯 · ${alerts}` : "0 条异常"}
            </Button>
          }
        />
      </div>
    </>
  );
}

function ConnectionStatus({ connector }) {
  const text = connector
    ? `${connector.connector_code} · ${MODES[connector.connection_mode]}${connector.enabled ? "" : " · 已停用"}`
    : "未配置连接器，可直接导入";
  return (
    <div className="flex flex-wrap items-center gap-2 text-sm text-foreground">
      <Badge variant="info">{RDM_TYPE}</Badge>
      <Badge variant={connector?.enabled ? "success" : "secondary"}>{text}</Badge>
      <span>数据清洗入库时自动核查合规红灯，真实数据与红灯进入 IPO 底稿包的研发循环。</span>
    </div>
  );
}

function useRdmConnectors(run, onChanged) {
  const [configuring, setConfiguring] = useState(false);
  const fetcher = useCallback(() => erpConnectorApi.listConnectors(), []);
  const { data, error, reload } = useRemote(fetcher, { items: [] });
  const connectors = (data.items || []).filter((c) => c.connector_type === RDM_TYPE);
  const connector = connectors[0];

  const save = async (form) => {
    let saved = false;
    await run(async () => {
      if (connector) await erpConnectorApi.updateConnector(connector.id, form);
      else await erpConnectorApi.createConnector(form);
      saved = true;
      toast.success("连接器已保存");
      setConfiguring(false);
      reload();
      onChanged();
    });
    return saved;
  };
  const test = () =>
    run(async () => {
      const result = payload(await erpConnectorApi.testConnector(connector.id));
      if (result.ok) toast.success(result.message);
      else toast.error(result.message);
    });
  return { connectors, connector, error, configuring, setConfiguring, save, test };
}

export default function RdmTab({ meta, canWrite, canSync, onChanged, onViewBatch }) {
  const [chosenScope, setScope] = useState("");
  const [version, setVersion] = useState(0);
  const [message, setMessage] = useState("");
  const { busy, run } = useAction();
  const link = useRdmConnectors(run, onChanged);
  const fetchOverview = useCallback(() => erpConnectorApi.getRdmOverview(), []);
  const overview = useRemote(fetchOverview, {}, version);

  const { live, sample } = overview.data;
  const scope = chosenScope || (!total(live?.records) && total(sample?.records) ? "sample" : "live");

  const refresh = (nextScope, text = "") => {
    setScope(nextScope);
    setMessage(text);
    setVersion((v) => v + 1);
    onChanged();
  };
  const simulate = () =>
    run(async () => {
      const { batches = [] } = payload(await erpConnectorApi.simulateRdm());
      refresh("sample", simulationText(batches));
    });
  const download = (type) =>
    run(async () => {
      const res = await erpConnectorApi.getTemplate({ connector_type: RDM_TYPE, document_type: type });
      const blob = new Blob(["\ufeff", payload(res).csv || ""], { type: "text/csv;charset=utf-8" });
      downloadBlob(blob, `${RDM_TYPE}_${type}.csv`);
    });

  return (
    <div className="space-y-6">
      <Section
        title="飞书研发工作台（RDM）"
        actions={
          <>
            {canWrite && link.connector && (
              <Button size="sm" variant="ghost" disabled={busy} onClick={link.test}>测试连接</Button>
            )}
            {canWrite && (
              <Button size="sm" variant="outline" onClick={() => link.setConfiguring(!link.configuring)}>
                {link.connector ? "编辑连接配置" : "配置连接器"}
              </Button>
            )}
            {canSync && (
              <Button size="sm" disabled={busy} onClick={simulate}>示例数据一键模拟同步</Button>
            )}
          </>
        }
      >
        <ConnectionStatus connector={link.connector} />
        <Notice>{overview.error || link.error}</Notice>
        <Notice variant="success">{message}</Notice>
        <Overview
          meta={meta}
          scope={scope}
          current={overview.data[scope] || {}}
          busy={busy}
          onScope={setScope}
          onDownload={download}
        />
        <IntegrationHelp />
      </Section>
      {link.configuring && (
        <ConnectorForm
          editing={link.connector}
          defaults={DEFAULTS}
          types={RDM_ONLY}
          busy={busy}
          onSubmit={link.save}
          onCancel={() => link.setConfiguring(false)}
        />
      )}
      {canSync && (
        <ImportPanel
          rdmOnly
          meta={meta}
          connectors={link.connectors}
          onChanged={(batch) => refresh(isSample(batch) ? "sample" : "live")}
          onViewBatch={onViewBatch}
        />
      )}
      <AlertsPanel key={scope} meta={meta} sample={scope === "sample"} version={version} onViewBatch={onViewBatch} />
      <BatchesTab
        meta={meta}
        canSync={canSync}
        connectorType={RDM_TYPE}
        version={version}
        onChanged={() => refresh(chosenScope)}
      />
    </div>
  );
}
