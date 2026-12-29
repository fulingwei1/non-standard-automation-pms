import { runEvaluate, runExport } from "./boardApi";

export function useBoardMutations({
  periodType,
  periodKey,
  setError,
  setEvaluating,
  setExporting,
  setLeaderboard,
}) {
  const handleEvaluate = async () => {
    setEvaluating(true);
    setError("");
    try {
      await runEvaluate(periodType, periodKey, setLeaderboard);
    } catch (evalError) {
      console.error("计算供应商绩效失败:", evalError);
      setError("绩效评分失败，请稍后重试。");
    } finally {
      setEvaluating(false);
    }
  };

  const handleExport = async () => {
    setExporting(true);
    setError("");
    try {
      await runExport(periodType, periodKey);
    } catch (exportError) {
      console.error("导出 IPO 尽调 CSV 失败:", exportError);
      setError("CSV 导出失败，请稍后重试。");
    } finally {
      setExporting(false);
    }
  };

  return { handleEvaluate, handleExport };
}
