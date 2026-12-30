import {
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Input,
} from "../../components/ui";
import { SimpleTable } from "./shared";

export default function ConnectorTab({
  canWrite,
  canSync,
  busy,
  connectors,
  connectorForm,
  setConnectorForm,
  importForm,
  setImportForm,
  connectorTypes,
  documentTypes,
  onCreateConnector,
  onTestConnector,
  onImport,
}) {
  return (
    <div className="space-y-4">
      {canWrite && (
        <Card hover={false}>
          <CardHeader>
            <CardTitle className="text-base">新建连接器</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-3 md:grid-cols-3">
            <Input
              placeholder="编码"
              value={connectorForm.connector_code}
              onChange={(e) =>
                setConnectorForm({ ...connectorForm, connector_code: e.target.value })
              }
            />
            <Input
              placeholder="名称"
              value={connectorForm.connector_name}
              onChange={(e) =>
                setConnectorForm({ ...connectorForm, connector_name: e.target.value })
              }
            />
            <select
              className="rounded border border-white/10 bg-transparent px-3 py-2 text-sm"
              value={connectorForm.connector_type}
              onChange={(e) =>
                setConnectorForm({ ...connectorForm, connector_type: e.target.value })
              }
            >
              {connectorTypes.map(([k, v]) => (
                <option key={k} value={k}>{v}</option>
              ))}
            </select>
            <Input
              placeholder="Base URL（在线可选）"
              value={connectorForm.base_url}
              onChange={(e) =>
                setConnectorForm({ ...connectorForm, base_url: e.target.value })
              }
            />
            <Input
              placeholder="AppKey"
              value={connectorForm.app_key}
              onChange={(e) =>
                setConnectorForm({ ...connectorForm, app_key: e.target.value })
              }
            />
            <Input
              placeholder="AppSecret（不回显）"
              type="password"
              value={connectorForm.app_secret}
              onChange={(e) =>
                setConnectorForm({ ...connectorForm, app_secret: e.target.value })
              }
            />
            <Button onClick={onCreateConnector} disabled={busy}>
              保存连接器
            </Button>
          </CardContent>
        </Card>
      )}

      <Card hover={false}>
        <CardHeader>
          <CardTitle className="text-base">已配置连接器</CardTitle>
        </CardHeader>
        <CardContent>
          <SimpleTable
            columns={[
              { key: "connector_code", label: "编码" },
              { key: "connector_name", label: "名称" },
              { key: "connector_type", label: "类型" },
              { key: "connection_mode", label: "模式" },
              {
                key: "app_secret",
                label: "Secret",
                render: (r) => r.app_secret || (r.app_secret_configured ? "****" : "-"),
              },
              {
                key: "actions",
                label: "操作",
                render: (r) =>
                  canWrite ? (
                    <Button size="sm" onClick={() => onTestConnector(r.id)}>
                      测试连接
                    </Button>
                  ) : null,
              },
            ]}
            rows={connectors}
            empty="暂无连接器配置"
          />
        </CardContent>
      </Card>

      {canSync && (
        <Card hover={false}>
          <CardHeader>
            <CardTitle className="text-base">手动导入 / 内置模板清洗</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="grid gap-3 md:grid-cols-3">
              <select
                className="rounded border border-white/10 bg-transparent px-3 py-2 text-sm"
                value={importForm.connector_type}
                onChange={(e) =>
                  setImportForm({ ...importForm, connector_type: e.target.value })
                }
              >
                {connectorTypes.map(([k, v]) => (
                  <option key={k} value={k}>{v}</option>
                ))}
              </select>
              <select
                className="rounded border border-white/10 bg-transparent px-3 py-2 text-sm"
                value={importForm.document_type}
                onChange={(e) =>
                  setImportForm({ ...importForm, document_type: e.target.value })
                }
              >
                {documentTypes.map(([k, v]) => (
                  <option key={k} value={k}>{v}</option>
                ))}
              </select>
              <Input
                placeholder="会计期间 YYYY-MM（可选）"
                value={importForm.accounting_period}
                onChange={(e) =>
                  setImportForm({ ...importForm, accounting_period: e.target.value })
                }
              />
            </div>
            <textarea
              className="w-full min-h-[120px] rounded border border-white/10 bg-transparent p-3 text-sm"
              placeholder="粘贴 CSV 或 JSON；留空则使用内置标准模板"
              value={importForm.payload_text}
              onChange={(e) =>
                setImportForm({
                  ...importForm,
                  payload_text: e.target.value,
                  use_builtin_template: !e.target.value,
                })
              }
            />
            <Button onClick={onImport} disabled={busy}>
              运行清洗流水线
            </Button>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
