/**
 * 呆滞料优先领用轻量横幅：命中时高亮提示可省金额与候选数。
 */
export default function SlowMovingReuseBanner({
  candidates = [],
  onOpen,
  className = "",
}) {
  const list = Array.isArray(candidates) ? candidates : [];
  if (!list.length) return null;

  const savings = list.reduce(
    (sum, c) => sum + Number(c.estimated_savings || 0),
    0,
  );
  const money = savings.toLocaleString("zh-CN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });

  return (
    <div
      className={
        "flex flex-wrap items-center justify-between gap-3 rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-950 " +
        className
      }
      role="status"
    >
      <div>
        <strong>仓库已有可用呆滞料</strong>
        <span className="ml-2">
          {list.length} 条候选，预估可省 ¥{money}
        </span>
      </div>
      {onOpen ? (
        <button
          type="button"
          className="rounded bg-amber-800 px-3 py-1 text-xs font-medium text-white"
          onClick={onOpen}
        >
          查看并处理
        </button>
      ) : null}
    </div>
  );
}
