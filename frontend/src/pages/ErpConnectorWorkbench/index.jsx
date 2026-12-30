import { useEffect, useState } from "react";
import { PageHeader } from "../../components/layout";
import {
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
  toast,
} from "../../components/ui";
import { usePermission } from "../../hooks/usePermission";
import { erpConnectorApi } from "../../services/api/erpConnector";
import BatchesTab from "./BatchesTab";
import ConnectorTab from "./ConnectorTab";
import {
  EMPTY_CONNECTOR,
  EMPTY_MAPPING,
  downloadBlob,
  errText,
  payload,
} from "./helpers";
import MappingsTab from "./MappingsTab";
import { SummaryCards } from "./shared";

export default function ErpConnectorWorkbench() {
  const { hasPermission, isLoading: permLoading } = usePermission();
  const canRead = hasPermission("finance:erp_connector:read");
  const canWrite = hasPermission("finance:erp_connector:write");
  const canSync = hasPermission("finance:erp_connector:sync");

  const [summary, setSummary] = useState({});
  const [meta, setMeta] = useState({});
  const [connectors, setConnectors] = useState([]);
  const [batches, setBatches] = useState([]);
  const [mappings, setMappings] = useState([]);
  const [unmapped, setUnmapped] = useState(null);
  const [selectedBatch, setSelectedBatch] = useState(null);
  const [errors, setErrors] = useState([]);
  const [connectorForm, setConnectorForm] = useState(EMPTY_CONNECTOR);
  const [mappingForm, setMappingForm] = useState(EMPTY_MAPPING);
  const [importForm, setImportForm] = useState({
    connector_type: "GENERIC_CSV",
    document_type: "VOUCHER",
    connector_id: "",
    accounting_period: "",
    use_builtin_template: true,
    payload_text: "",
  });
  const [mappingFilter, setMappingFilter] = useState({
    mapping_type: "",
    unmapped_only: false,
    keyword: "",
  });
  const [busy, setBusy] = useState(false);

  const reload = async () => {
    if (!canRead) return;
    try {
      const [dashRes, metaRes, connRes, batchRes, mapRes, unmapRes] =
        await Promise.all([
          erpConnectorApi.getDashboard(),
          erpConnectorApi.getMeta(),
          erpConnectorApi.listConnectors(),
          erpConnectorApi.listBatches({ page: 1, page_size: 50 }),
          erpConnectorApi.listMappings({
            page: 1,
            page_size: 50,
            mapping_type: mappingFilter.mapping_type || undefined,
            unmapped_only: mappingFilter.unmapped_only || undefined,
            keyword: mappingFilter.keyword || undefined,
          }),
          erpConnectorApi.unmappedSummary(),
        ]);
      setSummary(payload(dashRes));
      setMeta(payload(metaRes));
      setConnectors(payload(connRes).items || []);
      setBatches(payload(batchRes).items || []);
      setMappings(payload(mapRes).items || []);
      setUnmapped(payload(unmapRes));
    } catch (e) {
      toast.error(errText(e));
    }
  };

  useEffect(() => {
    if (!permLoading) reload();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [permLoading, canRead]);

  const loadBatchErrors = async (batch) => {
    setSelectedBatch(batch);
    try {
      const res = await erpConnectorApi.listBatchErrors(batch.id, {
        page: 1,
        page_size: 200,
      });
      setErrors(payload(res).items || []);
    } catch (e) {
      toast.error(errText(e));
    }
  };

  const handleCreateConnector = async () => {
    if (!canWrite) return;
    setBusy(true);
    try {
      await erpConnectorApi.createConnector(connectorForm);
      toast.success("连接器已创建");
      setConnectorForm(EMPTY_CONNECTOR);
      await reload();
    } catch (e) {
      toast.error(errText(e));
    } finally {
      setBusy(false);
    }
  };

  const handleTestConnector = async (id) => {
    if (!canWrite) return;
    try {
      const res = await erpConnectorApi.testConnector(id);
      const data = payload(res);
      toast.success(
        data.ok ? `连通成功：${data.message}` : `连通失败：${data.message}`
      );
      await reload();
    } catch (e) {
      toast.error(errText(e));
    }
  };

  const handleImport = async () => {
    if (!canSync) return;
    setBusy(true);
    try {
      const body = {
        connector_type: importForm.connector_type,
        document_type: importForm.document_type,
        connector_id: importForm.connector_id
          ? Number(importForm.connector_id)
          : undefined,
        accounting_period: importForm.accounting_period || undefined,
        use_builtin_template: Boolean(importForm.use_builtin_template),
        payload_text: importForm.payload_text || undefined,
        source_mode: importForm.payload_text ? "MANUAL_IMPORT" : "ONLINE_PULL",
      };
      const res = await erpConnectorApi.syncImport(body);
      const data = payload(res);
      toast.success(
        `批次 ${data.batch_no}：通过 ${data.cleaned_count} / 拦截 ${data.error_count}`
      );
      await reload();
    } catch (e) {
      toast.error(errText(e));
    } finally {
      setBusy(false);
    }
  };

  const handleExportErrors = async () => {
    if (!selectedBatch) return;
    try {
      const res = await erpConnectorApi.exportBatchErrors(selectedBatch.id);
      const blob = res?.data instanceof Blob ? res.data : new Blob([res]);
      downloadBlob(blob, `erp_cleaning_errors_${selectedBatch.id}.csv`);
    } catch (e) {
      toast.error(errText(e));
    }
  };

  const handleRerun = async () => {
    if (!canSync || !selectedBatch) return;
    setBusy(true);
    try {
      const res = await erpConnectorApi.rerunBatch(selectedBatch.id);
      const data = payload(res);
      toast.success(`重跑完成：${data.batch_no}`);
      await reload();
      setSelectedBatch(null);
      setErrors([]);
    } catch (e) {
      toast.error(errText(e));
    } finally {
      setBusy(false);
    }
  };

  const handleUpsertMapping = async () => {
    if (!canWrite) return;
    setBusy(true);
    try {
      await erpConnectorApi.upsertMapping(mappingForm);
      toast.success("映射已保存");
      setMappingForm(EMPTY_MAPPING);
      await reload();
    } catch (e) {
      toast.error(errText(e));
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteMapping = async (id) => {
    if (!canWrite) return;
    try {
      await erpConnectorApi.deleteMapping(id);
      toast.success("已删除");
      await reload();
    } catch (e) {
      toast.error(errText(e));
    }
  };

  if (permLoading) {
    return <div className="p-6 text-slate-400">Loading permissions...</div>;
  }
  if (!canRead) {
    return <div className="p-6 text-slate-400">No permission</div>;
  }

  const connectorTypes = Object.entries(
    meta.connector_types || {
      KINGDEE_CLOUD: "金蝶云星空",
      YONYOU_U9: "用友 U9",
      YONYOU_NC: "用友 NC",
      GENERIC_CSV: "通用 CSV/JSON",
    }
  );
  const documentTypes = Object.entries(
    meta.document_types || {
      VOUCHER: "财务凭证",
      INVENTORY_MOVEMENT: "存货流水",
      SALES_INVOICE: "销售发票",
      BANK_RECEIPT: "银行回单",
    }
  );
  const mappingTypes = Object.entries(
    meta.mapping_types || {
      ACCOUNT_SUBJECT: "会计科目",
      CUSTOMER: "客户",
      SUPPLIER: "供应商",
      MATERIAL: "物料",
      PROJECT: "项目",
    }
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title="ERP 数据接口与清洗"
        description="金蝶云星空 / 用友 U9·NC 只读适配器与脏数据拦截流水线"
      />
      <SummaryCards summary={summary} />

      <Tabs defaultValue="connectors">
        <TabsList>
          <TabsTrigger value="connectors">连接器与导入</TabsTrigger>
          <TabsTrigger value="batches">同步清洗批次</TabsTrigger>
          <TabsTrigger value="mappings">科目与主数据映射</TabsTrigger>
        </TabsList>

        <TabsContent value="connectors">
          <ConnectorTab
            canWrite={canWrite}
            canSync={canSync}
            busy={busy}
            connectors={connectors}
            connectorForm={connectorForm}
            setConnectorForm={setConnectorForm}
            importForm={importForm}
            setImportForm={setImportForm}
            connectorTypes={connectorTypes}
            documentTypes={documentTypes}
            onCreateConnector={handleCreateConnector}
            onTestConnector={handleTestConnector}
            onImport={handleImport}
          />
        </TabsContent>

        <TabsContent value="batches">
          <BatchesTab
            canSync={canSync}
            busy={busy}
            batches={batches}
            selectedBatch={selectedBatch}
            errors={errors}
            onSelectBatch={loadBatchErrors}
            onExportErrors={handleExportErrors}
            onRerun={handleRerun}
          />
        </TabsContent>

        <TabsContent value="mappings">
          <MappingsTab
            canWrite={canWrite}
            busy={busy}
            mappings={mappings}
            unmapped={unmapped}
            mappingForm={mappingForm}
            setMappingForm={setMappingForm}
            mappingFilter={mappingFilter}
            setMappingFilter={setMappingFilter}
            mappingTypes={mappingTypes}
            onReload={reload}
            onUpsertMapping={handleUpsertMapping}
            onDeleteMapping={handleDeleteMapping}
          />
        </TabsContent>
      </Tabs>
    </div>
  );
}
