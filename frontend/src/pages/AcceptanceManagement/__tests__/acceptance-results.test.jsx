import { act, renderHook, waitFor } from "@testing-library/react";
import { it, expect, vi, beforeEach } from "vitest";
import useAcceptanceManagement from "../useAcceptanceManagement";
import { api } from "../../../services/api/client";
import { acceptanceApi } from "../../../services/api/acceptance";

vi.mock("../../../services/api/client", () => ({ api: { get: vi.fn() } }));
vi.mock("../../../services/api/projects", () => ({
  projectApi: { list: async () => ({ data: { items: [] } }) },
}));
vi.mock("../../../components/ui", () => ({ toast: { error: vi.fn() } }));

beforeEach(() => api.get.mockReset());

function response(results, total = results.length) {
  const items = results.map((overall_result, id) => ({
    id, status: "COMPLETED", overall_result, order_no: "A-" + id,
  }));
  const stats = {
    total, passed: total - results.filter(v => v !== "PASSED").length,
    failed: results.filter(v => v === "FAILED").length,
    conditional: results.filter(v => v === "CONDITIONAL").length,
    pending: 0,
  };
  return { data: { items, total, stats, pages: Math.ceil(total / 100) } };
}

it("区分通过、失败、有条件通过和无结论记录", async () => {
  api.get.mockResolvedValue(response(["PASSED", "FAILED", "CONDITIONAL", null]));
  const { result } = renderHook(() => useAcceptanceManagement());
  await waitFor(() => expect(result.current.stats.total).toBe(4));
  expect(result.current.stats).toMatchObject({ passed: 1, failed: 1, conditional: 1 });
  expect(result.current.filteredRecords.map(r => r.status)).toEqual([
    "passed", "failed", "conditional", "completed",
  ]);
});

it.each([["passed", "PASSED"], ["failed", "FAILED"], ["conditional", "CONDITIONAL"]])(
  "筛选 %s 时传递明确的结论和流程状态", async (status, overall_result) => {
    api.get.mockResolvedValue(response([overall_result]));
    await acceptanceApi.list({ status });
    expect(api.get).toHaveBeenCalledWith("/acceptance-orders", {
      params: expect.objectContaining({ status: "COMPLETED", overall_result }),
    });
  },
);

it("按签收标志筛选", async () => {
  api.get.mockResolvedValue(response([]));
  await acceptanceApi.list({ status: "signed" });
  expect(api.get.mock.calls[0][1].params.signed).toBe(true);
});

it("总数及各结果统计覆盖全部页，切换筛选回到第一页", async () => {
  api.get.mockResolvedValueOnce(response(Array(100).fill("PASSED"), 138))
    .mockResolvedValueOnce(response(Array(38).fill("PASSED"), 138))
    .mockResolvedValueOnce(response(["FAILED"]));
  const { result } = renderHook(() => useAcceptanceManagement());
  await waitFor(() => expect(result.current.stats.total).toBe(138));
  expect(result.current.pages).toBe(2);
  act(() => result.current.setPage(2));
  await waitFor(() => expect(result.current.filteredRecords).toHaveLength(38));
  expect(result.current.stats.passed).toBe(138);
  expect(api.get.mock.calls[1][1].params.page).toBe(2);
  act(() => result.current.setFilters({ type: "FINAL", status: "failed" }));
  await waitFor(() => expect(result.current.stats.failed).toBe(1));
  expect(result.current.page).toBe(1);
  expect(result.current.filteredRecords.map(r => r.status)).toEqual(["failed"]);
});

it("较早的响应不能覆盖新筛选", async () => {
  let finish;
  api.get.mockImplementationOnce(() => new Promise(resolve => { finish = resolve; }))
    .mockResolvedValueOnce(response(["CONDITIONAL"]));
  const { result } = renderHook(() => useAcceptanceManagement());
  act(() => result.current.setFilters({ type: "", status: "conditional" }));
  await waitFor(() => expect(result.current.stats.conditional).toBe(1));
  await act(async () => finish(response(["PASSED"])));
  expect(result.current.stats.passed).toBe(0);
});
