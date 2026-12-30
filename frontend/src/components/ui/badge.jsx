import { cva } from "class-variance-authority";
import { cn } from "../../lib/utils";

const badgeVariants = cva(
  "inline-flex items-center rounded-[4px] px-2 py-0.5 text-xs font-medium transition-colors border-0",
  {
    variants: {
      variant: {
        default: "bg-[var(--status-info-bg)] text-[var(--status-info-fg)]",
        secondary:
          "bg-surface-200 text-muted-foreground",
        success:
          "bg-[var(--status-success-bg)] text-[var(--status-success-fg)]",
        warning:
          "bg-[var(--status-warning-bg)] text-[var(--status-warning-fg)]",
        danger:
          "bg-[var(--status-danger-bg)] text-[var(--status-danger-fg)]",
        destructive:
          "bg-[var(--status-danger-bg)] text-[var(--status-danger-fg)]",
        info: "bg-[var(--status-info-bg)] text-[var(--status-info-fg)]",
        outline: "bg-transparent text-muted-foreground border border-border",
      },
    },
    defaultVariants: {
      variant: "default",
    },
  },
);

function Badge({ className, variant, ...props }) {
  return (
    <span className={cn(badgeVariants({ variant }), className)} {...props} />
  );
}

// Health badge with dot indicator
function HealthBadge({ health, className }) {
  const config = {
    H1: { label: "正常", color: "emerald" },
    H2: { label: "风险", color: "amber" },
    H3: { label: "阻塞", color: "red" },
    H4: { label: "完结", color: "slate" },
  };

  const { label, color } = config[health] || config.H1;

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium",
        `bg-${color}-500/15 text-${color}-400 border border-${color}-500/30`,
        className,
      )}
    >
      <span className={`w-1.5 h-1.5 rounded-full bg-${color}-500`} />
      {health} {label}
    </span>
  );
}

// Stage badge
function StageBadge({ stage, className }) {
  return (
    <Badge variant="secondary" className={className}>
      {stage}
    </Badge>
  );
}

export { Badge, badgeVariants, HealthBadge, StageBadge };
