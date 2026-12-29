import { Link } from "react-router-dom";
import { ExternalLink } from "lucide-react";
import { Badge, Card, CardContent, Button } from "../../components/ui";
import { cn } from "../../lib/utils";

export function unwrapData(response) {
  return response?.data?.data ?? response?.data ?? null;
}

export function formatPct(value) {
  if (value == null || value === "") return "—";
  return `${Number(value).toFixed(1)}%`;
}

export function formatMoney(value) {
  if (value == null || value === "") return "—";
  return `¥${Number(value).toLocaleString("zh-CN", { maximumFractionDigits: 0 })}`;
}

export function HealthBadge({ health }) {
  const meta = {
    H1: { label: "正常", className: "bg-emerald-500/20 text-emerald-300 border-emerald-500/30" },
    H2: { label: "有风险", className: "bg-amber-500/20 text-amber-300 border-amber-500/30" },
    H3: { label: "阻塞", className: "bg-rose-500/20 text-rose-300 border-rose-500/30" },
    H4: { label: "已完结", className: "bg-slate-500/20 text-slate-300 border-slate-500/30" },
  }[health] || { label: health || "—", className: "bg-slate-500/20 text-slate-300" };

  return (
    <Badge className={cn("border", meta.className)}>{meta.label}</Badge>
  );
}

export function TrafficBadge({ light }) {
  const key = String(light || "").toUpperCase();
  const meta = {
    GREEN: { label: "绿灯", className: "bg-emerald-500/20 text-emerald-300" },
    YELLOW: { label: "黄灯", className: "bg-amber-500/20 text-amber-300" },
    RED: { label: "红灯", className: "bg-rose-500/20 text-rose-300" },
  }[key] || { label: light || "—", className: "bg-slate-500/20 text-slate-300" };

  return <Badge className={meta.className}>{meta.label}</Badge>;
}

export function MetricCard({ label, value, hint, tone = "default", action }) {
  const tones = {
    default: "border-white/10",
    green: "border-emerald-500/30",
    yellow: "border-amber-500/30",
    red: "border-rose-500/30",
    blue: "border-sky-500/30",
  };

  return (
    <Card className={cn("border", tones[tone] || tones.default)} hover={false}>
      <CardContent className="p-4">
        <div className="text-sm text-slate-400">{label}</div>
        <div className="mt-2 text-2xl font-semibold tracking-tight text-slate-100">
          {value}
        </div>
        {hint ? <div className="mt-1 text-xs text-slate-500">{hint}</div> : null}
        {action ? <div className="mt-3">{action}</div> : null}
      </CardContent>
    </Card>
  );
}

export function ShortcutLink({ to, children }) {
  if (!to) return null;
  return (
    <Button asChild variant="outline" size="sm" className="gap-1">
      <Link to={to}>
        {children}
        <ExternalLink className="h-3.5 w-3.5" />
      </Link>
    </Button>
  );
}

export function EmptyHint({ children }) {
  return (
    <div className="rounded-xl border border-dashed border-white/10 px-4 py-8 text-center text-sm text-slate-500">
      {children}
    </div>
  );
}
