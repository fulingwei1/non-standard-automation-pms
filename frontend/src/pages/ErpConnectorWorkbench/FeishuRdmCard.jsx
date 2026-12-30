import { useMemo, useState } from "react";
import { Badge, Button, toast } from "../../components/ui";
import { erpConnectorApi } from "../../services/api/erpConnector";
import {
  RD_ENTITY_TYPES,
  batchSummary,
  downloadBlob,
  payload,
} from "./helpers";
import { Notice, Section } from "./shared";
import { useAction } from "./useRemote";

/**
 * 飞书研发工作台（RDM）接入卡片：模板下载、四类实体一键样例同步、合规红灯摘要。
 */
export default function FeishuRdmCard({ meta, canSync, canWrite, onChanged, onViewBatch }) {
  const [lastBatches, setLastBatches] = useState([]);
  const [alerts, setAlerts] = useState([]);
  const { busy, run } = useAction();
  const rdLabels = meta.rd_document_types || {};

  const entityOptions = useMemo(
    () => RD_ENTITY_TYPES.map((key) => ({ key, label: rdLabels[key] || meta.document_types?.[key] || key })),
    [meta.document_types, rdLabels]
  );

  const downloadTemplate = (documentType) =>
    run(async () => {
      const res = await erpConnectorApi.getTemplate({
        connector_type: "FEISHU_RDM",
        document_type: documentType,
      });
      const csv = payload(res).csv || "";
      downloadBlob(
        new Blob(["\ufeff", csv], { type: "text/csv;charset=utf-8" }),
        `FEISHU_RDM_${documentType}.csv`
      );
      toast.success("已下载模板");
    });

  const simulateAll = () =>
    run(async () => {
      const batches = [];
      for (const documentType of RD_ENTITY_TYPES) {
        const batch = payload(
          await erpConnectorApi.syncImport({
            connector_type: "FEISHU_RDM",
            document_type: documentType,
            use_builtin_template: true,
            source_mode: "MANUAL_IMPORT",
            accounting_period: "2026-01",
            default_entity_code: "ORG01",
          })
        );
        batches.push(batch);
      }
      setLastBatches(batches);
      const alertRes = payload(await erpConnectorApi.listRdComplianceAlerts());
      setAlerts(alertRes.items || []);
      toast.success(`已模拟同步 ${batches.length} 类研发实体`);
      onChanged?.();
    });

  const ensureConnector = () =>
    run(async () => {
      const list = payload(await erpConnectorApi.listConnectors());
      const exists = (list.items || []).some((c) => c.connector_type === "FEISHU_RDM");
      if (exists) {
        toast.success("已存在飞书 RDM 连接器");
        return;
      }
      await erpConnectorApi.createConnector({
        connector_code: "FEISHU_RDM_DEFAULT",
        connector_name: "飞书研发工作台（RDM）",
        connector_type: "FEISHU_RDM",
        connection_mode: "OFFLINE",
        enabled: true,
        acct_id: "ORG01",
      });
      toast.success("已创建飞书 RDM 连接器");
      onChanged?.();
    });

  return (
    <Section title="飞书研发工作台（RDM）">
      <div className="rounded-lg border border-slate-200 bg-slate-50/80 p-4 space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="space-y-1">
            <div className="flex items-center gap-2">
              <Badge variant="info">FEISHU_RDM</Badge>
              <span className="text-sm text-slate-600">
                立项 / 日工时 / 五路处置 / 费用凭证 → 清洗台账 → IPO 研发循环底稿
              </span>
            </div>
            <p className="text-xs text-slate-500">
              支持 JSON/CSV 批量导入与在线 Webhook/API 拉取；清洗后自动跑工时超考勤、自审、领料闭环、样机冲减、无立项归集等红灯规则。
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            {canWrite && (
              <Button size="sm" variant="outline" disabled={busy} onClick={ensureConnector}>
                一键配置连接器
              </Button>
            )}
            {canSync && (
              <Button size="sm" disabled={busy} onClick={simulateAll}>
                示例数据一键模拟同步
              </Button>
            )}
          </div>
        </div>

        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
          {entityOptions.map((item) => (
            <div
              key={item.key}
              className="flex items-center justify-between gap-2 rounded-md border border-slate-200 bg-white px-3 py-2"
            >
              <span className="text-xs text-slate-700">{item.label}</span>
              <Button size="sm" variant="ghost" disabled={busy} onClick={() => downloadTemplate(item.key)}>
                模板
              </Button>
            </div>
          ))}
        </div>

        {lastBatches.length > 0 && (
          <Notice variant="success">
            <div className="space-y-1">
              {lastBatches.map((batch, idx) => (
                <div key={`${batch.document_type}-${batch.id}-${idx}`} className="flex flex-wrap items-center gap-2 text-sm">
                  <span>{batch.document_type}: {batchSummary(batch)}</span>
                  <Button size="sm" variant="link" onClick={() => onViewBatch?.(batch.id)}>
                    查看批次
                  </Button>
                </div>
              ))}
            </div>
          </Notice>
        )}

        {alerts.length > 0 && (
          <div className="space-y-2">
            <p className="text-sm font-medium text-slate-700">研发合规红灯（最近）</p>
            <ul className="space-y-1 text-xs text-slate-600">
              {alerts.slice(0, 5).map((a) => (
                <li key={a.id}>
                  <Badge variant="danger" className="mr-2">{a.alert_label || a.alert_code}</Badge>
                  {a.message}
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </Section>
  );
}
