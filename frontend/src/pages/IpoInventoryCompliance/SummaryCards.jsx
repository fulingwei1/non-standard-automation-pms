export default function SummaryCards({ summary, loading }) {
  const cards = [
    {
      label: "发出商品余额",
      value: summary?.shipped_balance ?? "-",
    },
    {
      label: "超期未验收项数",
      value: summary?.overdue_count ?? "-",
      danger: Number(summary?.overdue_count || 0) > 0,
    },
    {
      label: "呆滞存货占比",
      value:
        summary?.stale_ratio != null
          ? `${(Number(summary.stale_ratio) * 100).toFixed(1)}%`
          : "-",
    },
    {
      label: "账实差异项数",
      value: summary?.variance_count ?? "-",
    },
    {
      label: "项目异常耗用红灯",
      value: summary?.consumption_alert_count ?? "-",
      danger: Number(summary?.consumption_alert_count || 0) > 0,
    },
  ];

  return (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
      {cards.map((card) => (
        <div
          key={card.label}
          className="rounded-lg border border-border bg-card px-4 py-3 shadow-sm"
        >
          <div className="text-xs text-muted-foreground">{card.label}</div>
          <div
            className={`mt-1 text-2xl font-semibold tabular-nums ${
              card.danger ? "text-red-600 dark:text-red-300" : "text-foreground"
            }`}
          >
            {loading ? "…" : card.value}
          </div>
        </div>
      ))}
    </div>
  );
}
