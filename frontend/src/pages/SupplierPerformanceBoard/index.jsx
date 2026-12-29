import { PageHeader } from "../../components/layout";
import { Card, CardContent } from "../../components/ui";
import BoardTabs from "./BoardTabs";
import PeriodBar from "./PeriodBar";
import { useSupplierPerformanceBoard } from "./useSupplierPerformanceBoard";

export default function SupplierPerformanceBoard() {
  const board = useSupplierPerformanceBoard();

  return (
    <div className="space-y-6 p-6">
      <PageHeader
        title="供应商绩效与IPO核查"
        description="交期质量红黑榜、资质到期提醒，以及 IPO 集中度与关联方核查"
      />
      <PeriodBar
        periodType={board.periodType}
        periodKey={board.periodKey}
        onPeriodTypeChange={board.handlePeriodTypeChange}
        onPeriodKeyChange={board.setPeriodKey}
        onRefresh={board.loadTab}
      />
      {board.error ? (
        <Card hover={false} className="border-rose-500/40">
          <CardContent className="py-4 text-rose-200">{board.error}</CardContent>
        </Card>
      ) : null}
      <BoardTabs
        tab={board.tab}
        onTabChange={board.setTab}
        loading={board.loading}
        leaderboard={board.leaderboard}
        alerts={board.alerts}
        concentration={board.concentration}
        related={board.related}
        anomalies={board.anomalies}
        evaluating={board.evaluating}
        exporting={board.exporting}
        onEvaluate={board.handleEvaluate}
        onExport={board.handleExport}
      />
    </div>
  );
}
