/**
 * Enterprise Budget Center — company/department budgeting workbench.
 */
import { useCallback, useEffect, useState } from "react";
import { PageHeader } from "../../components/layout";
import { Button, Input, Tabs, TabsContent, TabsList, TabsTrigger } from "../../components/ui";
import { enterpriseBudgetApi } from "../../services/api/enterpriseBudget";
import { usePermission } from "../../hooks/usePermission";
import { ACCOUNT_POOLS, currentMonth, currentYear, unwrap } from "./constants";
import { AdjustmentsTab, BoardTab, ForecastTab, PlansTab } from "./tabs";

export default function EnterpriseBudgetCenter() {
  const { hasPermission } = usePermission();
  const canCreate = hasPermission("enterprise_budget:create");
  const canUpdate = hasPermission("enterprise_budget:update");
  const canApprove = hasPermission("enterprise_budget:approve");

  const [fiscalYear, setFiscalYear] = useState(currentYear());
  const [tab, setTab] = useState("board");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const [board, setBoard] = useState([]);
  const [plans, setPlans] = useState([]);
  const [adjustments, setAdjustments] = useState([]);
  const [forecast, setForecast] = useState(null);
  const [completedMonths, setCompletedMonths] = useState(Math.max(currentMonth() - 1, 0));

  const [draftTitle, setDraftTitle] = useState(`${currentYear()} 公司全面预算`);
  const [draftAmount, setDraftAmount] = useState("1000000");

  const loadBoard = useCallback(async () => {
    const res = unwrap(await enterpriseBudgetApi.getBoard({ fiscal_year: fiscalYear }));
    setBoard(res?.items || []);
  }, [fiscalYear]);

  const loadPlans = useCallback(async () => {
    const res = unwrap(await enterpriseBudgetApi.listPlans({ fiscal_year: fiscalYear, page_size: 50 }));
    setPlans(res?.items || []);
  }, [fiscalYear]);

  const loadAdjustments = useCallback(async () => {
    const res = unwrap(
      await enterpriseBudgetApi.listAdjustments({ fiscal_year: fiscalYear, page_size: 50 })
    );
    setAdjustments(res?.items || []);
  }, [fiscalYear]);

  const loadForecast = useCallback(async () => {
    const res = unwrap(
      await enterpriseBudgetApi.getForecast({
        fiscal_year: fiscalYear,
        completed_months: completedMonths,
      })
    );
    setForecast(res);
  }, [fiscalYear, completedMonths]);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      await Promise.all([loadBoard(), loadPlans(), loadAdjustments(), loadForecast()]);
    } catch (e) {
      setError(e?.response?.data?.detail?.message || e?.message || "加载失败");
    } finally {
      setLoading(false);
    }
  }, [loadBoard, loadPlans, loadAdjustments, loadForecast]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const handleCreatePlan = async () => {
    setError("");
    try {
      const amount = draftAmount || "0";
      const lines = ACCOUNT_POOLS.map((p) => ({
        account_pool: p.code,
        period_type: "YEAR",
        period_key: String(fiscalYear),
        budget_amount: amount,
      }));
      await enterpriseBudgetApi.createPlan({
        fiscal_year: Number(fiscalYear),
        scope_level: "COMPANY",
        title: draftTitle,
        lines,
      });
      await refresh();
      setTab("plans");
    } catch (e) {
      const d = e?.response?.data?.detail;
      setError(typeof d === "object" ? d.message || JSON.stringify(d) : d || e.message);
    }
  };

  const handleSubmitPlan = async (id) => {
    await enterpriseBudgetApi.submitPlan(id);
    await refresh();
  };

  const handleApprovePlan = async (id, approved) => {
    await enterpriseBudgetApi.approvePlan(id, { approved, note: approved ? "同意" : "驳回" });
    await refresh();
  };

  const handleCreateVersion = async (id) => {
    await enterpriseBudgetApi.createVersion(id, {});
    await refresh();
  };

  const handleApproveAdj = async (id, approved) => {
    await enterpriseBudgetApi.approveAdjustment(id, { approved });
    await refresh();
  };

  const handleExport = async () => {
    const res = await enterpriseBudgetApi.exportExecutionCsv({
      fiscal_year: fiscalYear,
      completed_months: completedMonths,
    });
    const text = typeof res === "string" ? res : res?.data || "";
    const blob = new Blob([text], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `eb_execution_${fiscalYear}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="全面预算中心"
        description="公司/部门三级预算编制、执行红黄灯看板、调剂审批与滚动预测"
      />

      <div className="flex flex-wrap items-end gap-3">
        <div>
          <label className="text-sm text-muted-foreground">财年</label>
          <Input
            type="number"
            className="w-28"
            value={fiscalYear}
            onChange={(e) => setFiscalYear(Number(e.target.value) || currentYear())}
          />
        </div>
        <Button variant="outline" onClick={refresh} disabled={loading}>
          {loading ? "刷新中…" : "刷新"}
        </Button>
        <Button variant="outline" onClick={handleExport}>
          导出执行分析 CSV
        </Button>
      </div>

      {error ? (
        <div className="rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">
          {error}
        </div>
      ) : null}

      <Tabs value={tab} onValueChange={setTab}>
        <TabsList className="grid w-full grid-cols-4">
          <TabsTrigger value="board">执行看板</TabsTrigger>
          <TabsTrigger value="plans">年度编制</TabsTrigger>
          <TabsTrigger value="adjustments">调剂审批</TabsTrigger>
          <TabsTrigger value="forecast">滚动预测</TabsTrigger>
        </TabsList>

        <TabsContent value="board" className="mt-4 space-y-4">
          <BoardTab board={board} />
        </TabsContent>

        <TabsContent value="plans" className="mt-4 space-y-4">
          <PlansTab
            canCreate={canCreate}
            canUpdate={canUpdate}
            canApprove={canApprove}
            draftTitle={draftTitle}
            setDraftTitle={setDraftTitle}
            draftAmount={draftAmount}
            setDraftAmount={setDraftAmount}
            onCreatePlan={handleCreatePlan}
            plans={plans}
            onSubmitPlan={handleSubmitPlan}
            onApprovePlan={handleApprovePlan}
            onCreateVersion={handleCreateVersion}
          />
        </TabsContent>

        <TabsContent value="adjustments" className="mt-4">
          <AdjustmentsTab
            adjustments={adjustments}
            canApprove={canApprove}
            onApproveAdj={handleApproveAdj}
          />
        </TabsContent>

        <TabsContent value="forecast" className="mt-4 space-y-4">
          <ForecastTab
            completedMonths={completedMonths}
            setCompletedMonths={setCompletedMonths}
            forecast={forecast}
          />
        </TabsContent>
      </Tabs>
    </div>
  );
}
