import { Button, Card, CardContent, CardHeader, CardTitle } from "../../components/ui";
import ScoreTable from "./ScoreTable";

export default function LeaderboardTab({ data, evaluating, onEvaluate }) {
  const summary = data?.summary || {};
  const redList = data?.red_list || [];
  const blackList = data?.black_list || [];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-4 text-sm text-slate-300">
          <span>合计 {summary.total ?? 0}</span>
          <span>A {summary.grade_a ?? 0}</span>
          <span>B {summary.grade_b ?? 0}</span>
          <span>C {summary.grade_c ?? 0}</span>
          <span>D {summary.grade_d ?? 0}</span>
        </div>
        <Button onClick={onEvaluate} disabled={evaluating}>
          {evaluating ? "评分中..." : "计算本期绩效"}
        </Button>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card hover={false}>
          <CardHeader>
            <CardTitle className="text-emerald-300">红榜</CardTitle>
          </CardHeader>
          <CardContent>
            <ScoreTable rows={redList} emptyText="暂无红榜数据，请先计算本期绩效" />
          </CardContent>
        </Card>
        <Card hover={false}>
          <CardHeader>
            <CardTitle className="text-rose-300">黑榜</CardTitle>
          </CardHeader>
          <CardContent>
            <ScoreTable rows={blackList} emptyText="暂无黑榜数据，请先计算本期绩效" />
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
