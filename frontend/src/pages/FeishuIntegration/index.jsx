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
import { feishuIntegrationApi } from "../../services/api/feishuIntegration";

const DEFAULTS = {
  enabled: false,
  approval_todo_enabled: false,
  project_overdue_enabled: false,
  acceptance_payment_enabled: false,
  ipo_control_enabled: false,
  connection_mode: "webhook",
  webhook_url: "",
  webhook_secret: "",
  app_id: "",
  app_secret: "",
  default_receive_id: "",
  default_receive_id_type: "chat_id",
  link_base_url: "",
  webhook_url_configured: false,
  webhook_secret_configured: false,
  app_secret_configured: false,
};

const TOGGLES = [
  { key: "enabled", label: "启用飞书通知", hint: "总开关，默认关闭不影响存量租户" },
  { key: "approval_todo_enabled", label: "审批待办", hint: "待审批/催办卡片" },
  { key: "project_overdue_enabled", label: "项目超期预警", hint: "进度超期风险推送" },
  { key: "acceptance_payment_enabled", label: "终验/尾款催办", hint: "验收与回笼催办" },
  { key: "ipo_control_enabled", label: "IPO 内控拦截", hint: "硬门禁拦截提醒" },
];

function errText(e) {
  const v = e?.response?.data?.detail || e?.response?.data?.message;
  if (typeof v === "string") return v;
  return "请求失败";
}

function payload(res) {
  return res?.formatted ?? res?.data?.data ?? res?.data ?? {};
}

export default function FeishuIntegrationPage() {
  const { hasPermission, isLoading: permLoading } = usePermission();
  const canConfig = hasPermission("feishu:config");
  const [settings, setSettings] = useState(DEFAULTS);
  const [secretDraft, setSecretDraft] = useState({ webhook_secret: "", app_secret: "" });
  const [webhookDraft, setWebhookDraft] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [preview, setPreview] = useState(null);
  const [scenario, setScenario] = useState("approval_todo");

  useEffect(() => {
    if (permLoading || !canConfig) {
      setLoading(false);
      return undefined;
    }
    let cancelled = false;
    feishuIntegrationApi
      .getSettings()
      .then((res) => {
        if (cancelled) return;
        const data = { ...DEFAULTS, ...payload(res) };
        setSettings(data);
        setWebhookDraft("");
      })
      .catch((e) => toast.error(errText(e)))
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [permLoading, canConfig]);

  const handleSave = async () => {
    setSaving(true);
    try {
      const payload = {
        enabled: settings.enabled,
        approval_todo_enabled: settings.approval_todo_enabled,
        project_overdue_enabled: settings.project_overdue_enabled,
        acceptance_payment_enabled: settings.acceptance_payment_enabled,
        ipo_control_enabled: settings.ipo_control_enabled,
        connection_mode: settings.connection_mode,
        app_id: settings.app_id,
        default_receive_id: settings.default_receive_id,
        default_receive_id_type: settings.default_receive_id_type,
        link_base_url: settings.link_base_url,
      };
      if (webhookDraft) payload.webhook_url = webhookDraft;
      if (secretDraft.webhook_secret) payload.webhook_secret = secretDraft.webhook_secret;
      if (secretDraft.app_secret) payload.app_secret = secretDraft.app_secret;
      const res = await feishuIntegrationApi.updateSettings(payload);
      setSettings({ ...DEFAULTS, ...payload(res) });
      setSecretDraft({ webhook_secret: "", app_secret: "" });
      setWebhookDraft("");
      toast.success("飞书配置已保存");
    } catch (e) {
      toast.error(errText(e));
    } finally {
      setSaving(false);
    }
  };

  const handlePreview = async () => {
    try {
      const res = await feishuIntegrationApi.previewCard({
        scenario,
        context: { title: "卡片预览", content: "这是飞书交互卡片预览内容。" },
      });
      const data = payload(res);
      setPreview(data.payload || data);
      toast.success("已生成卡片预览");
    } catch (e) {
      toast.error(errText(e));
    }
  };

  const handleTest = async (dryRun) => {
    try {
      const res = await feishuIntegrationApi.testSend({
        scenario,
        dry_run: dryRun,
        force: true,
        context: { title: "飞书测试", content: dryRun ? "dry_run 预览" : "真实测试发送" },
      });
      const data = payload(res);
      setPreview(data.payload || data);
      toast.success(dryRun ? "dry_run 完成（未发外网）" : "测试发送已触发");
    } catch (e) {
      toast.error(errText(e));
    }
  };

  if (permLoading || loading) {
    return <div className="p-6 text-sm text-muted-foreground">加载中…</div>;
  }
  if (!canConfig) {
    return <div className="p-6 text-sm text-muted-foreground">无飞书配置权限</div>;
  }

  return (
    <div className="space-y-6 p-6">
      <PageHeader
        title="飞书消息通知"
        description="按租户启停飞书推送；Webhook Secret 列表接口仅返回脱敏掩码"
      />

      <Card>
        <CardHeader>
          <CardTitle>场景开关</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          {TOGGLES.map((item) => (
            <div
              key={item.key}
              className="flex items-center justify-between gap-4 rounded-lg border px-4 py-3"
            >
              <div>
                <Label>{item.label}</Label>
                <p className="mt-1 text-xs text-muted-foreground">{item.hint}</p>
              </div>
              <Switch
                checked={Boolean(settings[item.key])}
                onCheckedChange={(v) =>
                  setSettings((prev) => ({ ...prev, [item.key]: Boolean(v) }))
                }
              />
            </div>
          ))}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>连接配置</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 md:grid-cols-2">
          <div className="space-y-2">
            <Label>连接方式</Label>
            <select
              className="w-full rounded-md border px-3 py-2 text-sm"
              value={settings.connection_mode}
              onChange={(e) =>
                setSettings((prev) => ({ ...prev, connection_mode: e.target.value }))
              }
            >
              <option value="webhook">自定义机器人 Webhook</option>
              <option value="app">自建应用</option>
            </select>
          </div>
          <div className="space-y-2">
            <Label>业务跳转基址</Label>
            <Input
              value={settings.link_base_url || ""}
              onChange={(e) =>
                setSettings((prev) => ({ ...prev, link_base_url: e.target.value }))
              }
              placeholder="https://pms.example.com"
            />
          </div>
          {settings.connection_mode === "webhook" ? (
            <>
              <div className="space-y-2">
                <Label>
                  Webhook URL
                  {settings.webhook_url_configured ? `（当前 ${settings.webhook_url}）` : ""}
                </Label>
                <Input
                  value={webhookDraft}
                  onChange={(e) => setWebhookDraft(e.target.value)}
                  placeholder="留空表示不修改已有 URL"
                />
              </div>
              <div className="space-y-2">
                <Label>
                  加签 Secret
                  {settings.webhook_secret_configured
                    ? `（已配置 ${settings.webhook_secret}）`
                    : ""}
                </Label>
                <Input
                  type="password"
                  value={secretDraft.webhook_secret}
                  onChange={(e) =>
                    setSecretDraft((prev) => ({
                      ...prev,
                      webhook_secret: e.target.value,
                    }))
                  }
                  placeholder="留空不修改"
                />
              </div>
            </>
          ) : (
            <>
              <div className="space-y-2">
                <Label>App ID</Label>
                <Input
                  value={settings.app_id || ""}
                  onChange={(e) =>
                    setSettings((prev) => ({ ...prev, app_id: e.target.value }))
                  }
                />
              </div>
              <div className="space-y-2">
                <Label>
                  App Secret
                  {settings.app_secret_configured ? `（已配置 ${settings.app_secret}）` : ""}
                </Label>
                <Input
                  type="password"
                  value={secretDraft.app_secret}
                  onChange={(e) =>
                    setSecretDraft((prev) => ({ ...prev, app_secret: e.target.value }))
                  }
                  placeholder="留空不修改"
                />
              </div>
              <div className="space-y-2">
                <Label>默认接收 ID</Label>
                <Input
                  value={settings.default_receive_id || ""}
                  onChange={(e) =>
                    setSettings((prev) => ({
                      ...prev,
                      default_receive_id: e.target.value,
                    }))
                  }
                />
              </div>
            </>
          )}
          <div className="md:col-span-2 flex gap-2">
            <Button onClick={handleSave} disabled={saving}>
              {saving ? "保存中…" : "保存配置"}
            </Button>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>卡片预览与测试</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-2">
              <Label>场景</Label>
              <select
                className="rounded-md border px-3 py-2 text-sm"
                value={scenario}
                onChange={(e) => setScenario(e.target.value)}
              >
                <option value="approval_todo">审批待办</option>
                <option value="project_overdue">项目超期</option>
                <option value="acceptance_payment">终验/尾款</option>
                <option value="ipo_control">IPO 内控</option>
                <option value="test">测试</option>
              </select>
            </div>
            <Button variant="outline" onClick={handlePreview}>
              预览卡片
            </Button>
            <Button variant="outline" onClick={() => handleTest(true)}>
              dry_run 测试
            </Button>
            <Button onClick={() => handleTest(false)}>真实发送测试</Button>
          </div>
          {preview ? (
            <pre className="max-h-80 overflow-auto rounded-md bg-muted p-3 text-xs">
              {JSON.stringify(preview, null, 2)}
            </pre>
          ) : null}
        </CardContent>
      </Card>
    </div>
  );
}
