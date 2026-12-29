import { renderHook, waitFor, act } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { useRdPrototypeLedger } from "../useRdPrototypeLedger";
import { rdPrototypeApi, rdPrototypeSummaryApi } from "../../../../services/api";

vi.mock("../../../../services/api", async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...actual,
    rdPrototypeApi: {
      list: vi.fn(),
      get: vi.fn(),
      create: vi.fn(),
      changeStatus: vi.fn(),
      exportCsv: vi.fn(),
      exportExcel: vi.fn(),
    },
    rdPrototypeSummaryApi: {
      get: vi.fn(),
      exportCsv: vi.fn(),
      exportExcel: vi.fn(),
    },
  };
});

describe("useRdPrototypeLedger", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    rdPrototypeApi.list.mockResolvedValue({
      data: { items: [{ id: 1, name: "样机A", status: "DEVELOPING" }], total: 1 },
    });
    rdPrototypeSummaryApi.get.mockResolvedValue({
      data: { items: [{ prototype_count: 1, total_material_cost: 100 }] },
    });
    rdPrototypeApi.create.mockResolvedValue({ data: { id: 2 } });
    rdPrototypeApi.get.mockResolvedValue({
      data: { id: 1, name: "样机A", status_logs: [], movements: [] },
    });
  });

  it("loads list and summary", async () => {
    const { result } = renderHook(() => useRdPrototypeLedger());
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.items).toHaveLength(1);
    expect(result.current.summary).toHaveLength(1);
    expect(rdPrototypeApi.list).toHaveBeenCalled();
  });

  it("creates prototype and refreshes", async () => {
    const { result } = renderHook(() => useRdPrototypeLedger());
    await waitFor(() => expect(result.current.loading).toBe(false));
    await act(async () => {
      await result.current.handleCreate({ name: "新样机" });
    });
    expect(rdPrototypeApi.create).toHaveBeenCalledWith({ name: "新样机" });
    expect(rdPrototypeApi.list.mock.calls.length).toBeGreaterThan(1);
  });
});
