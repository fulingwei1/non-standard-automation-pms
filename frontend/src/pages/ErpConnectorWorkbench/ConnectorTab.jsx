import { useCallback, useState } from "react";
import { Badge, Button, FormField, toast } from "../../components/ui";
import { erpConnectorApi } from "../../services/api/erpConnector";
import { EMPTY_CONNECTOR, RDM_TYPE, fillForm, payload } from "./helpers";
import ImportPanel from "./ImportPanel";
import { DataTable, Notice, OptionSelect, Section } from "./shared";
import { useAction, useRemote } from "./useRemote";

export const MODES = { OFFLINE: "离线导入", ONLINE: "在线拉取" };
const ONLINE_FIELDS = [
  ["base_url", "API 地址", "https://erp.example.com"],
  ["username", "集成用户", "金蝶 / U9 登录用户"],
  ["app_key", "AppKey", "应用 ID"],
  ["app_secret", "AppSecret", "加密保存，不回显", "password"],
  ["access_token", "访问令牌", "可选，加密保存", "password"],
];

const RDM_ONLINE_FIELDS = [
  ["base_url", "API 地址", "https://rdm.example.com/api/export"],
  ["access_token", "访问令牌", "加密保存，不回显", "password"],
  ["app_key", "AppKey", "可选"],
  ["app_secret", "AppSecret", "可选，加密保存", "password"],
];

export function ConnectorForm({ editing, types, busy, onSubmit, onCancel, defaults = EMPTY_CONNECTOR }) {
  const [form, setForm] = useState(() =>
    editing
      ? { ...fillForm(EMPTY_CONNECTOR, editing), app_secret: "", access_token: "" }
      : defaults
  );
  const onlineFields = form.connector_type === RDM_TYPE ? RDM_ONLINE_FIELDS : ONLINE_FIELDS;
  const bind = (key) => ({
    name: `connector-${key}`,
    value: form[key],
    onChange: (e) => setForm({ ...form, [key]: e.target.value }),
  });
  const submit = async (e) => {
    e.preventDefault();
    if (await onSubmit(form)) setForm(defaults);
  };

  return (
    <Section title={editing ? `编辑连接器 ${editing.connector_code}` : "新建连接器"}>
      <form className="space-y-4" onSubmit={submit}>
        <div className="grid gap-4 md:grid-cols-3">
          <FormField label="连接器编码" required disabled={Boolean(editing)} {...bind("connector_code")} />
          <FormField label="连接器名称" required {...bind("connector_name")} />
          <OptionSelect label="ERP 类型" options={types} disabled={Boolean(editing)} {...bind("connector_type")} />
          <OptionSelect label="连接模式" options={MODES} {...bind("connection_mode")} />
          <FormField
            label="账套 / 组织编码"
            placeholder={form.connector_type === RDM_TYPE ? "可选，多套研发数据时用于区分" : "同时作为缺省主体编码"}
            {...bind("acct_id")}
          />
          {form.connection_mode === "ONLINE" &&
            onlineFields.map(([key, label, hint, type]) => (
              <FormField
                key={key}
                label={label}
                type={type || "text"}
                autoComplete={type ? "new-password" : "off"}
                required={key === "base_url"}
                placeholder={editing?.[`${key}_configured`] ? "已配置，留空保持不变" : hint}
                {...bind(key)}
              />
            ))}
        </div>
        <div className="flex gap-2">
          <Button type="submit" disabled={busy}>保存连接器</Button>
          {onCancel && <Button type="button" variant="ghost" onClick={onCancel}>取消</Button>}
        </div>
      </form>
    </Section>
  );
}

function TestResult({ row }) {
  if (row.last_test_ok == null) return <span className="text-muted-foreground">未测试</span>;
  return (
    <div title={row.last_test_message}>
      <Badge variant={row.last_test_ok ? "success" : "danger"}>
        {row.last_test_ok ? "可用" : "失败"}
      </Badge>
      {!row.last_test_ok && (
        <p className="mt-1 max-w-48 whitespace-normal text-xs text-muted-foreground">{row.last_test_message}</p>
      )}
    </div>
  );
}

export default function ConnectorTab({ meta, canWrite, canSync, onChanged, onViewBatch }) {
  const [editing, setEditing] = useState(null);
  const { busy, run } = useAction();
  const fetcher = useCallback(() => erpConnectorApi.listConnectors(), []);
  const { data, loading, error, reload } = useRemote(fetcher, { items: [] });
  const connectors = data.items || [];

  const save = async (form) => {
    let saved = false;
    await run(async () => {
      if (editing) {
        await erpConnectorApi.updateConnector(editing.id, form);
      } else {
        await erpConnectorApi.createConnector(form);
      }
      saved = true;
      toast.success("连接器已保存");
      setEditing(null);
      reload();
      onChanged();
    });
    return saved;
  };

  const act = (action) =>
    run(async () => {
      await action();
      reload();
      onChanged();
    });

  const test = (row) =>
    act(async () => {
      const result = payload(await erpConnectorApi.testConnector(row.id));
      if (result.ok) toast.success(result.message);
      else toast.error(result.message);
    });

  const remove = (row) => {
    if (!window.confirm(`确定删除连接器 ${row.connector_name}？历史批次会保留。`)) return;
    act(async () => {
      await erpConnectorApi.deleteConnector(row.id);
      if (editing?.id === row.id) setEditing(null);
      toast.success("连接器已删除");
    });
  };

  const columns = [
    { key: "connector_code", label: "编码" },
    { key: "connector_name", label: "名称" },
    { key: "connector_type", label: "类型", render: (r) => meta.connector_types[r.connector_type] },
    { key: "connection_mode", label: "模式", render: (r) => MODES[r.connection_mode] },
    { key: "app_secret", label: "密钥", render: (r) => r.app_secret || r.access_token || "-" },
    {
      key: "enabled",
      label: "状态",
      render: (r) => <Badge variant={r.enabled ? "success" : "secondary"}>{r.enabled ? "启用" : "停用"}</Badge>,
    },
    { key: "test", label: "连接测试", render: (r) => <TestResult row={r} /> },
  ];
  if (canWrite) {
    columns.push({
      key: "actions",
      label: "操作",
      render: (r) => (
        <div className="flex gap-1">
          <Button size="sm" variant="outline" disabled={busy} onClick={() => test(r)}>测试连接</Button>
          <Button size="sm" variant="ghost" onClick={() => setEditing(r)}>编辑</Button>
          <Button
            size="sm"
            variant="ghost"
            disabled={busy}
            onClick={() => act(() => erpConnectorApi.updateConnector(r.id, { enabled: !r.enabled }))}
          >
            {r.enabled ? "停用" : "启用"}
          </Button>
          <Button size="sm" variant="ghost" disabled={busy} onClick={() => remove(r)}>删除</Button>
        </div>
      ),
    });
  }

  return (
    <div className="space-y-6">
      {canSync && (
        <ImportPanel meta={meta} connectors={connectors} onChanged={onChanged} onViewBatch={onViewBatch} />
      )}
      <Section title="已配置连接器">
        <Notice>{error}</Notice>
        <DataTable columns={columns} rows={connectors} loading={loading} empty="暂无连接器配置" />
      </Section>
      {canWrite && (
        <ConnectorForm
          key={editing?.id || "new"}
          editing={editing}
          types={meta.connector_types}
          busy={busy}
          onSubmit={save}
          onCancel={editing ? () => setEditing(null) : undefined}
        />
      )}
    </div>
  );
}
