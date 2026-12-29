import { Button, Input } from "../../components/ui";

export default function PeriodBar({
  periodType,
  periodKey,
  onPeriodTypeChange,
  onPeriodKeyChange,
  onRefresh,
  extraActions,
}) {
  return (
    <div className="flex flex-wrap items-end gap-3">
      <label className="flex flex-col gap-1 text-sm text-slate-400">
        期间类型
        <select
          value={periodType}
          onChange={(event) => onPeriodTypeChange(event.target.value)}
          className="h-10 rounded-md border border-white/10 bg-surface-100 px-3 text-sm text-white"
        >
          <option value="MONTH">月度 MONTH</option>
          <option value="YEAR">年度 YEAR</option>
        </select>
      </label>
      <label className="flex flex-col gap-1 text-sm text-slate-400">
        期间 period_key
        <Input
          value={periodKey}
          onChange={(event) => onPeriodKeyChange(event.target.value)}
          placeholder={periodType === "YEAR" ? "YYYY" : "YYYY-MM"}
          className="w-40"
        />
      </label>
      <Button variant="secondary" onClick={onRefresh}>
        刷新
      </Button>
      {extraActions}
    </div>
  );
}
