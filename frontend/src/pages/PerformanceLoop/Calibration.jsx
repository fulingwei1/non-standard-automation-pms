import { useCallback, useEffect, useState } from "react";
import { PageHeader } from "../../components/layout";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Input,
  Label,
  toast,
} from "../../components/ui";
import { performanceLoopApi } from "../../services/api/performanceLoop";
import { errText, listItems } from "./helpers";

const LEVELS = ["S", "A", "B", "C", "D"];
const CURRENT_YEAR = String(new Date().getFullYear());

function Field({ label, children }) {
  return (
    <div className="space-y-1">
      <Label className="text-xs text-slate-400">{label}</Label>
      {children}
    </div>
  );
}

function BoardCards({ board }) {
  if (!board) return <p className="text-sm text-slate-400">请先加载分布看板</p>;
  return (
    <div className="space-y-3">
      <p className="text-sm text-slate-300">
        人数 {board.total_count}
        {board.small_team_exempt ? " · 小团队豁免" : ""}
      </p>
      <div className="grid gap-3 md:grid-cols-5">
        {LEVELS.map((level) => (
          <div key={level} className="rounded-lg border border-white/10 p-3">
            <div className="text-xs text-slate-400">{level} 级</div>
            <div className="text-xl font-semibold text-white">
              {board.distribution?.[level] ?? 0}
            </div>
            <div className="text-xs text-slate-400">
              {(board.percentages?.[level] ?? 0).toFixed?.(1) ?? board.percentages?.[level] ?? 0}%
            </div>
          </div>
        ))}
      </div>
      {(board.warnings || []).length > 0 ? (
        <ul className="list-disc pl-5 text-sm text-amber-300">
          {board.warnings.map((item, index) => (
            <li key={index}>{item.message || item.detail || JSON.stringify(item)}</li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

export default function Calibration() {
  const [period, setPeriod] = useState(CURRENT_YEAR);
  const [board, setBoard] = useState(null);
  const [sessions, setSessions] = useState([]);
  const [rules, setRules] = useState([]);
  const [title, setTitle] = useState("");
  const [loading, setLoading] = useState(true);

  const loadAll = useCallback(async () => {
    if (!period) return;
    setLoading(true);
    try {
      const [boardRes, sessionRes, ruleRes] = await Promise.all([
        performanceLoopApi.getDistributionBoard({ period, scope_type: "COMPANY" }),
        performanceLoopApi.listCalibrationSessions({ period, page: 1, page_size: 50 }),
        performanceLoopApi.listDistributionRules({ period, page: 1, page_size: 20 }),
      ]);
      setBoard(boardRes.data || null);
      setSessions(listItems(sessionRes.data));
      setRules(listItems(ruleRes.data));
    } catch (error) {
      console.error("加载校准数据失败:", error);
      toast.error(errText(error));
    } finally {
      setLoading(false);
    }
  }, [period]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleCreateRule = async () => {
    try {
      await performanceLoopApi.createDistributionRule({ period, scope_type: "COMPANY" });
      toast.success("已创建默认分布规则");
      await loadAll();
    } catch (error) {
      console.error("创建分布规则失败:", error);
      toast.error(errText(error));
    }
  };

  const handleCreateSession = async () => {
    if (!title.trim()) {
      toast.error("请填写校准会标题");
      return;
    }
    try {
      await performanceLoopApi.createCalibrationSession({
        title: title.trim(),
        period,
        scope_type: "COMPANY",
        rule_id: rules[0]?.id,
      });
      toast.success("校准会已创建");
      setTitle("");
      await loadAll();
    } catch (error) {
      console.error("创建校准会失败:", error);
      toast.error(errText(error));
    }
  };

  const handleConfirm = async (sessionId) => {
    try {
      await performanceLoopApi.confirmCalibration(sessionId, {
        executive_override: false,
      });
      toast.success("校准会已确认");
      await loadAll();
    } catch (error) {
      console.error("确认校准会失败:", error);
      toast.error(errText(error));
    }
  };

  const handlePublish = async (sessionId) => {
    try {
      await performanceLoopApi.publishCalibration(sessionId);
      toast.success("校准结果已发布");
      await loadAll();
    } catch (error) {
      console.error("发布校准会失败:", error);
      toast.error(errText(error));
    }
  };

  const handleValidate = async () => {
    try {
      const res = await performanceLoopApi.validateDistribution({
        period,
        scope_type: "COMPANY",
      });
      const skipped = res.data?.skipped;
      toast.success(skipped ? "强制分布未启用，已跳过校验" : "强制分布校验完成");
    } catch (error) {
      console.error("校验强制分布失败:", error);
      toast.error(errText(error));
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="强制分布与校准"
        description="查看等级分布看板，组织校准会并确认发布"
        actions={
          <div className="flex gap-2">
            <Input className="w-28" value={period} onChange={(e) => setPeriod(e.target.value)} />
            <Button variant="outline" onClick={loadAll}>
              刷新
            </Button>
            <Button variant="outline" onClick={handleValidate}>
              校验分布
            </Button>
          </div>
        }
      />

      <Card hover={false}>
        <CardHeader>
          <CardTitle>分布看板</CardTitle>
        </CardHeader>
        <CardContent>
          {loading ? <p className="text-sm text-slate-400">加载中…</p> : <BoardCards board={board} />}
        </CardContent>
      </Card>

      <Card hover={false}>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle>分布规则</CardTitle>
          <Button size="sm" variant="outline" onClick={handleCreateRule}>
            创建默认规则
          </Button>
        </CardHeader>
        <CardContent className="space-y-2 text-sm">
          {rules.length === 0 ? (
            <p className="text-slate-400">当前周期暂无规则</p>
          ) : (
            rules.map((rule) => (
              <div key={rule.id} className="rounded-lg border border-white/10 px-3 py-2">
                #{rule.id} · {rule.scope_type} · {rule.period}
                <span className="ml-2 text-slate-400">
                  S {rule.s_min}-{rule.s_max}% / A {rule.a_min}-{rule.a_max}%
                </span>
              </div>
            ))
          )}
        </CardContent>
      </Card>

      <Card hover={false}>
        <CardHeader>
          <CardTitle>校准会</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="flex flex-wrap items-end gap-2">
            <Field label="会议标题">
              <Input value={title} onChange={(e) => setTitle(e.target.value)} />
            </Field>
            <Button onClick={handleCreateSession}>创建校准会</Button>
          </div>
          {sessions.length === 0 ? (
            <p className="text-sm text-slate-400">暂无校准会</p>
          ) : (
            sessions.map((session) => (
              <div
                key={session.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-white/10 px-3 py-2 text-sm"
              >
                <div>
                  {session.title} · {session.period}
                  <Badge className="ml-2">{session.status}</Badge>
                </div>
                <div className="flex gap-2">
                  {session.status !== "CONFIRMED" && session.status !== "PUBLISHED" ? (
                    <Button size="sm" variant="outline" onClick={() => handleConfirm(session.id)}>
                      确认
                    </Button>
                  ) : null}
                  {session.status === "CONFIRMED" ? (
                    <Button size="sm" onClick={() => handlePublish(session.id)}>
                      发布
                    </Button>
                  ) : null}
                </div>
              </div>
            ))
          )}
        </CardContent>
      </Card>
    </div>
  );
}
