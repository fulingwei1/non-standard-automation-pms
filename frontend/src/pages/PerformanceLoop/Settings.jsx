import { useEffect, useState } from "react";
import { PageHeader } from "../../components/layout";
import {
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Label,
  Switch,
  toast,
} from "../../components/ui";
import { usePermission } from "../../hooks/usePermission";
import { performanceLoopApi } from "../../services/api/performanceLoop";
import { errText } from "./helpers";

const DEFAULT_SETTINGS = {
  enabled: false,
  goal_alignment_enabled: false,
  coaching_enabled: false,
  forced_distribution_enabled: false,
  interview_pip_enabled: false,
};

const TOGGLES = [
  { key: "enabled", label: "启用绩效闭环", hint: "总开关，关闭后子功能页签不展示" },
  { key: "goal_alignment_enabled", label: "目标对齐与信心指数", hint: "目标承接关系与信心评分" },
  { key: "coaching_enabled", label: "过程辅导 / Check-in", hint: "1:1 辅导与阶段跟进" },
  { key: "forced_distribution_enabled", label: "强制分布与校准", hint: "等级分布看板与校准会" },
  { key: "interview_pip_enabled", label: "绩效面谈与 PIP", hint: "面谈记录与改进计划" },
];

function ToggleRow({ item, checked, disabled, onChange }) {
  return (
    <div className="flex items-center justify-between gap-4 rounded-lg border border-white/10 px-4 py-3">
      <div>
        <Label className="text-sm text-white">{item.label}</Label>
        <p className="mt-1 text-xs text-slate-400">{item.hint}</p>
      </div>
      <Switch
        checked={checked}
        disabled={disabled}
        onCheckedChange={(value) => onChange(item.key, value)}
      />
    </div>
  );
}

export default function PerformanceLoopSettings() {
  const { hasPermission, isLoading: permLoading } = usePermission();
  const canConfig =
    hasPermission("performance:loop:config") || hasPermission("performance:manage");
  const [settings, setSettings] = useState(DEFAULT_SETTINGS);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (permLoading || !canConfig) {
      setLoading(false);
      return undefined;
    }
    let cancelled = false;
    performanceLoopApi
      .getSettings()
      .then((res) => {
        if (!cancelled) setSettings({ ...DEFAULT_SETTINGS, ...(res.data || {}) });
      })
      .catch((error) => {
        console.error("加载闭环设置失败:", error);
        toast.error(errText(error));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [permLoading, canConfig]);

  const handleToggle = (key, value) => {
    setSettings((prev) => ({ ...prev, [key]: Boolean(value) }));
  };

  const handleSave = async () => {
    setSaving(true);
    try {
      const payload = {
        enabled: settings.enabled,
        goal_alignment_enabled: settings.goal_alignment_enabled,
        coaching_enabled: settings.coaching_enabled,
        forced_distribution_enabled: settings.forced_distribution_enabled,
        interview_pip_enabled: settings.interview_pip_enabled,
      };
      const res = await performanceLoopApi.updateSettings(payload);
      const next = { ...DEFAULT_SETTINGS, ...(res.data || payload) };
      setSettings(next);
      window.dispatchEvent(
        new CustomEvent("performance-loop-settings-changed", { detail: next }),
      );
      toast.success("闭环设置已保存");
    } catch (error) {
      console.error("保存闭环设置失败:", error);
      toast.error(errText(error));
    } finally {
      setSaving(false);
    }
  };

  if (permLoading || loading) {
    return <p className="text-sm text-slate-400">正在加载闭环设置…</p>;
  }

  if (!canConfig) {
    return (
      <p className="text-sm text-slate-400">
        当前账号无绩效闭环配置权限。
      </p>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="绩效闭环设置"
        description="按租户启停目标对齐、辅导、强制分布与面谈 PIP"
        actions={
          <Button onClick={handleSave} disabled={saving}>
            {saving ? "保存中…" : "保存设置"}
          </Button>
        }
      />
      <Card hover={false}>
        <CardHeader>
          <CardTitle>模块开关</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          {TOGGLES.map((item) => (
            <ToggleRow
              key={item.key}
              item={item}
              checked={Boolean(settings[item.key])}
              disabled={item.key !== "enabled" && !settings.enabled}
              onChange={handleToggle}
            />
          ))}
        </CardContent>
      </Card>
    </div>
  );
}
