import { renderHook, waitFor, act } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { useRdScrapDisposalLedger } from "../useRdScrapDisposalLedger";
import { rdScrapApi } from "../../../../services/api";

vi.mock("../../../../services/api", async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...actual,
    rdScrapApi: {
      list: vi.fn(),
      get: vi.fn(),
      create: vi.fn(),
      submit: vi.fn(),
      approve: vi.fn(),
      dispose: vi.fn(),
      exportCsv: vi.fn(),
      exportExcel: vi.fn(),
    },
  };
});

describe("useRdScrapDisposalLedger", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    rdScrapApi.list.mockResolvedValue({
      data: { items: [{ id: 1, scrap_no: "RDS-1", status: "DRAFT" }], total: 1 },
    });
    rdScrapApi.create.mockResolvedValue({ data: { id: 2 } });
    rdScrapApi.submit.mockResolvedValue({ data: { id: 1, status: "PENDING" } });
  });

  it("loads scrap list", async () => {
    const { result } = renderHook(() => useRdScrapDisposalLedger());
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.items[0].scrap_no).toBe("RDS-1");
  });

  it("submits scrap for approval", async () => {
    const { result } = renderHook(() => useRdScrapDisposalLedger());
    await waitFor(() => expect(result.current.loading).toBe(false));
    await act(async () => {
      await result.current.handleSubmit(1);
    });
    expect(rdScrapApi.submit).toHaveBeenCalledWith(1);
  });
});
