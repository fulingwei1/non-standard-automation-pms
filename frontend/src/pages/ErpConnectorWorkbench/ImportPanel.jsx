import { useState } from "react";
import { Button, FormField, FormSelect, toast } from "../../components/ui";
import { erpConnectorApi } from "../../services/api/erpConnector";
import {
  EMPTY_SOURCE,
  batchSummary,
  downloadBlob,
  hasSource,
  payload,
  sourceBody,
} from "./helpers";
import { Notice, OptionSelect, Section, SourceInput } from "./shared";
import { useAction } from "./useRemote";

const INITIAL = {
  connector_id: "",
  connector_type: "GENERIC_CSV",
  document_type: "VOUCHER",
  accounting_period: "",
  default_entity_code: "",
};

const TEMPLATE_KEYS = ["connector_id", "connector_type", "document_type"];

// 未改动的样例按样例批次入库，不占用真实单据的去重键
const importBody = (source) =>
  source.sample ? { use_builtin_template: true } : sourceBody(source);

export default function ImportPanel({ meta, connectors, onChanged, onViewBatch }) {
  const [form, setForm] = useState(INITIAL);
  const [source, setSource] = useState(EMPTY_SOURCE);
  const [result, setResult] = useState(null);
  const { busy, run } = useAction();

  const available = connectors.filter((c) => c.enabled);
  const selected = available.find((c) => String(c.id) === form.connector_id);
  const connectorType = selected?.connector_type || form.connector_type;
  const bind = (key) => ({
    name: `import-${key}`,
    value: form[key],
    onChange: (e) => {
      setForm({ ...form, [key]: e.target.value });
      // 切换模板后清掉未改动的旧样例
      if (source.sample && TEMPLATE_KEYS.includes(key)) {
        setSource(EMPTY_SOURCE);
      }
    },
  });

  const loadTemplate = (handle) =>
    run(async () => {
      const res = await erpConnectorApi.getTemplate({
        connector_type: connectorType,
        document_type: form.document_type,
      });
      handle(payload(res).csv || "");
    });

  const submit = (sourceMode) =>
    run(async () => {
      const body = {
        connector_type: connectorType,
        document_type: form.document_type,
        connector_id: selected?.id,
        accounting_period: form.accounting_period || undefined,
        default_entity_code: form.default_entity_code || undefined,
        source_mode: sourceMode,
        ...(sourceMode === "MANUAL_IMPORT" ? importBody(source) : {}),
      };
      const batch = payload(await erpConnectorApi.syncImport(body));
      setResult(batch);
      if (sourceMode === "MANUAL_IMPORT") setSource(EMPTY_SOURCE);
      toast.success(batchSummary(batch));
      onChanged();
    });

  return (
    <Section title="数据导入与清洗">
      <div className="grid gap-4 md:grid-cols-3">
        <FormSelect label="数据来源" {...bind("connector_id")}>
          <option value="">不关联连接器</option>
          {available.map((c) => (
            <option key={c.id} value={c.id}>{c.connector_name}</option>
          ))}
        </FormSelect>
        <OptionSelect
          label="模板类型"
          options={meta.connector_types}
          disabled={Boolean(selected)}
          {...bind("connector_type")}
          value={connectorType}
        />
        <OptionSelect label="单据类型" options={meta.document_types} {...bind("document_type")} />
        <FormField label="声明会计期间" type="month" {...bind("accounting_period")} />
        <FormField
          label="缺省主体编码"
          placeholder={selected?.acct_id || "数据中无主体列时使用"}
          {...bind("default_entity_code")}
        />
      </div>
      <SourceInput
        id="import-source"
        label="导入数据"
        placeholder="粘贴 CSV 或 JSON 数据，支持本系统导出的金蝶 / 用友 / 通用凭证格式"
        value={source}
        onChange={setSource}
      />
      <div className="flex flex-wrap gap-2">
        <Button disabled={busy || !hasSource(source)} onClick={() => submit("MANUAL_IMPORT")}>
          运行清洗流水线
        </Button>
        {selected?.connection_mode === "ONLINE" && (
          <Button variant="secondary" disabled={busy} onClick={() => submit("ONLINE_PULL")}>
            在线拉取并清洗
          </Button>
        )}
        <Button
          variant="outline"
          disabled={busy}
          onClick={() => loadTemplate((text) => setSource({ text, file: null, sample: true }))}
        >
          填入模板样例
        </Button>
        <Button
          variant="ghost"
          disabled={busy}
          onClick={() =>
            loadTemplate((text) =>
              downloadBlob(
                new Blob(["\ufeff", text], { type: "text/csv;charset=utf-8" }),
                `${connectorType}_${form.document_type}.csv`
              )
            )
          }
        >
          下载模板
        </Button>
      </div>
      {result && (
        <Notice variant={result.status === "SUCCESS" ? "success" : "warning"}>
          <span>{batchSummary(result)}</span>
          {result.status === "FAILED" && !result.total_count && <span>。{result.error_summary}</span>}
          <Button size="sm" variant="link" onClick={() => onViewBatch(result.id)}>查看批次明细</Button>
        </Notice>
      )}
    </Section>
  );
}
